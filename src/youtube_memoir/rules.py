"""Composable archive rules: a JSON tree of any/all/not groups and predicates, compiled to SQL.

Example: {"op": "any", "items": [{"type": "watch_count", "min": 2},
                                 {"type": "channel", "ids": ["UC..."]},
                                 {"op": "not", "item": {"type": "account", "ids": [3]}}]}
"Archive everything" is simply {"type": "everything"}.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from .library import Library, now

MAX_DEPTH = 8
VIDEO_BYTES_ESTIMATE = 93_000        # main + frame 1 at 1280x720, frames 2-3 at 320x180 (sampled)
CHANNEL_BYTES_ESTIMATE = 190_000     # 800x800 profile picture and a banner (expected)

DEFAULT_RULES = {
    "videos": {"op": "any", "items": [{"type": "watch_count", "min": 2}, {"type": "pinned"},
                                      {"type": "pinned_channel"}]},
    "channels": {"op": "any", "items": [{"type": "pinned"}, {"type": "watch_count", "min": 10}]},
}

_BASE_EVENTS = ("kind = 'watch' AND video_id IS NOT NULL AND merged_into IS NULL AND is_ad = 0")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

VIDEO_PREDICATES = {"everything", "watch_count", "watched_between", "first_watched_between",
                    "account", "channel", "platform", "pinned", "pinned_channel", "video"}
CHANNEL_PREDICATES = {"everything", "watch_count", "video_count", "watched_between", "account",
                      "channel", "pinned", "has_archived_videos"}


class RuleError(ValueError):
    pass


def _ids(node: dict, cast=str) -> list:
    ids = node.get("ids")
    if not isinstance(ids, list) or not ids:
        raise RuleError(f"'{node['type']}' needs a non-empty 'ids' list")
    try:
        return [cast(x) for x in ids]
    except (TypeError, ValueError) as exc:
        raise RuleError(f"'{node['type']}' has an invalid id") from exc


def _int(node: dict, key: str, required: bool = True) -> int | None:
    value = node.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise RuleError(f"'{node['type']}' needs a non-negative integer '{key}'")
    return value


def _days(node: dict) -> tuple[str, str]:
    start, end = node.get("from") or "0000-01-01", node.get("to") or "9999-12-31"
    if not (_DAY.match(start) and _DAY.match(end)):
        raise RuleError(f"'{node['type']}' dates must be YYYY-MM-DD")
    return start, end


def _accounts_clause(node: dict, params: list) -> str:
    if node.get("accounts"):
        ids = [int(x) for x in node["accounts"]]
        params.extend(ids)
        return f" AND account_id IN ({','.join('?' * len(ids))})"
    return ""


def _compile(node: Any, target: str, params: list, depth: int, video_sql: tuple | None) -> str:
    if depth > MAX_DEPTH:
        raise RuleError("Rules are nested too deeply")
    if not isinstance(node, dict):
        raise RuleError("Each rule must be an object")
    op = node.get("op")
    if op in ("any", "all"):
        items = node.get("items")
        if not isinstance(items, list) or not items:
            raise RuleError(f"'{op}' needs a non-empty 'items' list")
        joiner = " OR " if op == "any" else " AND "
        return "(" + joiner.join(_compile(i, target, params, depth + 1, video_sql) for i in items) + ")"
    if op == "not":
        return "(NOT " + _compile(node.get("item"), target, params, depth + 1, video_sql) + ")"
    if op is not None:
        raise RuleError(f"Unknown operator '{op}'")
    kind = node.get("type")
    allowed = VIDEO_PREDICATES if target == "videos" else CHANNEL_PREDICATES
    if kind not in allowed:
        raise RuleError(f"Unknown {target[:-1]} rule '{kind}'")
    return (_video_predicate if target == "videos" else _channel_predicate)(node, params, video_sql)


def _video_predicate(node: dict, params: list, _video_sql: tuple | None) -> str:
    kind = node["type"]
    col = "v.id"
    if kind == "everything":
        return "1"
    if kind == "watch_count":
        lo, hi = _int(node, "min"), _int(node, "max", required=False)
        acc = _accounts_clause(node, params)
        having = "sum(multiplicity) >= ?" + (" AND sum(multiplicity) <= ?" if hi is not None else "")
        params.extend([lo] + ([hi] if hi is not None else []))
        return f"{col} IN (SELECT video_id FROM events WHERE {_BASE_EVENTS}{acc} GROUP BY video_id HAVING {having})"
    if kind in ("watched_between", "first_watched_between"):
        start, end = _days(node)
        acc = _accounts_clause(node, params)
        params.extend([start, end])
        if kind == "watched_between":
            return f"{col} IN (SELECT video_id FROM events WHERE {_BASE_EVENTS}{acc} AND local_day BETWEEN ? AND ?)"
        return (f"{col} IN (SELECT video_id FROM events WHERE {_BASE_EVENTS}{acc} GROUP BY video_id "
                "HAVING min(local_day) BETWEEN ? AND ?)")
    if kind == "account":
        ids = _ids(node, int)
        params.extend(ids)
        return f"{col} IN (SELECT video_id FROM events WHERE {_BASE_EVENTS} AND account_id IN ({','.join('?' * len(ids))}))"
    if kind == "channel":
        ids = _ids(node)
        marks = ",".join("?" * len(ids))
        params.extend(ids + ids)
        return (f"({col} IN (SELECT video_id FROM events WHERE {_BASE_EVENTS} AND channel_id IN ({marks})) "
                f"OR {col} IN (SELECT video_id FROM cat.video_current WHERE channel_id IN ({marks})))")
    if kind == "platform":
        value = node.get("value")
        if value not in ("youtube", "music"):
            raise RuleError("'platform' value must be 'youtube' or 'music'")
        params.append(value)
        return f"{col} IN (SELECT video_id FROM events WHERE {_BASE_EVENTS} AND platform = ?)"
    if kind == "pinned":
        return f"{col} IN (SELECT entity_id FROM pins WHERE entity_type = 'video')"
    if kind == "pinned_channel":
        return (f"({col} IN (SELECT video_id FROM events WHERE {_BASE_EVENTS} AND channel_id IN "
                "(SELECT entity_id FROM pins WHERE entity_type = 'channel')) OR "
                f"{col} IN (SELECT video_id FROM cat.video_current WHERE channel_id IN "
                "(SELECT entity_id FROM pins WHERE entity_type = 'channel')))")
    if kind == "video":
        ids = _ids(node)
        params.extend(ids)
        return f"{col} IN ({','.join('?' * len(ids))})"
    raise RuleError(f"Unknown video rule '{kind}'")


def _channel_predicate(node: dict, params: list, video_sql: tuple | None) -> str:
    kind = node["type"]
    col = "c.id"
    chan_events = f"{_BASE_EVENTS} AND channel_id IS NOT NULL"
    if kind == "everything":
        return "1"
    if kind in ("watch_count", "video_count"):
        lo = _int(node, "min")
        acc = _accounts_clause(node, params)
        agg = "sum(multiplicity)" if kind == "watch_count" else "count(DISTINCT video_id)"
        params.append(lo)
        return f"{col} IN (SELECT channel_id FROM events WHERE {chan_events}{acc} GROUP BY channel_id HAVING {agg} >= ?)"
    if kind == "watched_between":
        start, end = _days(node)
        acc = _accounts_clause(node, params)
        params.extend([start, end])
        return f"{col} IN (SELECT channel_id FROM events WHERE {chan_events}{acc} AND local_day BETWEEN ? AND ?)"
    if kind == "account":
        ids = _ids(node, int)
        params.extend(ids)
        return f"{col} IN (SELECT channel_id FROM events WHERE {chan_events} AND account_id IN ({','.join('?' * len(ids))}))"
    if kind == "channel":
        ids = _ids(node)
        params.extend(ids)
        return f"{col} IN ({','.join('?' * len(ids))})"
    if kind == "pinned":
        return f"{col} IN (SELECT entity_id FROM pins WHERE entity_type = 'channel')"
    if kind == "has_archived_videos":
        if video_sql is None:
            raise RuleError("'has_archived_videos' needs the video rules")
        sql, vparams = video_sql
        params.extend(vparams)
        return (f"{col} IN (SELECT coalesce(e.channel_id, vc.channel_id) FROM events e "
                "LEFT JOIN cat.video_current vc ON vc.video_id = e.video_id "
                f"WHERE e.kind = 'watch' AND e.video_id IN ({sql}))")
    raise RuleError(f"Unknown channel rule '{kind}'")


def compile_videos(rule: Any) -> tuple[str, list]:
    params: list = []
    cond = _compile(rule, "videos", params, 0, None)
    base = f"SELECT DISTINCT video_id AS id FROM events WHERE {_BASE_EVENTS}"
    return f"SELECT v.id FROM ({base}) v WHERE {cond}", params


def compile_channels(rule: Any, video_rule: Any) -> tuple[str, list]:
    video_sql = compile_videos(video_rule)
    params: list = []
    cond = _compile(rule, "channels", params, 0, video_sql)
    base = ("SELECT channel_id AS id FROM events WHERE channel_id IS NOT NULL "
            "UNION SELECT channel_id FROM cat.video_current WHERE channel_id IS NOT NULL")
    return f"SELECT c.id FROM ({base}) c WHERE {cond}", params


def get_rules(library: Library) -> dict:
    rows = library.history.read().execute("SELECT target, rule FROM archive_rules").fetchall()
    rules = {k: v for k, v in DEFAULT_RULES.items()}
    rules.update({r["target"]: json.loads(r["rule"]) for r in rows})
    return rules


def set_rule(library: Library, target: str, rule: Any) -> None:
    if target not in DEFAULT_RULES:
        raise RuleError("Target must be 'videos' or 'channels'")
    rules = get_rules(library)
    rules[target] = rule
    compile_channels(rules["channels"], rules["videos"])      # validates both
    with library.history.write() as conn:
        conn.execute("INSERT INTO archive_rules(target, rule, updated_at) VALUES(?,?,?) "
                     "ON CONFLICT(target) DO UPDATE SET rule = excluded.rule, updated_at = excluded.updated_at",
                     (target, json.dumps(rule), now()))


def select(conn: sqlite3.Connection, rules: dict) -> tuple[list[str], list[str]]:
    vsql, vparams = compile_videos(rules["videos"])
    csql, cparams = compile_channels(rules["channels"], rules["videos"])
    videos = [r[0] for r in conn.execute(vsql, vparams)]
    channels = [r[0] for r in conn.execute(csql, cparams)]
    return videos, channels


def preview(library: Library, rules: dict) -> dict:
    videos, channels = select(library.history.read(), rules)
    return {"videos": len(videos), "channels": len(channels),
            "estimated_bytes": len(videos) * VIDEO_BYTES_ESTIMATE + len(channels) * CHANNEL_BYTES_ESTIMATE,
            "sample_videos": videos[:5], "sample_channels": channels[:5]}
