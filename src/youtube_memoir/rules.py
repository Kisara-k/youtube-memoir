"""Composable archive rules: a JSON tree of any/all/not groups and predicates, compiled to SQL.

Example: {"op": "any", "items": [{"type": "watch_count", "min": 2},
                                 {"type": "channel", "ids": ["UC..."]},
                                 {"op": "not", "item": {"type": "account", "ids": [3]}}]}
"Everything" is simply {"type": "everything"} and "none" is {"type": "nothing"}. Downloads
(``downloads.py``) store one selection per kind: a video rule, a channel rule and a scope.
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any

MAX_DEPTH = 8

# Default image archive selection: videos watched at least twice or pinned; channels pinned or
# watched at least ten times.
DEFAULT_RULES = {
    "videos": {"op": "any", "items": [{"type": "watch_count", "min": 2}, {"type": "pinned"},
                                      {"type": "pinned_channel"}]},
    "channels": {"op": "any", "items": [{"type": "pinned"}, {"type": "watch_count", "min": 10}]},
}

_BASE_EVENTS = ("kind = 'watch' AND video_id IS NOT NULL AND merged_into IS NULL AND is_ad = 0")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

VIDEO_PREDICATES = {"everything", "nothing", "watch_count", "watched_between", "first_watched_between",
                    "account", "channel", "platform", "pinned", "pinned_channel", "video", "playlist", "list"}
CHANNEL_PREDICATES = {"everything", "nothing", "watch_count", "video_count", "watched_between", "account",
                      "channel", "pinned", "has_archived_videos", "subscribed"}

# Videos the other Takeout lists name (as shown: see schema migration 4), by list kind.
LIST_VIDEO_KINDS = ("playlist_video", "comment", "live_chat", "clip", "music", "upload")
_LIST_RULE_KINDS = ("comment", "live_chat", "clip", "music", "upload")
_LIST_VIDEOS = ("SELECT video_id FROM shown_list_items WHERE video_id IS NOT NULL AND kind IN ("
                + ",".join(f"'{k}'" for k in LIST_VIDEO_KINDS) + ")")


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
    if kind == "nothing":
        return "0"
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
        # Watched by the account, or on one of its lists (playlists, comments, ...).
        ids = _ids(node, int)
        marks = ",".join("?" * len(ids))
        params.extend(ids + ids)
        return (f"({col} IN (SELECT video_id FROM events WHERE {_BASE_EVENTS} AND account_id IN ({marks})) "
                f"OR {col} IN ({_LIST_VIDEOS} AND account_id IN ({marks})))")
    if kind == "playlist":
        # Videos in the given playlists, or in any playlist when no ids are given.
        sql = "SELECT video_id FROM shown_list_items WHERE kind = 'playlist_video'"
        if node.get("ids") is not None:
            ids = _ids(node)
            params.extend(ids)
            sql += f" AND parent_id IN ({','.join('?' * len(ids))})"
        return f"{col} IN ({sql}{_accounts_clause(node, params)})"
    if kind == "list":
        kinds = node.get("kinds")
        if not isinstance(kinds, list) or not kinds or any(k not in _LIST_RULE_KINDS for k in kinds):
            raise RuleError(f"'list' needs 'kinds' from {', '.join(_LIST_RULE_KINDS)}")
        params.extend(kinds)
        sql = (f"SELECT video_id FROM shown_list_items WHERE video_id IS NOT NULL AND kind IN "
               f"({','.join('?' * len(kinds))})")
        return f"{col} IN ({sql}{_accounts_clause(node, params)})"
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
    if kind == "subscribed":
        sql = "SELECT item_id FROM shown_list_items WHERE kind = 'subscription'"
        return f"{col} IN ({sql}{_accounts_clause(node, params)})"
    if kind == "has_archived_videos":
        if video_sql is None:
            raise RuleError("'has_archived_videos' needs the video rules")
        sql, vparams = video_sql
        params.extend(vparams + vparams)
        # Both the channel Takeout recorded and the one the API reports (they differ after moves).
        return (f"{col} IN (SELECT channel_id FROM events WHERE kind = 'watch' AND channel_id IS NOT NULL "
                f"AND video_id IN ({sql}) UNION SELECT channel_id FROM cat.video_current "
                f"WHERE channel_id IS NOT NULL AND video_id IN ({sql}))")
    raise RuleError(f"Unknown channel rule '{kind}'")


def compile_videos(rule: Any) -> tuple[str, list]:
    params: list = []
    cond = _compile(rule, "videos", params, 0, None)
    # Watched videos and the videos the lists name (playlists, comments, clips, library, uploads).
    base = f"SELECT video_id AS id FROM events WHERE {_BASE_EVENTS} UNION {_LIST_VIDEOS}"
    return f"SELECT v.id FROM ({base}) v WHERE {cond}", params


def compile_channels(rule: Any, video_rule: Any) -> tuple[str, list]:
    video_sql = compile_videos(video_rule)
    params: list = []
    cond = _compile(rule, "channels", params, 0, video_sql)
    base = ("SELECT channel_id AS id FROM events WHERE channel_id IS NOT NULL "
            "UNION SELECT channel_id FROM cat.video_current WHERE channel_id IS NOT NULL "
            "UNION SELECT item_id FROM shown_list_items WHERE kind = 'subscription'")
    return f"SELECT c.id FROM ({base}) c WHERE {cond}", params


def select_videos(conn: sqlite3.Connection, rule: Any) -> list[str]:
    sql, params = compile_videos(rule)
    return [r[0] for r in conn.execute(sql, params)]


def select_channels(conn: sqlite3.Connection, rule: Any, video_rule: Any) -> list[str]:
    sql, params = compile_channels(rule, video_rule)
    return [r[0] for r in conn.execute(sql, params)]


def select(conn: sqlite3.Connection, selection: dict) -> tuple[list[str], list[str]]:
    return (select_videos(conn, selection["videos"]),
            select_channels(conn, selection["channels"], selection["videos"]))
