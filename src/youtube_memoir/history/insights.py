"""Read-only insight queries over canonical events (and current catalog values)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field

PLATFORMS = ("all", "youtube", "music")
GRANULARITIES = {"day": "local_day", "week": "strftime('%Y-W%W', local_day)",
                 "month": "substr(local_day, 1, 7)", "year": "substr(local_day, 1, 4)"}

# A video is a music video when any of its watches, by any account at any time, was on YouTube
# Music. Displays classify watches by their video, not by the single view; stored events keep
# their own platform. The subquery is uncorrelated, so SQLite builds it once per statement along
# the covering events_kind_video index.
MUSIC_VIDEOS = ("SELECT video_id FROM events WHERE kind = 'watch' AND merged_into IS NULL"
                " AND platform = 'music' AND video_id IS NOT NULL")


def music_clause(alias: str = "e") -> str:
    """True for an event whose video is a music video (or, without a video, whose own view was)."""
    p = f"{alias}." if alias else ""
    return (f"(CASE WHEN {p}video_id IS NULL THEN {p}platform = 'music'"
            f" ELSE {p}video_id IN ({MUSIC_VIDEOS}) END)")


@dataclass
class Filters:
    accounts: list[int] = field(default_factory=list)   # empty means every account
    start: str | None = None          # YYYY-MM-DD, local
    end: str | None = None
    platform: str = "all"
    include_ads: bool = False
    q: str | None = None
    no_accounts: bool = False         # an explicit empty selection: nothing matches

    def where(self, kind: str | None, alias: str = "e") -> tuple[str, list]:
        p = f"{alias}." if alias else ""
        clauses = [f"{p}merged_into IS NULL"]
        params: list = []
        if kind:
            clauses.append(f"{p}kind = ?")
            params.append(kind)
        if self.no_accounts:
            clauses.append("0")
        elif self.accounts:
            # Unary + keeps the planner on the covering kind indexes; the unique (account, kind, ...)
            # index looks selective but forces a table read per event.
            clauses.append(f"+{p}account_id IN ({','.join('?' * len(self.accounts))})")
            params.extend(self.accounts)
        if self.start:
            clauses.append(f"{p}local_day >= ?")
            params.append(self.start)
        if self.end:
            clauses.append(f"{p}local_day <= ?")
            params.append(self.end)
        if self.platform in ("youtube", "music"):
            if kind == "search":
                # Searches have no video: each keeps the platform it was made on.
                clauses.append(f"{p}platform = ?")
                params.append(self.platform)
            else:
                clauses.append(music_clause(alias) if self.platform == "music"
                               else f"NOT {music_clause(alias)}")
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
    # Each figure is a grouped scan along one covering index (by day, video, channel or term), which
    # avoids the temporary sort trees that count(DISTINCT ...) needs over all watch events.
    w_watch, p_watch = f.where("watch")
    w_search, p_search = f.where("search")
    days = conn.execute(f"""
        SELECT coalesce(sum(n), 0) AS watches, count(*) AS active_days, min(d) AS first_day,
               max(d) AS last_day
        FROM (SELECT local_day AS d, sum(multiplicity) AS n
              FROM events e WHERE {w_watch} GROUP BY local_day)""", p_watch).fetchone()
    # Watches of music videos (by video, see MUSIC_VIDEOS), along the video index.
    music = conn.execute(f"SELECT coalesce(sum(multiplicity), 0) FROM events e WHERE {w_watch}"
                         f" AND {music_clause()}", p_watch).fetchone()[0]
    vids = conn.execute(f"""
        SELECT count(*) AS videos, coalesce(sum(n > 1), 0) AS rewatched_videos
        FROM (SELECT video_id, sum(multiplicity) AS n FROM events e
              WHERE {w_watch} AND video_id IS NOT NULL GROUP BY video_id)""", p_watch).fetchone()
    # Channels are counted by ID; entries without an ID (rare) by name.
    chans = conn.execute(f"""
        SELECT (SELECT count(*) FROM (SELECT channel_id FROM events e
                                      WHERE {w_watch} AND channel_id IS NOT NULL GROUP BY channel_id))
             + (SELECT count(DISTINCT channel_name) FROM events e
                WHERE {w_watch} AND channel_id IS NULL AND channel_name IS NOT NULL)""",
                         p_watch + p_watch).fetchone()[0]
    searches = conn.execute(f"""
        SELECT coalesce(sum(n), 0) AS searches, count(*) AS terms
        FROM (SELECT sum(multiplicity) AS n FROM events e WHERE {w_search} GROUP BY lower(item_key))""",
                            p_search).fetchone()
    return {
        "totals": {**dict(days), "music_watches": music, "videos": vids["videos"], "channels": chans,
                   **dict(searches),
                   "rewatched_videos": vids["rewatched_videos"]},
        "per_account": _per_account(conn, f),
    }
    # Top lists come from videos(), channels() and search_terms() through their own endpoints, so a
    # page loads them in parallel (each request has its own connection).


def _per_account(conn: sqlite3.Connection, f: Filters) -> list[dict]:
    labels = {r["id"]: r["label"] for r in conn.execute("SELECT id, label FROM accounts")}
    out: dict[int, dict] = {}

    def row(account_id: int) -> dict:
        return out.setdefault(account_id, {"account_id": account_id, "label": labels.get(account_id),
                                           "watches": 0, "searches": 0, "videos": 0,
                                           "first_day": None, "last_day": None})

    for kind in ("watch", "search"):
        where, params = f.where(kind)
        for r in conn.execute(f"""SELECT account_id, sum(n) AS n, min(d) AS first, max(d) AS last
                                  FROM (SELECT account_id, local_day AS d, sum(multiplicity) AS n FROM events e
                                        WHERE {where} GROUP BY local_day, account_id)
                                  GROUP BY account_id""", params):
            acc = row(r["account_id"])
            acc[f"{kind}es" if kind == "search" else "watches"] = r["n"]
            acc["first_day"] = min(filter(None, (acc["first_day"], r["first"])), default=None)
            acc["last_day"] = max(filter(None, (acc["last_day"], r["last"])), default=None)
    where, params = f.where("watch")
    for r in conn.execute(f"""SELECT account_id, count(*) AS n FROM (SELECT DISTINCT video_id, account_id
                              FROM events e WHERE {where} AND video_id IS NOT NULL) GROUP BY account_id""", params):
        row(r["account_id"])["videos"] = r["n"]
    return sorted(out.values(), key=lambda a: (-a["watches"], a["account_id"]))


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


_VIDEO_SORTS = {"watches": "watches", "first": "first_s", "last": "last_s", "accounts": "accounts",
                "video": "title_key"}

# The title a video is shown with: the current catalog title, else the newest Takeout title (the same
# choice as _decorate_videos), for sorting by name.
_TITLE_KEY = """coalesce(
    (SELECT c.title FROM cat.video_current c WHERE c.video_id = e.video_id),
    (SELECT x.title FROM events x WHERE x.kind = 'watch' AND x.video_id = e.video_id AND x.title IS NOT NULL
     ORDER BY x.newest_export DESC, x.time_s DESC LIMIT 1))"""


def _video_text_filter(f: Filters) -> tuple[str, list]:
    if not f.q:
        return "", []
    like = _like(f.q)
    return (" AND (e.title LIKE ? ESCAPE '\\' OR e.video_id = ? OR e.channel_name LIKE ? ESCAPE '\\'"
            " OR e.video_id IN (SELECT video_id FROM cat.video_current WHERE title LIKE ? ESCAPE '\\'))",
            [like, f.q.strip(), like, like])


def _source(f: Filters, ids: list[str] | None = None) -> str:
    """Text filters need title and channel name, which no index holds: one sequential table scan is
    far faster than walking a covering index and reading each row from the table (801 -> 100 ms
    on 75k events)."""
    return "events e NOT INDEXED" if f.q and ids is None else "events e"


def videos(conn: sqlite3.Connection, f: Filters, sort: str = "watches", desc: bool = True,
           page: int = 1, page_size: int = 50, video_ids: list[str] | None = None, *, min_watches: int = 1) -> dict:
    where, params = f.where("watch")
    extra, extra_params = _video_text_filter(f)
    where += extra + " AND e.video_id IS NOT NULL"
    params = params + extra_params
    if video_ids is not None:
        where += f" AND e.video_id IN ({','.join('?' * len(video_ids))})"
        params += video_ids
    order = _VIDEO_SORTS.get(sort, "watches")
    direction = "DESC" if desc else "ASC"
    src = _source(f, video_ids)
    having = " HAVING sum(e.multiplicity) >= ?" if min_watches > 1 else ""
    grouped_params = params + ([min_watches] if having else [])
    total = conn.execute(f"""SELECT count(*) FROM (
        SELECT video_id FROM {src} WHERE {where} GROUP BY video_id{having})""", grouped_params).fetchone()[0]
    if order == "title_key":
        # Alphabetical, ignoring case; videos without any title go last in either direction.
        title_col = f", {_TITLE_KEY} AS title_key"
        order_by = f"title_key IS NULL, title_key COLLATE NOCASE {direction}"
    else:
        title_col = ""
        order_by = f"{order} {direction}"
    rows = _rows(conn, f"""
        SELECT e.video_id, sum(e.multiplicity) AS watches, min(e.time_s) AS first_s,
               max(e.time_s) AS last_s, count(DISTINCT e.account_id) AS accounts{title_col}
        FROM {src} WHERE {where}
        GROUP BY e.video_id{having} ORDER BY {order_by}, e.video_id
        LIMIT ? OFFSET ?""", grouped_params + [page_size, (max(page, 1) - 1) * page_size])
    for r in rows:
        r.pop("title_key", None)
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
    # The music mark belongs to the video (any view on YouTube Music), whatever the filters.
    music = {r[0] for r in conn.execute(
        f"SELECT DISTINCT video_id FROM events WHERE kind = 'watch' AND merged_into IS NULL"
        f" AND platform = 'music' AND video_id IN ({marks})", ids)}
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
        row["music"] = vid in music
        row["per_account"] = per_acc.get(vid, {})
        row["per_year"] = per_year.get(vid, {})


_CHANNEL_SORTS = {"watches": "watches", "videos": "videos", "accounts": "accounts", "first": "first_s", "last": "last_s"}


def channels(conn: sqlite3.Connection, f: Filters, sort: str = "watches", desc: bool = True,
             page: int = 1, page_size: int = 50) -> dict:
    where, params = f.where("watch")
    where += " AND e.channel_id IS NOT NULL"
    if f.q:
        where += (" AND (e.channel_name LIKE ? ESCAPE '\\' OR e.channel_id = ? OR e.channel_id IN "
                  "(SELECT channel_id FROM cat.channel_current WHERE title LIKE ? ESCAPE '\\'))")
        params = params + [_like(f.q), f.q.strip(), _like(f.q)]
    order = _CHANNEL_SORTS.get(sort, "watches")
    src = _source(f)
    total = conn.execute(f"SELECT count(*) FROM (SELECT channel_id FROM {src} WHERE {where} GROUP BY channel_id)",
                         params).fetchone()[0]
    rows = _rows(conn, f"""
        SELECT e.channel_id, sum(e.multiplicity) AS watches, count(DISTINCT e.video_id) AS videos,
               min(e.time_s) AS first_s, max(e.time_s) AS last_s,
               count(DISTINCT e.account_id) AS accounts
        FROM {src} WHERE {where}
        GROUP BY e.channel_id ORDER BY {order} {'DESC' if desc else 'ASC'}, e.channel_id
        LIMIT ? OFFSET ?""", params + [page_size, (max(page, 1) - 1) * page_size])
    per_acc: dict[str, dict] = {}
    if rows:
        ids = [r["channel_id"] for r in rows]
        for r in conn.execute(f"""SELECT e.channel_id, e.account_id, sum(e.multiplicity) AS n FROM {src}
                                  WHERE {where} AND e.channel_id IN ({','.join('?' * len(ids))})
                                  GROUP BY e.channel_id, e.account_id""", params + ids):
            per_acc.setdefault(r["channel_id"], {})[str(r["account_id"])] = r["n"]
    for row in rows:
        row["per_account"] = per_acc.get(row["channel_id"], {})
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
    order = {"count": "count", "first": "first_s", "last": "last_s", "term": "term", "accounts": "accounts"}.get(sort, "count")
    total = conn.execute(f"SELECT count(*) FROM (SELECT 1 FROM events e WHERE {where} GROUP BY lower(item_key))",
                         params).fetchone()[0]
    rows = _rows(conn, f"""
        SELECT lower(e.item_key) AS term, sum(e.multiplicity) AS count, min(e.time_s) AS first_s,
               max(e.time_s) AS last_s, count(DISTINCT e.account_id) AS accounts,
               group_concat(DISTINCT e.account_id) AS account_ids
        FROM events e WHERE {where}
        GROUP BY term ORDER BY {order} {'DESC' if desc else 'ASC'}, term
        LIMIT ? OFFSET ?""", params + [page_size, (max(page, 1) - 1) * page_size])
    per_acc: dict[str, dict] = {}
    if rows:
        terms = [r["term"] for r in rows]
        for r in conn.execute(f"""SELECT lower(e.item_key) AS term, e.account_id, sum(e.multiplicity) AS n
                                  FROM events e WHERE {where} AND lower(e.item_key) IN ({','.join('?' * len(terms))})
                                  GROUP BY term, e.account_id""", params + terms):
            per_acc.setdefault(r["term"], {})[str(r["account_id"])] = r["n"]
    for row in rows:
        row["account_ids"] = [int(x) for x in (row["account_ids"] or "").split(",") if x]
        row["per_account"] = per_acc.get(row["term"], {})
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
        FROM events e WHERE {where} ORDER BY e.time_s DESC, e.id DESC LIMIT ? OFFSET ?""",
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


def _pinned(conn: sqlite3.Connection, entity_type: str, entity_id: str) -> bool:
    return conn.execute("SELECT 1 FROM pins WHERE entity_type = ? AND entity_id = ?",
                        (entity_type, entity_id)).fetchone() is not None


def unwatched_video_detail(conn: sqlite3.Connection, video_id: str) -> dict:
    """A video known only from playlists, comments or other lists: the same shape, without watches."""
    return {"video_id": video_id, "summary": None, "watches": [], "takeout_titles": [],
            "pinned": _pinned(conn, "video", video_id)}


def unwatched_channel_detail(conn: sqlite3.Connection, channel_id: str) -> dict:
    """A subscribed channel never watched."""
    return {"channel_id": channel_id, "summary": None, "videos": [], "timeline": [], "takeout_names": [],
            "pinned": _pinned(conn, "channel", channel_id)}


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
