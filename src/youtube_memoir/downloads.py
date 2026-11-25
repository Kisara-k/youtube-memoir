"""Manual downloads: video and channel details (YouTube Data API) and images (YouTube image servers).

Nothing downloads on its own. Each kind has a saved selection the user configures and then starts:

    {"videos": <rule>, "channels": <rule>, "scope": "new" | "stale" | "all" | "unavailable", "days": N}

The rules (``rules.py``) choose which watched videos and channels are considered; the scope picks
which of those are due: never downloaded ("new"), never or more than ``days`` ago ("stale"),
everything selected ("all"), or, for details, only those YouTube no longer shows ("unavailable").
Due items are worked oldest first, so a stopped download continues where it left off.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Any

from . import apikey, net, rules
from .catalog import refresh as catalog
from .catalog.youtube import QuotaExceeded, YouTubeClient
from .library import Library, now
from .media import images
from .progress import Progress

KINDS = ("details", "images")
SCOPES = {"details": ("new", "stale", "all", "unavailable"), "images": ("new", "stale", "all")}

# Planning figures from real downloads (docs/history/records/2026-11-26-m2-live-checks.md):
# 68 videos took 312 image requests, 10.1 MB and 154 s one at a time (2.3 s per video, mostly
# round trips), so images run with a few requests in flight. Channels: an 800x800 profile picture
# (about 84 KB) and, for most, the original banner (2048-2560 px wide, about 900 KB): 26 channels
# took 30 s with four in flight. Details: 99 units in 47 s.
IMAGE_WORKERS = 4
VIDEO_BYTES = 148_000
CHANNEL_BYTES = 950_000
SECONDS_PER_UNIT = 0.5
SECONDS_PER_VIDEO_IMAGES = 2.3 / IMAGE_WORKERS
SECONDS_PER_CHANNEL_IMAGES = 4.6 / IMAGE_WORKERS

Cancelled = Callable[[], bool]


def defaults(library: Library) -> dict[str, dict]:
    days = int(library.setting("refresh_days"))
    return {
        "details": {"videos": {"op": "any", "items": [{"type": "everything"}]},
                    "channels": {"op": "any", "items": [{"type": "has_archived_videos"}]},
                    "scope": "new", "days": days},
        "images": {**rules.DEFAULT_RULES, "scope": "new", "days": days},
    }


def validate(kind: str, selection: Any) -> dict:
    if kind not in KINDS:
        raise rules.RuleError(f"Unknown download '{kind}'")
    if not isinstance(selection, dict):
        raise rules.RuleError("A selection must be an object")
    scope = selection.get("scope", "new")
    if scope not in SCOPES[kind]:
        raise rules.RuleError(f"Scope must be one of {', '.join(SCOPES[kind])}")
    days = selection.get("days", 30)
    if not isinstance(days, int) or isinstance(days, bool) or days < 0:
        raise rules.RuleError("'days' must be a non-negative whole number")
    clean = {"videos": selection.get("videos"), "channels": selection.get("channels"), "scope": scope, "days": days}
    rules.compile_channels(clean["channels"], clean["videos"])        # validates both rules
    return clean


def get_selection(library: Library, kind: str) -> dict:
    rows = {r["target"]: json.loads(r["rule"]) for r in
            library.history.read().execute("SELECT target, rule FROM archive_rules")}
    base = defaults(library)[kind]
    if kind in rows:
        return {**base, **rows[kind]}
    if kind == "images" and ("videos" in rows or "channels" in rows):     # rules saved before downloads
        return {**base, **{k: rows[k] for k in ("videos", "channels") if k in rows}}
    return base


def save_selection(library: Library, kind: str, selection: Any) -> dict:
    clean = validate(kind, selection)
    with library.history.write() as conn:
        conn.execute("INSERT INTO archive_rules(target, rule, updated_at) VALUES(?,?,?) "
                     "ON CONFLICT(target) DO UPDATE SET rule = excluded.rule, updated_at = excluded.updated_at",
                     (kind, json.dumps(clean), now()))
    return clean


# Due items -----------------------------------------------------------------------------------

def _pick(ids: list[str], last: dict[str, int | None], scope: str, days: int,
          unavailable: set[str] | None = None) -> list[str]:
    if scope == "new":
        due = [i for i in ids if last.get(i) is None]
    elif scope == "unavailable":
        due = [i for i in ids if i in (unavailable or set())]
    elif scope == "all":
        due = list(ids)
    else:
        cutoff = now() - days * 86400
        due = [i for i in ids if last.get(i) is None or last[i] <= cutoff]
    return sorted(due, key=lambda i: (last.get(i) is not None, last.get(i) or 0, i))


def _due_details(library: Library, entity_type: str, ids: list[str], sel: dict) -> list[str]:
    state = catalog.fetch_state(library, entity_type, ids)
    last = {k: v[0] for k, v in state.items()}
    gone = {k for k, v in state.items() if v[1] not in ("available", "unknown")}
    return _pick(ids, last, sel["scope"], sel["days"], gone)


def _due_images(library: Library, owner_type: str, ids: list[str], sel: dict) -> list[str]:
    return _pick(ids, images.last_checked(library, owner_type, ids), sel["scope"], sel["days"])


def plan(library: Library, kind: str, selection: Any) -> dict:
    """What a download would do now: selected and due counts, quota or size, a time estimate."""
    sel = validate(kind, selection)
    videos, channels = rules.select(library.history.read(), sel)
    out: dict[str, Any] = {"kind": kind, "selected": {"videos": len(videos), "channels": len(channels)}}
    if kind == "details":
        due_v = _due_details(library, "video", videos, sel)
        due_c = _due_details(library, "channel", channels, sel)
        units = catalog.units_for(len(due_v), len(due_c))
        used, limit = catalog.quota_used(library), library.setting("daily_quota")
        out.update(due={"videos": len(due_v), "channels": len(due_c)}, units=units,
                   quota={"used": used, "limit": limit, "left": max(limit - used, 0)},
                   estimated_seconds=round(units * SECONDS_PER_UNIT), api_key=apikey.key_source())
    else:
        due_v = _due_images(library, "video", videos, sel)
        due_c = _due_images(library, "channel", channels, sel)
        archived_v = images.last_checked(library, "video", due_v)
        archived_c = images.last_checked(library, "channel", due_c)
        new_v, new_c = len(due_v) - len(archived_v), len(due_c) - len(archived_c)
        no_details = _channels_without_pictures(library, due_c)
        out.update(due={"videos": len(due_v), "channels": len(due_c)},
                   new={"videos": new_v, "channels": new_c},
                   channels_without_details=no_details,
                   estimated_bytes=new_v * VIDEO_BYTES + max(new_c - no_details, 0) * CHANNEL_BYTES,
                   estimated_seconds=round(len(due_v) * SECONDS_PER_VIDEO_IMAGES
                                           + len(due_c) * SECONDS_PER_CHANNEL_IMAGES))
    return out


def _channels_without_pictures(library: Library, ids: list[str]) -> int:
    """Channel pictures need fetched details (their URLs come from the API)."""
    have = 0
    conn = library.catalog.read()
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        have += conn.execute(f"""SELECT count(*) FROM channel_current WHERE (avatar_url IS NOT NULL
                                 OR banner_url IS NOT NULL) AND channel_id IN ({','.join('?' * len(chunk))})""",
                             chunk).fetchone()[0]
    return len(ids) - have


# Running -------------------------------------------------------------------------------------

def run_details(library: Library, selection: dict, progress: Progress, cancelled: Cancelled,
                client: YouTubeClient | None = None) -> dict:
    sel = validate("details", selection)
    own_client = client is None
    if client is None:
        key = apikey.get_api_key()
        if not key:
            raise ValueError("Add a YouTube Data API key in Settings to download details")
        client = YouTubeClient(key, net.client())
    result = catalog.new_result()
    try:
        conn = library.history.read()
        videos = _due_details(library, "video", rules.select_videos(conn, sel["videos"]), sel)
        if catalog.fetch_videos(library, client, videos, result, progress, cancelled):
            # Channels are chosen after the videos, so channels learned from them are included.
            channels = rules.select_channels(conn, sel["channels"], sel["videos"])
            catalog.fetch_channels(library, client, _due_details(library, "channel", channels, sel),
                                   result, progress, cancelled)
    except QuotaExceeded as exc:
        result["stopped"] = str(exc)
    finally:
        if own_client:
            client.close()
    return result


def run_images(library: Library, selection: dict, progress: Progress, cancelled: Cancelled,
               fetcher: images.Fetcher | None = None) -> dict:
    sel = validate("images", selection)
    videos, channels = rules.select(library.history.read(), sel)
    due_v = _due_images(library, "video", videos, sel)
    due_c = _due_images(library, "channel", channels, sel)
    own = fetcher is None
    fetcher = fetcher or images.Fetcher(net.client())
    result: dict[str, Any] = {"videos": 0, "channels": 0, "new": 0, "same": 0, "gone": 0, "missing": 0,
                              "stopped": None}
    try:
        for owner_type, due, label in (("video", due_v, "Video thumbnails"),
                                       ("channel", due_c, "Channel pictures and banners")):
            progress.phase(f"{owner_type}_images", label, len(due))
            if not _archive_owners(library, fetcher, owner_type, due, result, progress, cancelled):
                break
    finally:
        result.update(fetcher.stats)
        if own:
            fetcher.client.close()
    return result


def _archive_owners(library: Library, fetcher: images.Fetcher, owner_type: str, due: list[str],
                    result: dict, progress: Progress, cancelled: Cancelled) -> bool:
    """Archive owners with a few requests in flight (each owner's writes are one short transaction).
    Returns False when the download stopped (cancelled or the image server refused)."""
    archive = images.archive_video if owner_type == "video" else images.archive_channel
    names = _names(library, owner_type, due)
    queue = iter(due)
    stop = False
    with ThreadPoolExecutor(IMAGE_WORKERS, thread_name_prefix="memoir-images") as pool:
        pending: dict[Future, str] = {}

        def fill() -> None:
            while not stop and len(pending) < IMAGE_WORKERS:
                owner = next(queue, None)
                if owner is None:
                    return
                if cancelled():
                    result["stopped"] = "cancelled"
                    return
                pending[pool.submit(archive, library, fetcher, owner)] = owner

        fill()
        while pending:
            finished, _ = wait(pending, return_when=FIRST_COMPLETED)
            for fut in finished:
                owner = pending.pop(fut)
                try:
                    outcome = fut.result()
                except images.RetryLater as exc:
                    result["stopped"], stop = str(exc), True
                    continue
                result[f"{owner_type}s"] += 1
                for k, v in outcome.items():
                    result[k] += v
                progress.count(**outcome)
                progress.advance(1, current=names.get(owner) or f"{owner_type.capitalize()} {owner}")
            stop = stop or result["stopped"] == "cancelled"
            fill()
    return not result["stopped"]


def _names(library: Library, owner_type: str, ids: list[str]) -> dict[str, str]:
    """Display names for progress: the current title, else the latest title seen in Takeout."""
    out: dict[str, str] = {}
    conn = library.history.read()
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        marks = ",".join("?" * len(chunk))
        if owner_type == "video":
            sql = (f"SELECT video_id, max(title) FROM events WHERE video_id IN ({marks}) AND title IS NOT NULL "
                   f"GROUP BY video_id UNION ALL SELECT video_id, title FROM cat.video_current "
                   f"WHERE video_id IN ({marks}) AND title IS NOT NULL")
        else:
            sql = (f"SELECT channel_id, max(channel_name) FROM events WHERE channel_id IN ({marks}) "
                   f"AND channel_name IS NOT NULL GROUP BY channel_id UNION ALL SELECT channel_id, title "
                   f"FROM cat.channel_current WHERE channel_id IN ({marks}) AND title IS NOT NULL")
        for key, name in conn.execute(sql, chunk + chunk):
            out[key] = name                     # catalog rows come last and win
    return out
