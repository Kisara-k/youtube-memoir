"""Read-only queries over the other Takeout lists (``shown_list_items``, see schema migration 4).

Volumes are small (thousands of rows), so rows are joined, filtered, sorted and paged in Python;
watch figures come from the covering event indexes. ``channel_id`` means the subscribed channel for
subscriptions, the author (the user's own channel) for comments and live chats, and the owner for
uploads and channels, so every query names its kinds.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from .insights import Filters

WATCHED = "kind = 'watch' AND merged_into IS NULL AND is_ad = 0 AND video_id IS NOT NULL"
MESSAGE_KINDS = ("comment", "live_chat")
SAVED_KINDS = ("clip", "music", "upload")


def _chunks(ids: list[str], size: int = 500):
    for start in range(0, len(ids), size):
        yield ids[start:start + size]


def _items(conn: sqlite3.Connection, kinds: tuple[str, ...], f: Filters | None = None,
           extra: str = "", params: tuple = ()) -> list[dict]:
    sql = (f"SELECT * FROM shown_list_items WHERE kind IN ({','.join('?' * len(kinds))})" + extra)
    args: list[Any] = [*kinds, *params]
    if f is not None:
        if f.no_accounts:
            return []
        if f.accounts:
            sql += f" AND account_id IN ({','.join('?' * len(f.accounts))})"
            args += f.accounts
    out = []
    for r in conn.execute(sql, args):
        row = dict(r)
        row["data"] = json.loads(row["data"])
        out.append(row)
    return out


def _page(rows: list[dict], sort_key, desc: bool, page: int, page_size: int) -> dict:
    present = [r for r in rows if sort_key(r) is not None]
    missing = [r for r in rows if sort_key(r) is None]      # no value: last in either direction
    present.sort(key=sort_key, reverse=desc)
    ordered = present + missing
    start = (max(page, 1) - 1) * page_size
    return {"total": len(ordered), "page": page, "page_size": page_size, "rows": ordered[start:start + page_size]}


def _text_key(value: str | None) -> str | None:
    return value.casefold() if value else None


def _matches(q: str | None, *values: str | None) -> bool:
    if not q:
        return True
    q = q.casefold()
    return any(v and q in v.casefold() for v in values)


# Video and channel facts --------------------------------------------------------------------

def video_meta(conn: sqlite3.Connection, ids: list[str]) -> dict[str, dict]:
    """Title and channel as shown elsewhere: catalog first, then the newest Takeout title, then a
    title the lists carry (upload title, library song)."""
    out: dict[str, dict] = {i: {"title": None, "channel_id": None, "channel_name": None,
                                "availability": "unknown", "title_changed": False, "duration_s": None}
                            for i in ids}
    for chunk in _chunks(list(out)):
        marks = ",".join("?" * len(chunk))
        for r in conn.execute(f"""SELECT video_id, title, channel_id, channel_name FROM events
                                  WHERE kind = 'watch' AND video_id IN ({marks})
                                    AND (title IS NOT NULL OR channel_name IS NOT NULL)
                                  ORDER BY newest_export, time_s""", chunk):
            m = out[r["video_id"]]                          # newest row comes last and wins
            m["title"] = r["title"] or m["title"]
            m["channel_id"] = r["channel_id"] or m["channel_id"]
            m["channel_name"] = r["channel_name"] or m["channel_name"]
        for r in conn.execute(f"""SELECT video_id, title FROM list_items WHERE video_id IN ({marks})
                                  AND kind IN ('upload', 'music') AND title IS NOT NULL""", chunk):
            out[r["video_id"]]["title"] = out[r["video_id"]]["title"] or r["title"]
        for r in conn.execute(f"""SELECT video_id, title, channel_id, channel_title, availability, title_versions,
                                         duration_s FROM cat.video_current WHERE video_id IN ({marks})""", chunk):
            m = out[r["video_id"]]
            m["title"] = r["title"] or m["title"]
            m["channel_id"] = r["channel_id"] or m["channel_id"]
            m["channel_name"] = r["channel_title"] or m["channel_name"]
            m["availability"] = r["availability"]
            m["title_changed"] = (r["title_versions"] or 1) > 1
            m["duration_s"] = r["duration_s"]
    return out


def watch_counts(conn: sqlite3.Connection, ids: list[str], f: Filters | None = None) -> dict[str, dict]:
    """Watches, first and last watch per video (non-ad, non-merged), within the filters if given."""
    where, params = (f.where("watch") if f else ("merged_into IS NULL AND kind = 'watch' AND is_ad = 0", []))
    out: dict[str, dict] = {}
    for chunk in _chunks(list(dict.fromkeys(ids))):
        for r in conn.execute(f"""SELECT video_id, sum(multiplicity) AS n, min(time_s) AS first_s,
                                         max(time_s) AS last_s FROM events e
                                  WHERE {where} AND e.video_id IN ({','.join('?' * len(chunk))})
                                  GROUP BY video_id""", params + chunk):
            out[r["video_id"]] = {"watches": r["n"], "first_s": r["first_s"], "last_s": r["last_s"],
                                  "per_account": {}}
        for r in conn.execute(f"""SELECT video_id, account_id, sum(multiplicity) AS n FROM events e
                                  WHERE {where} AND e.video_id IN ({','.join('?' * len(chunk))})
                                  GROUP BY video_id, account_id""", params + chunk):
            out[r["video_id"]]["per_account"][str(r["account_id"])] = r["n"]
    return out


def _decorate(conn: sqlite3.Connection, rows: list[dict], f: Filters | None = None) -> None:
    ids = [r["video_id"] for r in rows if r.get("video_id")]
    meta, counts = video_meta(conn, ids), watch_counts(conn, ids, f)
    for r in rows:
        vid = r.get("video_id")
        m = meta.get(vid, {})
        r["video_title"] = m.get("title")
        r["video_channel_id"] = m.get("channel_id")
        r["video_channel_name"] = m.get("channel_name")
        r["availability"] = m.get("availability", "unknown")
        r["title_changed"] = m.get("title_changed", False)
        r["duration_s"] = m.get("duration_s")
        c = counts.get(vid, {})
        r["watches"] = c.get("watches", 0)
        r["last_watch_s"] = c.get("last_s")
        r["per_account"] = c.get("per_account", {})


# Playlists ----------------------------------------------------------------------------------

_PLAYLIST_SORTS = {"title": lambda r: _text_key(r["title"]), "videos": lambda r: r["videos"],
                   "watched": lambda r: r["watched"], "created": lambda r: r["created_s"],
                   "updated": lambda r: r["updated_s"], "account": lambda r: r["account_id"]}


def playlists(conn: sqlite3.Connection, f: Filters, sort: str = "updated", desc: bool = True,
              page: int = 1, page_size: int = 200) -> dict:
    items = _items(conn, ("playlist", "playlist_video"), f)
    entries: dict[str, list[dict]] = {}
    for i in items:
        if i["kind"] == "playlist_video":
            entries.setdefault(i["parent_id"], []).append(i)
    watched = set(watch_counts(conn, [i["video_id"] for i in items if i["kind"] == "playlist_video"]))
    rows = []
    for p in items:
        if p["kind"] != "playlist" or not _matches(f.q, p["title"]):
            continue
        videos = sorted(entries.get(p["item_id"], []), key=lambda v: v["position"] or 0)
        rows.append({"playlist_id": p["item_id"], "item_id": p["item_id"], "account_id": p["account_id"],
                     "title": p["title"], "visibility": p["data"].get("visibility"),
                     "order": p["data"].get("order"), "created_s": p["time_s"],
                     "updated_s": p["data"].get("updated_s"), "videos": len(videos),
                     "watched": len({v["video_id"] for v in videos} & watched),
                     "cover_video_id": videos[0]["video_id"] if videos else None,
                     "from_file_only": bool(p["data"].get("from_file_only"))})
    return _page(rows, _PLAYLIST_SORTS.get(sort, _PLAYLIST_SORTS["updated"]), desc, page, page_size)


def playlist(conn: sqlite3.Connection, playlist_id: str) -> dict | None:
    found = _items(conn, ("playlist",), extra=" AND item_id = ?", params=(playlist_id,))
    if not found:
        return None
    p = found[0]
    ids = playlist_video_ids(conn, playlist_id)
    meta, counts = video_meta(conn, ids), watch_counts(conn, ids)
    return {"playlist_id": p["item_id"], "title": p["title"], "account_id": p["account_id"],
            "visibility": p["data"].get("visibility"), "order": p["data"].get("order"),
            "created_s": p["time_s"], "updated_s": p["data"].get("updated_s"), "videos": len(ids),
            "watched": len(set(ids) & set(counts)),
            "untitled": sum(1 for i in set(ids) if not meta[i]["title"]),
            "export_time": p["export_time"], "from_file_only": bool(p["data"].get("from_file_only"))}


def playlist_video_ids(conn: sqlite3.Connection, playlist_id: str) -> list[str]:
    return [r[0] for r in conn.execute("""SELECT video_id FROM shown_list_items WHERE kind = 'playlist_video'
                                          AND parent_id = ? ORDER BY position""", (playlist_id,))]


_ENTRY_SORTS = {"position": lambda r: r["position"], "added": lambda r: r["time_s"],
                "title": lambda r: _text_key(r["video_title"]), "watches": lambda r: r["watches"],
                "last": lambda r: r["last_watch_s"], "channel": lambda r: _text_key(r["video_channel_name"])}


def playlist_videos(conn: sqlite3.Connection, playlist_id: str, sort: str = "position", desc: bool = False,
                    page: int = 1, page_size: int = 100, q: str | None = None) -> dict:
    rows = _items(conn, ("playlist_video",), extra=" AND parent_id = ?", params=(playlist_id,))
    _decorate(conn, rows)
    rows = [r for r in rows if _matches(q, r["video_title"], r["video_channel_name"], r["video_id"])]
    for r in rows:
        r.pop("data", None)
    return _page(rows, _ENTRY_SORTS.get(sort, _ENTRY_SORTS["position"]), desc, page, page_size)


_UNION_SORTS = {"added": lambda r: r["first_added_s"], "title": lambda r: _text_key(r["video_title"]),
                "playlists": lambda r: (len(r["playlists"]), r["first_added_s"] or 0),
                "watches": lambda r: r["watches"], "last": lambda r: r["last_watch_s"],
                "channel": lambda r: _text_key(r["video_channel_name"])}


def playlist_union(conn: sqlite3.Connection, f: Filters, playlist_ids: list[str] | None = None,
                   sort: str = "added", desc: bool = True, page: int = 1, page_size: int = 100,
                   min_playlists: int = 1) -> dict:
    """The videos of several playlists as one list: one row per video, tagged with every chosen
    playlist that holds it; "first added" is the earliest time it was added to any of them."""
    extra, params = "", ()
    if playlist_ids:
        extra, params = f" AND parent_id IN ({','.join('?' * len(playlist_ids))})", tuple(playlist_ids)
    entries = _items(conn, ("playlist_video",), f, extra, params)
    titles = {p["item_id"]: p["title"] for p in _items(conn, ("playlist",), f)}
    by_video: dict[str, dict] = {}
    for e in entries:
        row = by_video.setdefault(e["video_id"], {"video_id": e["video_id"], "playlists": [], "first_added_s": None})
        row["playlists"].append({"playlist_id": e["parent_id"], "title": titles.get(e["parent_id"]),
                                 "account_id": e["account_id"], "position": e["position"], "added_s": e["time_s"]})
        if e["time_s"] is not None and (row["first_added_s"] is None or e["time_s"] < row["first_added_s"]):
            row["first_added_s"] = e["time_s"]
    rows = list(by_video.values())
    for r in rows:
        # The playlist it went into first leads; undated entries last.
        r["playlists"].sort(key=lambda p: (p["added_s"] is None, p["added_s"] or 0, p["title"] or ""))
    overlap = sum(1 for r in rows if len({p["playlist_id"] for p in r["playlists"]}) > 1)
    rows = [r for r in rows if len({p["playlist_id"] for p in r["playlists"]}) >= min_playlists]
    _decorate(conn, rows)
    rows = [r for r in rows if _matches(f.q, r["video_title"], r["video_channel_name"], r["video_id"])]
    out = _page(rows, _UNION_SORTS.get(sort, _UNION_SORTS["added"]), desc, page, page_size)
    out["entries"] = len(entries)
    out["in_several"] = overlap
    return out


# Subscriptions ------------------------------------------------------------------------------

_SUB_SORTS = {"name": lambda r: _text_key(r["name"]), "watches": lambda r: r["watches"],
              "videos": lambda r: r["videos"], "last": lambda r: r["last_s"], "first": lambda r: r["first_s"],
              "accounts": lambda r: len(r["account_ids"])}


def subscriptions(conn: sqlite3.Connection, f: Filters, sort: str = "watches", desc: bool = True,
                  page: int = 1, page_size: int = 100, only: str | None = None) -> dict:
    by_channel: dict[str, dict] = {}
    for s in _items(conn, ("subscription",), f):
        row = by_channel.setdefault(s["item_id"], {"channel_id": s["item_id"], "takeout_name": s["title"],
                                                   "account_ids": [], "watches": 0, "videos": 0,
                                                   "first_s": None, "last_s": None, "per_account": {}})
        row["account_ids"].append(s["account_id"])
    ids = list(by_channel)
    where, params = f.where("watch")
    for chunk in _chunks(ids):
        marks = ",".join("?" * len(chunk))
        for r in conn.execute(f"""SELECT channel_id, sum(multiplicity) AS n, count(DISTINCT video_id) AS v,
                                         min(time_s) AS first_s, max(time_s) AS last_s FROM events e
                                  WHERE {where} AND e.channel_id IN ({marks}) GROUP BY channel_id""",
                              params + chunk):
            by_channel[r["channel_id"]].update(watches=r["n"], videos=r["v"], first_s=r["first_s"],
                                               last_s=r["last_s"])
        for r in conn.execute(f"""SELECT channel_id, account_id, sum(multiplicity) AS n FROM events e
                                  WHERE {where} AND e.channel_id IN ({marks}) GROUP BY channel_id, account_id""",
                              params + chunk):
            by_channel[r["channel_id"]]["per_account"][str(r["account_id"])] = r["n"]
        for r in conn.execute(f"""SELECT channel_id, title, handle, avatar_url, availability, name_versions
                                  FROM cat.channel_current WHERE channel_id IN ({marks})""", chunk):
            by_channel[r["channel_id"]].update(name=r["title"], handle=r["handle"], avatar_url=r["avatar_url"],
                                               availability=r["availability"],
                                               name_changed=(r["name_versions"] or 1) > 1)
    rows = []
    for row in by_channel.values():
        row.setdefault("name", None)
        row["name"] = row["name"] or row["takeout_name"]
        row.setdefault("handle", None)
        row.setdefault("avatar_url", None)
        row.setdefault("availability", "unknown")
        row.setdefault("name_changed", False)
        row["account_ids"] = sorted(set(row["account_ids"]))
        if only == "unwatched" and row["watches"]:
            continue
        if only == "watched" and not row["watches"]:
            continue
        if _matches(f.q, row["name"], row["takeout_name"], row["handle"], row["channel_id"]):
            rows.append(row)
    return _page(rows, _SUB_SORTS.get(sort, _SUB_SORTS["watches"]), desc, page, page_size)


def subscribed_channels(conn: sqlite3.Connection, ids: list[str]) -> set[str]:
    out: set[str] = set()
    for chunk in _chunks(ids):
        out |= {r[0] for r in conn.execute(
            f"""SELECT DISTINCT item_id FROM shown_list_items WHERE kind = 'subscription'
                AND item_id IN ({','.join('?' * len(chunk))})""", chunk)}
    return out


def subscribed_by(conn: sqlite3.Connection, channel_id: str) -> list[int]:
    return sorted({r[0] for r in conn.execute(
        "SELECT account_id FROM shown_list_items WHERE kind = 'subscription' AND item_id = ?", (channel_id,))})


def subscription_name(conn: sqlite3.Connection, channel_id: str) -> str | None:
    row = conn.execute("""SELECT title FROM shown_list_items WHERE kind = 'subscription' AND item_id = ?
                          AND title IS NOT NULL ORDER BY export_time DESC LIMIT 1""", (channel_id,)).fetchone()
    return row[0] if row else None


# Comments and live chats --------------------------------------------------------------------

def _local_day(ts: int | None, tz: ZoneInfo) -> str | None:
    return datetime.fromtimestamp(ts, tz).date().isoformat() if ts is not None else None


_MESSAGE_SORTS = {"time": lambda r: (r["time_s"] or 0, r["item_id"]),
                  "video": lambda r: _text_key(r["video_title"]), "watches": lambda r: r["watches"],
                  "account": lambda r: r["account_id"], "text": lambda r: _text_key(r["text"])}


def messages(conn: sqlite3.Connection, f: Filters, kind: str, tz_name: str, page: int = 1,
             page_size: int = 100, desc: bool = True, sort: str = "time") -> dict:
    if kind not in MESSAGE_KINDS:
        raise ValueError("kind must be comment or live_chat")
    tz = ZoneInfo(tz_name)
    items = _items(conn, (kind,), f)
    _decorate(conn, items)
    authors = {r["channel_id"]: r["title"] for r in _items(conn, ("channel",)) if r["channel_id"]}
    for r in conn.execute("SELECT channel_id, channel_title FROM accounts WHERE channel_id IS NOT NULL"):
        authors.setdefault(r[0], r[1])
    rows, years = [], {}
    for i in items:
        day = _local_day(i["time_s"], tz)
        if (f.start and (day is None or day < f.start)) or (f.end and (day is None or day > f.end)):
            continue
        if not _matches(f.q, i["text"], i["video_title"], i["video_channel_name"]):
            continue
        if day:
            key = (day[:4], i["account_id"])
            years[key] = years.get(key, 0) + 1
        rows.append({"item_id": i["item_id"], "kind": i["kind"], "account_id": i["account_id"],
                     "time_s": i["time_s"], "local_day": day, "text": i["text"],
                     "segments": i["data"].get("segments", []), "price": i["data"].get("price"),
                     "is_reply": bool(i["parent_id"]), "parent_id": i["parent_id"],
                     "author_channel_id": i["channel_id"], "author_name": authors.get(i["channel_id"]),
                     "video_id": i["video_id"], "video_title": i["video_title"],
                     "video_channel_id": i["video_channel_id"], "video_channel_name": i["video_channel_name"],
                     "availability": i["availability"], "title_changed": i["title_changed"],
                     "duration_s": i["duration_s"], "watches": i["watches"], "last_watch_s": i["last_watch_s"],
                     "per_account": i["per_account"]})
    out = _page(rows, _MESSAGE_SORTS.get(sort, _MESSAGE_SORTS["time"]), desc, page, page_size)
    # Per year and account, in the timeline shape the charts use.
    out["timeline"] = [{"period": y, "account_id": a, "count": n} for (y, a), n in sorted(years.items())]
    return out


# Clips, music library, uploads --------------------------------------------------------------

_SAVED_SORTS = {"time": lambda r: r["time_s"], "title": lambda r: _text_key(r["title"]),
                "watches": lambda r: r["watches"], "video": lambda r: _text_key(r["video_title"]),
                "accounts": lambda r: len(r["account_ids"]), "last": lambda r: r["last_watch_s"],
                "part": lambda r: r.get("start_s"), "privacy": lambda r: _text_key(r.get("privacy"))}


def saved(conn: sqlite3.Connection, f: Filters, kind: str, sort: str = "time", desc: bool = True,
          page: int = 1, page_size: int = 100) -> dict:
    if kind not in SAVED_KINDS:
        raise ValueError("kind must be clip, music or upload")
    merged: dict[str, dict] = {}
    for i in _items(conn, (kind,), f):
        row = merged.get(i["item_id"])
        if row is None:
            row = merged[i["item_id"]] = {"item_id": i["item_id"], "kind": kind, "title": i["title"],
                                          "text": i["text"], "time_s": i["time_s"], "video_id": i["video_id"],
                                          "account_ids": [], **i["data"]}
        row["account_ids"] = sorted({*row["account_ids"], i["account_id"]})
    rows = list(merged.values())
    _decorate(conn, rows)
    rows = [r for r in rows if _matches(f.q, r["title"], r["video_title"], r.get("album"),
                                        *(r.get("artists") or []))]
    default = "title" if kind == "music" else "time"
    return _page(rows, _SAVED_SORTS.get(sort, _SAVED_SORTS[default]), desc, page, page_size)


# Per video and channel ----------------------------------------------------------------------

def for_video(conn: sqlite3.Connection, video_id: str) -> dict:
    """Everything the lists know about one video (for its page)."""
    items = _items(conn, ("playlist_video", "comment", "live_chat", "clip", "music", "upload"),
                   extra=" AND video_id = ?", params=(video_id,))
    titles = {}
    pids = sorted({i["parent_id"] for i in items if i["kind"] == "playlist_video"})
    if pids:
        for r in _items(conn, ("playlist",), extra=f" AND item_id IN ({','.join('?' * len(pids))})",
                        params=tuple(pids)):
            titles[r["item_id"]] = r["title"]
    out: dict[str, list] = {"playlists": [], "comments": [], "live_chats": [], "clips": [], "music": [],
                            "uploads": []}
    for i in sorted(items, key=lambda x: (x["time_s"] or 0)):
        base = {"account_id": i["account_id"], "time_s": i["time_s"]}
        if i["kind"] == "playlist_video":
            out["playlists"].append({**base, "playlist_id": i["parent_id"], "title": titles.get(i["parent_id"]),
                                     "position": i["position"]})
        elif i["kind"] in MESSAGE_KINDS:
            out["comments" if i["kind"] == "comment" else "live_chats"].append(
                {**base, "item_id": i["item_id"], "text": i["text"], "segments": i["data"].get("segments", []),
                 "is_reply": bool(i["parent_id"])})
        elif i["kind"] == "clip":
            out["clips"].append({**base, "item_id": i["item_id"], "title": i["title"], **i["data"]})
        elif i["kind"] == "music":
            out["music"].append({**base, "title": i["title"], **i["data"]})
        else:
            out["uploads"].append({**base, "title": i["title"], **i["data"]})
    return out


def known_video(conn: sqlite3.Connection, video_id: str) -> bool:
    return conn.execute("SELECT 1 FROM list_items WHERE video_id = ? LIMIT 1", (video_id,)).fetchone() is not None


def lists_summary(conn: sqlite3.Connection, f: Filters) -> dict:
    """Counts for navigation and overview: what the shown lists hold under the account filter."""
    out = {k: 0 for k in ("playlist", "playlist_video", "subscription", "comment", "live_chat", "clip", "music",
                          "upload")}
    if f.no_accounts:
        return out
    sql, args = "SELECT kind, count(*) FROM shown_list_items", []
    if f.accounts:
        sql += f" WHERE account_id IN ({','.join('?' * len(f.accounts))})"
        args = list(f.accounts)
    for kind, n in conn.execute(sql + " GROUP BY kind", args):
        if kind in out:
            out[kind] = n
    return out
