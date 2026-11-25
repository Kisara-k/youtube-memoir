"""Read-only insight queries over canonical events (and current catalog values)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field

PLATFORMS = ("all", "youtube", "music")
GRANULARITIES = {"day": "local_day", "week": "strftime('%Y-W%W', local_day)",
                 "month": "substr(local_day, 1, 7)", "year": "substr(local_day, 1, 4)"}


@dataclass
class Filters:
    accounts: list[int] = field(default_factory=list)
    start: str | None = None          # YYYY-MM-DD, local
    end: str | None = None
    platform: str = "all"
    include_ads: bool = False
    q: str | None = None

    def where(self, kind: str | None, alias: str = "e") -> tuple[str, list]:
        p = f"{alias}." if alias else ""
        clauses = [f"{p}merged_into IS NULL"]
        params: list = []
        if kind:
            clauses.append(f"{p}kind = ?")
            params.append(kind)
        if self.accounts:
            clauses.append(f"{p}account_id IN ({','.join('?' * len(self.accounts))})")
            params.extend(self.accounts)
        if self.start:
            clauses.append(f"{p}local_day >= ?")
            params.append(self.start)
        if self.end:
            clauses.append(f"{p}local_day <= ?")
            params.append(self.end)
        if self.platform in ("youtube", "music"):
            clauses.append(f"{p}platform = ?")
            params.append(self.platform)
        if not self.include_ads:
            clauses.append(f"{p}is_ad = 0")
        return " AND ".join(clauses), params


def _rows(conn: sqlite3.Connection, sql: str, params: list | tuple = ()) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def accounts(conn: sqlite3.Connection) -> list[dict]:
    rows = _rows(conn, """
        SELECT a.id, a.label, a.channel_id, a.channel_title,
               (SELECT count(*) FROM imports i WHERE i.account_id = a.id) AS imports,
               (SELECT coalesce(sum(multiplicity), 0) FROM events e WHERE e.account_id = a.id
                   AND e.kind = 'watch' AND e.merged_into IS NULL AND e.is_ad = 0) AS watches,
               (SELECT coalesce(sum(multiplicity), 0) FROM events e WHERE e.account_id = a.id
                   AND e.kind = 'search' AND e.merged_into IS NULL AND e.is_ad = 0) AS searches,
               (SELECT min(local_day) FROM events e WHERE e.account_id = a.id) AS first_day,
               (SELECT max(local_day) FROM events e WHERE e.account_id = a.id) AS last_day
        FROM accounts a ORDER BY a.id""")
    return rows


def date_bounds(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT min(local_day) AS first, max(local_day) AS last FROM events").fetchone()
    return dict(row)


def overview(conn: sqlite3.Connection, f: Filters) -> dict:
    w_watch, p_watch = f.where("watch")
    w_search, p_search = f.where("search")
    totals = conn.execute(f"""
        SELECT coalesce(sum(multiplicity), 0) AS watches,
               count(DISTINCT video_id) AS videos,
               count(DISTINCT coalesce(channel_id, channel_name)) AS channels,
               count(DISTINCT local_day) AS active_days,
               min(local_day) AS first_day, max(local_day) AS last_day,
               coalesce(sum(CASE WHEN platform = 'music' THEN multiplicity END), 0) AS music_watches
        FROM events e WHERE {w_watch}""", p_watch).fetchone()
    searches = conn.execute(f"""
        SELECT coalesce(sum(multiplicity), 0) AS searches, count(DISTINCT lower(item_key)) AS terms
        FROM events e WHERE {w_search}""", p_search).fetchone()
    rewatched = conn.execute(f"""
        SELECT count(*) FROM (SELECT video_id FROM events e WHERE {w_watch} AND video_id IS NOT NULL
        GROUP BY video_id HAVING sum(multiplicity) > 1)""", p_watch).fetchone()[0]
    per_account = _rows(conn, f"""
        SELECT a.id AS account_id, a.label,
               coalesce(sum(CASE WHEN e.kind = 'watch' THEN e.multiplicity END), 0) AS watches,
               coalesce(sum(CASE WHEN e.kind = 'search' THEN e.multiplicity END), 0) AS searches,
               count(DISTINCT CASE WHEN e.kind = 'watch' THEN e.video_id END) AS videos,
               min(e.local_day) AS first_day, max(e.local_day) AS last_day
        FROM events e JOIN accounts a ON a.id = e.account_id
        WHERE {f.where(None)[0]} AND e.kind IN ('watch', 'search')
        GROUP BY a.id ORDER BY watches DESC""", f.where(None)[1])
    return {
        "totals": {**dict(totals), **dict(searches), "rewatched_videos": rewatched},
        "per_account": per_account,
        "top_videos": videos(conn, f, sort="watches", page_size=10)["rows"],
        "top_channels": channels(conn, f, sort="watches", page_size=10)["rows"],
        "top_searches": search_terms(conn, f, sort="count", page_size=10)["rows"],
    }


def timeline(conn: sqlite3.Connection, f: Filters, kind: str, granularity: str) -> list[dict]:
    if granularity not in GRANULARITIES:
        raise ValueError(f"granularity must be one of {', '.join(GRANULARITIES)}")
    where, params = f.where(kind)
    return _rows(conn, f"""
        SELECT {GRANULARITIES[granularity]} AS period, account_id, sum(multiplicity) AS count
        FROM events e WHERE {where} GROUP BY period, account_id ORDER BY period""", params)


def heatmap(conn: sqlite3.Connection, f: Filters, kind: str) -> list[dict]:
    where, params = f.where(kind)
    return _rows(conn, f"""
        SELECT local_weekday AS weekday, local_hour AS hour, sum(multiplicity) AS count
        FROM events e WHERE {where} GROUP BY weekday, hour""", params)


_VIDEO_SORTS = {"watches": "watches", "first": "first_s", "last": "last_s", "accounts": "accounts"}


def _video_text_filter(f: Filters) -> tuple[str, list]:
    if not f.q:
        return "", []
    like = _like(f.q)
    return (" AND (e.title LIKE ? ESCAPE '\\' OR e.video_id = ? OR e.channel_name LIKE ? ESCAPE '\\'"
            " OR e.video_id IN (SELECT video_id FROM cat.video_current WHERE title LIKE ? ESCAPE '\\'))",
            [like, f.q.strip(), like, like])


def videos(conn: sqlite3.Connection, f: Filters, sort: str = "watches", desc: bool = True,
           page: int = 1, page_size: int = 50, video_ids: list[str] | None = None) -> dict:
    where, params = f.where("watch")
    extra, extra_params = _video_text_filter(f)
    where += extra + " AND e.video_id IS NOT NULL"
    params = params + extra_params
    if video_ids is not None:
        where += f" AND e.video_id IN ({','.join('?' * len(video_ids))})"
        params += video_ids
    order = _VIDEO_SORTS.get(sort, "watches")
    direction = "DESC" if desc else "ASC"
    total = conn.execute(f"SELECT count(DISTINCT video_id) FROM events e WHERE {where}", params).fetchone()[0]
    rows = _rows(conn, f"""
        SELECT e.video_id, sum(e.multiplicity) AS watches, min(e.time_s) AS first_s,
               max(e.time_s) AS last_s, count(DISTINCT e.account_id) AS accounts,
               max(e.platform = 'music') AS music
        FROM events e WHERE {where}
        GROUP BY e.video_id ORDER BY {order} {direction}, e.video_id
        LIMIT ? OFFSET ?""", params + [page_size, (max(page, 1) - 1) * page_size])
    _decorate_videos(conn, rows, where, params)
    return {"total": total, "page": page, "page_size": page_size, "rows": rows}


def _decorate_videos(conn: sqlite3.Connection, rows: list[dict], where: str, params: list) -> None:
    if not rows:
        return
    ids = [r["video_id"] for r in rows]
    marks = ",".join("?" * len(ids))
    per_acc: dict[str, dict] = {}
    for r in conn.execute(f"""SELECT video_id, account_id, sum(multiplicity) AS n FROM events e
                              WHERE {where} AND e.video_id IN ({marks})
                              GROUP BY video_id, account_id""", params + ids):
        per_acc.setdefault(r["video_id"], {})[str(r["account_id"])] = r["n"]
    per_year: dict[str, dict] = {}
    for r in conn.execute(f"""SELECT video_id, substr(local_day, 1, 4) AS y, sum(multiplicity) AS n
                              FROM events e WHERE {where} AND e.video_id IN ({marks})
                              GROUP BY video_id, y""", params + ids):
        per_year.setdefault(r["video_id"], {})[r["y"]] = r["n"]
    meta = {r["video_id"]: dict(r) for r in conn.execute(
        f"""SELECT video_id, title, channel_title, channel_id, availability, title_versions,
                   duration_s FROM cat.video_current WHERE video_id IN ({marks})""", ids)}
    for row in rows:
        vid = row["video_id"]
        latest = conn.execute(
            """SELECT title, channel_id, channel_name FROM events
               WHERE kind = 'watch' AND video_id = ? AND (title IS NOT NULL OR channel_name IS NOT NULL)
               ORDER BY newest_export DESC, time_s DESC LIMIT 1""", (vid,)).fetchone()
        m = meta.get(vid, {})
        row["title"] = m.get("title") or (latest["title"] if latest else None)
        row["channel_id"] = m.get("channel_id") or (latest["channel_id"] if latest else None)
        row["channel_name"] = m.get("channel_title") or (latest["channel_name"] if latest else None)
        row["availability"] = m.get("availability", "unknown")
        row["title_changed"] = (m.get("title_versions") or 1) > 1
        row["duration_s"] = m.get("duration_s")
        row["per_account"] = per_acc.get(vid, {})
        row["per_year"] = per_year.get(vid, {})


_CHANNEL_SORTS = {"watches": "watches", "videos": "videos", "first": "first_s", "last": "last_s"}


def channels(conn: sqlite3.Connection, f: Filters, sort: str = "watches", desc: bool = True,
             page: int = 1, page_size: int = 50) -> dict:
    where, params = f.where("watch")
    where += " AND e.channel_id IS NOT NULL"
    if f.q:
        where += (" AND (e.channel_name LIKE ? ESCAPE '\\' OR e.channel_id = ? OR e.channel_id IN "
                  "(SELECT channel_id FROM cat.channel_current WHERE title LIKE ? ESCAPE '\\'))")
        params = params + [_like(f.q), f.q.strip(), _like(f.q)]
    order = _CHANNEL_SORTS.get(sort, "watches")
    total = conn.execute(f"SELECT count(DISTINCT channel_id) FROM events e WHERE {where}",
                         params).fetchone()[0]
    rows = _rows(conn, f"""
        SELECT e.channel_id, sum(e.multiplicity) AS watches, count(DISTINCT e.video_id) AS videos,
               min(e.time_s) AS first_s, max(e.time_s) AS last_s,
               count(DISTINCT e.account_id) AS accounts
        FROM events e WHERE {where}
        GROUP BY e.channel_id ORDER BY {order} {'DESC' if desc else 'ASC'}, e.channel_id
        LIMIT ? OFFSET ?""", params + [page_size, (max(page, 1) - 1) * page_size])
    for row in rows:
        cur = conn.execute("SELECT title, handle, avatar_url, availability, name_versions "
                           "FROM cat.channel_current WHERE channel_id = ?", (row["channel_id"],)).fetchone()
        latest = conn.execute("""SELECT channel_name FROM events WHERE channel_id = ? AND channel_name
                                 IS NOT NULL ORDER BY newest_export DESC, time_s DESC LIMIT 1""",
                              (row["channel_id"],)).fetchone()
        row["name"] = (cur["title"] if cur and cur["title"] else None) or (latest[0] if latest else None)
        row["handle"] = cur["handle"] if cur else None
        row["avatar_url"] = cur["avatar_url"] if cur else None
        row["availability"] = cur["availability"] if cur else "unknown"
        row["name_changed"] = bool(cur and cur["name_versions"] > 1)
    return {"total": total, "page": page, "page_size": page_size, "rows": rows}


def search_terms(conn: sqlite3.Connection, f: Filters, sort: str = "count", desc: bool = True,
                 page: int = 1, page_size: int = 50) -> dict:
    where, params = f.where("search")
    if f.q:
        where += " AND e.item_key LIKE ? ESCAPE '\\'"
        params = params + [_like(f.q)]
    order = {"count": "count", "first": "first_s", "last": "last_s", "term": "term"}.get(sort, "count")
    total = conn.execute(f"SELECT count(DISTINCT lower(item_key)) FROM events e WHERE {where}",
                         params).fetchone()[0]
    rows = _rows(conn, f"""
        SELECT lower(e.item_key) AS term, sum(e.multiplicity) AS count, min(e.time_s) AS first_s,
               max(e.time_s) AS last_s, count(DISTINCT e.account_id) AS accounts,
               group_concat(DISTINCT e.account_id) AS account_ids
        FROM events e WHERE {where}
        GROUP BY term ORDER BY {order} {'DESC' if desc else 'ASC'}, term
        LIMIT ? OFFSET ?""", params + [page_size, (max(page, 1) - 1) * page_size])
    for row in rows:
        row["account_ids"] = [int(x) for x in (row["account_ids"] or "").split(",") if x]
    return {"total": total, "page": page, "page_size": page_size, "rows": rows}


def activity_list(conn: sqlite3.Connection, f: Filters, kind: str, page: int = 1,
                  page_size: int = 100) -> dict:
    """Chronological list of individual events (newest first)."""
    where, params = f.where(kind)
    if f.q:
        where += " AND (e.item_key LIKE ? ESCAPE '\\' OR e.title LIKE ? ESCAPE '\\')"
        params = params + [_like(f.q), _like(f.q)]
    total = conn.execute(f"SELECT count(*) FROM events e WHERE {where}", params).fetchone()[0]
    rows = _rows(conn, f"""
        SELECT e.id, e.account_id, e.kind, e.item_key, e.time_s, e.time_ms, e.video_id, e.title,
               e.channel_id, e.channel_name, e.platform, e.is_ad, e.multiplicity,
               (SELECT title FROM cat.video_current c WHERE c.video_id = e.video_id) AS current_title
        FROM events e WHERE {where} ORDER BY e.time_s DESC LIMIT ? OFFSET ?""",
                 params + [page_size, (max(page, 1) - 1) * page_size])
    return {"total": total, "page": page, "page_size": page_size, "rows": rows}


def video_detail(conn: sqlite3.Connection, video_id: str, f: Filters) -> dict | None:
    where, params = f.where("watch")
    watches = _rows(conn, f"""
        SELECT e.account_id, e.time_s, e.time_ms, e.multiplicity, e.platform, e.title, e.is_ad,
               e.import_ids FROM events e WHERE {where} AND e.video_id = ? ORDER BY e.time_s""",
                    params + [video_id])
    any_event = conn.execute("SELECT 1 FROM events WHERE video_id = ? LIMIT 1", (video_id,)).fetchone()
    if not any_event:
        return None
    # Titles and channel names as seen in each Takeout export (dated by export).
    takeout_titles = _rows(conn, """
        SELECT o.title, o.channel_id, o.channel_name, min(i.export_time) AS first_seen,
               max(i.export_time) AS last_seen
        FROM observations o JOIN imports i ON o.run_id = i.active_run_id
        WHERE o.video_id = ? AND o.title IS NOT NULL
        GROUP BY o.title, o.channel_name ORDER BY first_seen""", (video_id,))
    summary = videos(conn, Filters(include_ads=True), video_ids=[video_id])["rows"]
    pinned = conn.execute("SELECT 1 FROM pins WHERE entity_type = 'video' AND entity_id = ?",
                          (video_id,)).fetchone() is not None
    return {"video_id": video_id, "summary": summary[0] if summary else None, "watches": watches,
            "takeout_titles": takeout_titles, "pinned": pinned}


def channel_detail(conn: sqlite3.Connection, channel_id: str, f: Filters) -> dict | None:
    where, params = f.where("watch")
    exists = conn.execute("SELECT 1 FROM events WHERE channel_id = ? LIMIT 1", (channel_id,)).fetchone()
    if not exists:
        return None
    sub = Filters(**{**f.__dict__})
    vids = [r[0] for r in conn.execute(
        f"SELECT DISTINCT video_id FROM events e WHERE {where} AND e.channel_id = ? AND video_id IS NOT NULL",
        params + [channel_id])]
    top = videos(conn, sub, page_size=200, video_ids=vids)["rows"] if vids else []
    by_month = _rows(conn, f"""
        SELECT substr(local_day, 1, 7) AS period, account_id, sum(multiplicity) AS count
        FROM events e WHERE {where} AND e.channel_id = ? GROUP BY period, account_id ORDER BY period""",
                     params + [channel_id])
    names = _rows(conn, """
        SELECT o.channel_name AS name, min(i.export_time) AS first_seen, max(i.export_time) AS last_seen
        FROM observations o JOIN imports i ON o.run_id = i.active_run_id
        WHERE o.channel_id = ? AND o.channel_name IS NOT NULL
        GROUP BY o.channel_name ORDER BY first_seen""", (channel_id,))
    summary = channels(conn, Filters(include_ads=True, q=channel_id), page_size=1)["rows"]
    pinned = conn.execute("SELECT 1 FROM pins WHERE entity_type = 'channel' AND entity_id = ?",
                          (channel_id,)).fetchone() is not None
    return {"channel_id": channel_id, "summary": summary[0] if summary else None, "videos": top,
            "timeline": by_month, "takeout_names": names, "pinned": pinned}


def imports(conn: sqlite3.Connection) -> list[dict]:
    rows = _rows(conn, """
        SELECT i.id, i.account_id, a.label AS account_label, i.source_name, i.export_time,
               i.imported_at, i.summary, i.channel_id,
               (SELECT json_group_array(json_object('kind', kind, 'min_s', min_s, 'max_s', max_s,
                                                    'records', records))
                FROM coverage c WHERE c.run_id = i.active_run_id) AS coverage,
               (SELECT parser_version FROM parse_runs p WHERE p.id = i.active_run_id) AS parser_version
        FROM imports i JOIN accounts a ON a.id = i.account_id ORDER BY i.id DESC""")
    for r in rows:
        r["summary"] = json.loads(r["summary"])
        r["coverage"] = json.loads(r["coverage"] or "[]")
    return rows


def near_pairs(conn: sqlite3.Connection, status: str | None = None) -> list[dict]:
    sql = """SELECT p.*, a.label AS account_label,
                    (SELECT title FROM events e WHERE e.account_id = p.account_id AND e.kind = p.kind
                        AND e.item_key = p.item_key AND e.title IS NOT NULL LIMIT 1) AS title
             FROM near_pairs p JOIN accounts a ON a.id = p.account_id"""
    params: list = []
    if status:
        sql += " WHERE p.status = ?"
        params.append(status)
    sql += " ORDER BY CASE p.status WHEN 'pending' THEN 0 ELSE 1 END, p.distance"
    return _rows(conn, sql, params)
