"""Fetch and refresh video and channel details into the versioned catalog."""

from __future__ import annotations

import copy
import json
import math
import re
from collections.abc import Callable
from typing import Any

import httpx

from .. import parallel
from ..library import Library, now
from ..progress import Progress
from . import versions
from .youtube import BATCH, ApiError, QuotaExceeded, YouTubeClient, classify_oembed, quota_day

Cancelled = Callable[[], bool]

_DURATION = re.compile(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")

VIDEO_CORE = {"snippet": ["channelId", "publishedAt", "categoryId", "tags", "defaultLanguage",
                          "defaultAudioLanguage", "liveBroadcastContent"],
              "contentDetails": ["duration", "dimension", "definition", "caption", "licensedContent",
                                 "projection", "contentRating", "regionRestriction", "hasCustomThumbnail"],
              "topicDetails": None}
CHANNEL_CORE = {"snippet": ["customUrl", "publishedAt", "country", "defaultLanguage"],
                "topicDetails": None, "status": None}


def duration_seconds(value: str | None) -> int | None:
    if not value:
        return None
    m = _DURATION.fullmatch(value)
    if not m:
        return None
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def _take(item: dict, spec: dict) -> dict:
    """Move the listed fields (None = whole part) out of ``item`` into a new dict."""
    out: dict = {}
    for part, fields in spec.items():
        src = item.get(part)
        if not isinstance(src, dict):
            continue
        if fields is None:
            out[part] = item.pop(part)
            continue
        picked = {f: src.pop(f) for f in fields if f in src}
        if picked:
            out[part] = picked
    return out


def _prune(d: Any) -> Any:
    if isinstance(d, dict):
        cleaned = {k: _prune(v) for k, v in d.items()}
        return {k: v for k, v in cleaned.items() if v not in ({}, None)}
    return d


def split_video(item: dict) -> dict[str, Any]:
    """Split an API video item into groups by rate of change; every field lands in one group."""
    item = copy.deepcopy(item)
    for k in ("kind", "etag", "id"):
        item.pop(k, None)
    snippet = item.get("snippet", {})
    groups: dict[str, Any] = {
        "title": {"title": snippet.pop("title", None)},
        "description": {"description": snippet.pop("description", "")},
        "thumbs": snippet.pop("thumbnails", {}),
    }
    snippet.pop("channelTitle", None)       # belongs to the channel; kept unversioned in video_current
    snippet.pop("localized", None)          # duplicate of title/description in the default language
    groups["core"] = _take(item, VIDEO_CORE)
    groups["status"] = item.pop("status", {})
    stats = dict(item.pop("statistics", {}) or {})
    live = item.get("liveStreamingDetails") or {}
    if "concurrentViewers" in live:
        stats["concurrentViewers"] = live.pop("concurrentViewers")
    groups["stats"] = stats
    groups["extra"] = _prune(item)
    return groups


def split_channel(item: dict) -> dict[str, Any]:
    item = copy.deepcopy(item)
    for k in ("kind", "etag", "id"):
        item.pop(k, None)
    snippet = item.get("snippet", {})
    branding = item.get("brandingSettings", {})
    channel_branding = branding.get("channel", {})
    channel_branding.pop("description", None)   # duplicates snippet.description
    channel_branding.pop("title", None)         # duplicates snippet.title
    thumbs = snippet.pop("thumbnails", {}) or {}
    image = branding.pop("image", {}) or {}
    groups: dict[str, Any] = {
        "name": {"title": snippet.pop("title", None)},
        "description": {"description": snippet.pop("description", "")},
        "images": {"avatar": (thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {}).get("url"),
                   "banner": image.get("bannerExternalUrl")},
    }
    snippet.pop("localized", None)
    groups["core"] = _take(item, CHANNEL_CORE)
    groups["stats"] = item.pop("statistics", {}) or {}
    groups["extra"] = _prune(item)
    return groups


# Catalog writes ------------------------------------------------------------------------------

def _ensure_entity(conn, entity_type: str, entity_id: str, ts: int) -> None:
    conn.execute("INSERT OR IGNORE INTO entities(entity_type, entity_id, first_seen) VALUES(?,?,?)",
                 (entity_type, entity_id, ts))


def _set_availability(conn, entity_type: str, entity_id: str, status: str, ts: int,
                      evidence: dict | None = None) -> None:
    versions.record(conn, entity_type, entity_id, "availability", {"status": status, **(evidence or {})}, ts)
    conn.execute("UPDATE entities SET availability = ?, last_fetched = ? WHERE entity_type = ? "
                 "AND entity_id = ?", (status, ts, entity_type, entity_id))


def _current(conn, entity_type: str, entity_id: str, grp: str) -> dict:
    row = versions.latest(conn, entity_type, entity_id, grp)
    return json.loads(row["payload"]) if row else {}


def update_video_current(conn, video_id: str, channel_title: str | None = None) -> None:
    title = _current(conn, "video", video_id, "title").get("title")
    core = _current(conn, "video", video_id, "core")
    stats = _current(conn, "video", video_id, "stats")
    entity = conn.execute("SELECT availability FROM entities WHERE entity_type = 'video' AND entity_id = ?",
                          (video_id,)).fetchone()
    n_titles = conn.execute("SELECT count(*) FROM versions WHERE entity_type = 'video' AND entity_id = ? "
                            "AND grp = 'title'", (video_id,)).fetchone()[0]
    snippet = core.get("snippet", {})
    old = conn.execute("SELECT channel_title FROM video_current WHERE video_id = ?", (video_id,)).fetchone()
    conn.execute(
        """INSERT INTO video_current(video_id, title, channel_id, channel_title, published_at, duration_s,
               category_id, view_count, like_count, availability, title_versions)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(video_id) DO UPDATE SET title=excluded.title, channel_id=excluded.channel_id,
               channel_title=excluded.channel_title, published_at=excluded.published_at,
               duration_s=excluded.duration_s, category_id=excluded.category_id,
               view_count=excluded.view_count, like_count=excluded.like_count,
               availability=excluded.availability, title_versions=excluded.title_versions""",
        (video_id, title, snippet.get("channelId"),
         channel_title or (old["channel_title"] if old else None), snippet.get("publishedAt"),
         duration_seconds(core.get("contentDetails", {}).get("duration")), snippet.get("categoryId"),
         _int(stats.get("viewCount")), _int(stats.get("likeCount")),
         entity["availability"] if entity else "unknown", max(n_titles, 1)))


def update_channel_current(conn, channel_id: str) -> None:
    name = _current(conn, "channel", channel_id, "name").get("title")
    core = _current(conn, "channel", channel_id, "core")
    images = _current(conn, "channel", channel_id, "images")
    stats = _current(conn, "channel", channel_id, "stats")
    entity = conn.execute("SELECT availability FROM entities WHERE entity_type = 'channel' AND entity_id = ?",
                          (channel_id,)).fetchone()
    n_names = conn.execute("SELECT count(*) FROM versions WHERE entity_type = 'channel' AND entity_id = ? "
                           "AND grp = 'name'", (channel_id,)).fetchone()[0]
    conn.execute(
        """INSERT INTO channel_current(channel_id, title, handle, avatar_url, banner_url, subscriber_count,
               video_count, availability, name_versions) VALUES(?,?,?,?,?,?,?,?,?)
           ON CONFLICT(channel_id) DO UPDATE SET title=excluded.title, handle=excluded.handle,
               avatar_url=excluded.avatar_url, banner_url=excluded.banner_url,
               subscriber_count=excluded.subscriber_count, video_count=excluded.video_count,
               availability=excluded.availability, name_versions=excluded.name_versions""",
        (channel_id, name, core.get("snippet", {}).get("customUrl"), images.get("avatar"),
         images.get("banner"), _int(stats.get("subscriberCount")), _int(stats.get("videoCount")),
         entity["availability"] if entity else "unknown", max(n_names, 1)))


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# Groups whose change is worth reporting (statistics change on nearly every fetch).
VIDEO_NOTABLE = ("title", "description", "thumbs", "core", "status")
CHANNEL_NOTABLE = ("name", "description", "images", "core")


def _fetched_before(conn, entity_type: str, entity_id: str) -> bool:
    row = conn.execute("SELECT last_fetched FROM entities WHERE entity_type = ? AND entity_id = ?",
                       (entity_type, entity_id)).fetchone()
    return bool(row and row["last_fetched"])


def store_video_items(conn, items: list[dict], requested: list[str], ts: int) -> tuple[list[str], int]:
    """Write fetched video items. Returns the requested IDs the API did not return and how many
    previously fetched videos changed (title, description, thumbnails, core details or status)."""
    returned = set()
    changed = 0
    for item in items:
        vid = item["id"]
        returned.add(vid)
        seen = _fetched_before(conn, "video", vid)
        _ensure_entity(conn, "video", vid, ts)
        new_groups = set()
        for grp, payload in split_video(item).items():
            if grp == "extra" and not payload:
                continue
            if versions.record(conn, "video", vid, grp, payload, ts):
                new_groups.add(grp)
        changed += seen and bool(new_groups.intersection(VIDEO_NOTABLE))
        _set_availability(conn, "video", vid, "available", ts)
        update_video_current(conn, vid, item.get("snippet", {}).get("channelTitle"))
    return [v for v in requested if v not in returned], changed


def store_channel_items(conn, items: list[dict], requested: list[str], ts: int) -> tuple[list[str], int]:
    returned = set()
    changed = 0
    for item in items:
        cid = item["id"]
        returned.add(cid)
        seen = _fetched_before(conn, "channel", cid)
        _ensure_entity(conn, "channel", cid, ts)
        new_groups = set()
        for grp, payload in split_channel(item).items():
            if grp == "extra" and not payload:
                continue
            if versions.record(conn, "channel", cid, grp, payload, ts):
                new_groups.add(grp)
        changed += seen and bool(new_groups.intersection(CHANNEL_NOTABLE))
        _set_availability(conn, "channel", cid, "available", ts)
        update_channel_current(conn, cid)
    missing = [c for c in requested if c not in returned]
    for cid in missing:
        _ensure_entity(conn, "channel", cid, ts)
        _set_availability(conn, "channel", cid, "unavailable", ts)
        update_channel_current(conn, cid)
    return missing, changed


# Selection -----------------------------------------------------------------------------------

def due_ids(library: Library, entity_type: str, older_than_days: float | None,
            only_unavailable: bool = False, ids: list[str] | None = None) -> list[str]:
    """IDs to refresh: never fetched or fetched before the cutoff, oldest first (resumable)."""
    if ids:
        return list(dict.fromkeys(ids))
    conn = library.history.read()
    if entity_type == "video":
        source = "SELECT DISTINCT video_id AS id FROM events WHERE kind = 'watch' AND video_id IS NOT NULL"
    else:
        source = ("SELECT DISTINCT channel_id AS id FROM events WHERE channel_id IS NOT NULL "
                  "UNION SELECT DISTINCT channel_id FROM cat.video_current WHERE channel_id IS NOT NULL")
    cutoff = now() - int((older_than_days or 0) * 86400)
    sql = f"""SELECT s.id, ent.last_fetched FROM ({source}) s
              LEFT JOIN cat.entities ent ON ent.entity_type = ? AND ent.entity_id = s.id
              WHERE (ent.last_fetched IS NULL OR ent.last_fetched <= ?)"""
    params: list = [entity_type, cutoff]
    if only_unavailable:
        sql += " AND ent.availability NOT IN ('available', 'unknown')"
    sql += " ORDER BY ent.last_fetched IS NOT NULL, ent.last_fetched, s.id"
    return [r["id"] for r in conn.execute(sql, params)]


def fetch_state(library: Library, entity_type: str, ids: list[str]) -> dict[str, tuple[int | None, str]]:
    """Last fetch time and availability of each known ID (IDs never seen are absent)."""
    out: dict[str, tuple[int | None, str]] = {}
    conn = library.catalog.read()
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        for r in conn.execute(f"""SELECT entity_id, last_fetched, availability FROM entities
                                  WHERE entity_type = ? AND entity_id IN ({','.join('?' * len(chunk))})""",
                              [entity_type, *chunk]):
            out[r["entity_id"]] = (r["last_fetched"], r["availability"])
    return out


def units_for(videos: int, channels: int) -> int:
    return math.ceil(videos / BATCH) + math.ceil(channels / BATCH)


def quota_used(library: Library) -> int:
    row = library.catalog.read().execute("SELECT units FROM quota WHERE day = ?", (quota_day(),)).fetchone()
    return row["units"] if row else 0


def _spend(library: Library, units: int = 1) -> None:
    limit = library.setting("daily_quota")
    with library.catalog.write() as conn:
        day = quota_day()
        row = conn.execute("SELECT units FROM quota WHERE day = ?", (day,)).fetchone()
        used = row["units"] if row else 0
        if used + units > limit:
            raise QuotaExceeded(f"Daily quota limit of {limit} units reached; run again after midnight Pacific Time")
        conn.execute("INSERT INTO quota(day, units) VALUES(?, ?) ON CONFLICT(day) DO UPDATE SET units = units + ?",
                     (day, units, units))


# Jobs ----------------------------------------------------------------------------------------

PROBE_VIDEO = "jNQXAC9IVRw"     # the first YouTube upload: public and long-lived


def check_key(library: Library, client: YouTubeClient) -> dict:
    """One videos.list call (1 unit) to show whether the key works."""
    try:
        client.charge = lambda: _spend(library)
        items = client.videos([PROBE_VIDEO])
    except ApiError as exc:
        return {"ok": False, "message": str(exc)}
    except httpx.HTTPError as exc:
        return {"ok": False, "message": f"Could not reach YouTube ({exc.__class__.__name__})"}
    if not items:
        return {"ok": False, "message": "The key was accepted but the test video was not returned"}
    return {"ok": True, "message": "The key works (1 quota unit used)"}


def new_result() -> dict:
    return {"videos": 0, "videos_missing": 0, "videos_changed": 0, "channels": 0, "channels_missing": 0,
            "channels_changed": 0, "units": 0, "oembed": {}, "stopped": None}


def _video_batch(library: Library, client: YouTubeClient, batch: list[str], workers: int,
                 cancelled: Cancelled) -> dict:
    """One videos.list call (1 unit) for up to 50 IDs, stored in one short transaction; videos the API
    omits are checked with oEmbed (several at a time) for availability evidence."""
    items = client.videos(batch)
    ts = now()
    with library.catalog.write() as conn:
        missing, changed = store_video_items(conn, items, batch, ts)
    evidence: dict[str, int] = {}
    if missing:
        parallel.run(missing, client.oembed_status, min(workers, len(missing)), cancelled,
                     lambda vid, status: evidence.__setitem__(vid, status))
        with library.catalog.write() as conn:
            for vid, status in evidence.items():
                _ensure_entity(conn, "video", vid, ts)
                _set_availability(conn, "video", vid, classify_oembed(status), ts, {"oembed": status})
                update_video_current(conn, vid)
    return {"items": len(items), "missing": len(missing), "changed": changed, "oembed": evidence,
            "last": items[-1].get("snippet", {}).get("title") if items else None}


def _channel_batch(library: Library, client: YouTubeClient, batch: list[str]) -> dict:
    items = client.channels(batch)
    with library.catalog.write() as conn:
        missing, changed = store_channel_items(conn, items, batch, now())
    return {"items": len(items), "missing": len(missing), "changed": changed, "oembed": {},
            "last": items[-1].get("snippet", {}).get("title") if items else None}


def _fetch(library: Library, client: YouTubeClient, entity: str, ids: list[str], result: dict,
           progress: Progress, cancelled: Cancelled, workers: int) -> bool:
    """Fetch ``ids`` in batches of 50 with up to ``workers`` API calls in flight. Returns False when
    the download stopped (cancelled or the daily quota reached). Network calls never run inside a
    transaction; the quota ledger is charged before every call."""
    client.charge = lambda: _spend(library)
    label = "Video details" if entity == "video" else "Channel details"
    progress.phase(f"{entity}s", label, len(ids))
    batches = [ids[i:i + BATCH] for i in range(0, len(ids), BATCH)]
    calls_before = client.stats["calls"]

    def work(batch: list[str]) -> dict:
        if entity == "video":
            return _video_batch(library, client, batch, workers, cancelled)
        return _channel_batch(library, client, batch)

    def done(batch: list[str], out: dict) -> None:
        result[f"{entity}s"] += out["items"]
        result[f"{entity}s_missing"] += out["missing"]
        result[f"{entity}s_changed"] += out["changed"]
        for status in out["oembed"].values():
            result["oembed"][str(status)] = result["oembed"].get(str(status), 0) + 1
        progress.count(fetched=out["items"], unavailable=out["missing"], changed=out["changed"], units=1)
        progress.advance(len(batch), current=out["last"])

    try:
        stopped = parallel.run(batches, work, workers, cancelled, done, stop_on=(QuotaExceeded,))
    finally:
        result["units"] += client.stats["calls"] - calls_before
        result["api_retried"] = client.stats["retried"]
        result["api_throttled"] = client.stats["throttled"]
    if stopped:
        result["stopped"] = stopped
    return stopped is None


def fetch_videos(library: Library, client: YouTubeClient, ids: list[str], result: dict,
                 progress: Progress, cancelled: Cancelled, workers: int = 1) -> bool:
    return _fetch(library, client, "video", ids, result, progress, cancelled, workers)


def fetch_channels(library: Library, client: YouTubeClient, ids: list[str], result: dict,
                   progress: Progress, cancelled: Cancelled, workers: int = 1) -> bool:
    return _fetch(library, client, "channel", ids, result, progress, cancelled, workers)


def refresh(library: Library, client: YouTubeClient, *, older_than_days: float | None = None,
            video_ids: list[str] | None = None, channel_ids: list[str] | None = None,
            only_unavailable: bool = False, include_channels: bool = True,
            progress: Progress | None = None, cancelled: Cancelled = lambda: False) -> dict:
    """Fetch details for due videos and then due channels (all watched ones, by age)."""
    progress = progress or Progress()
    if older_than_days is None and not video_ids and not channel_ids:
        older_than_days = library.setting("refresh_days")
    vids = [] if (channel_ids and not video_ids) else due_ids(library, "video", older_than_days,
                                                              only_unavailable, video_ids)
    result = new_result()
    try:
        if fetch_videos(library, client, vids, result, progress, cancelled) and include_channels:
            chans = due_ids(library, "channel", older_than_days if not channel_ids else None,
                            only_unavailable, channel_ids)
            fetch_channels(library, client, chans, result, progress, cancelled)
    except QuotaExceeded as exc:
        result["stopped"] = str(exc)
    return result


def video_versions(library: Library, video_id: str) -> dict:
    conn = library.catalog.read()
    entity = conn.execute("SELECT * FROM entities WHERE entity_type = 'video' AND entity_id = ?",
                          (video_id,)).fetchone()
    current = conn.execute("SELECT * FROM video_current WHERE video_id = ?", (video_id,)).fetchone()
    return {"entity": dict(entity) if entity else None, "current": dict(current) if current else None,
            "versions": versions.history(conn, "video", video_id)}


def channel_versions(library: Library, channel_id: str) -> dict:
    conn = library.catalog.read()
    entity = conn.execute("SELECT * FROM entities WHERE entity_type = 'channel' AND entity_id = ?",
                          (channel_id,)).fetchone()
    current = conn.execute("SELECT * FROM channel_current WHERE channel_id = ?", (channel_id,)).fetchone()
    return {"entity": dict(entity) if entity else None, "current": dict(current) if current else None,
            "versions": versions.history(conn, "channel", channel_id)}
