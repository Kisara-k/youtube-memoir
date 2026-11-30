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
from typing import Any

from . import apikey, net, parallel, rules
from .catalog import refresh as catalog
from .catalog.youtube import QuotaExceeded, YouTubeClient
from .library import Library, now
from .media import images
from .progress import Progress

KINDS = ("details", "images")
SCOPES = {"details": ("new", "stale", "all", "unavailable"), "images": ("new", "stale", "all")}

# Parallel requests per download ("workers" in the selection). Defaults and planning figures come
# from real downloads (docs/history/records/2026-11-26-download-concurrency.md).
# Image downloads gained up to about 12-16 workers and then hit the connection's bandwidth (about
# 0.5 MB/s in the check); API calls showed no throttling at 8. The figures are a rule of thumb: they
# depend on the network, so the user can change them per download.
MAX_WORKERS = 32
DEFAULT_WORKERS = {"details": 8, "images": 12}
VIDEO_BYTES = 148_000                  # four video images, measured average
CHANNEL_BYTES = 950_000                # profile picture and original banner, measured average
# Seconds per item one at a time, and observed speed-up by workers (interpolated between points;
# no further gain assumed beyond the last point).
SECONDS_ONE_AT_A_TIME = {"unit": 0.45, "video_images": 2.5, "channel_images": 4.6}
SPEEDUP = {"details": {1: 1.0, 8: 6.0}, "images": {1: 1.0, 4: 3.4, 12: 7.0}}


def speedup(kind: str, workers: int) -> float:
    points = sorted(SPEEDUP[kind].items())
    if workers <= points[0][0]:
        return points[0][1]
    for (w0, s0), (w1, s1) in zip(points, points[1:], strict=False):
        if workers <= w1:
            return s0 + (s1 - s0) * (workers - w0) / (w1 - w0)
    return points[-1][1]                # beyond the last measurement, assume no further gain

Cancelled = Callable[[], bool]


def defaults(library: Library) -> dict[str, dict]:
    days = int(library.setting("refresh_days"))
    return {
        "details": {"videos": {"op": "any", "items": [{"type": "everything"}]},
                    "channels": {"op": "any", "items": [{"type": "has_archived_videos"}, {"type": "subscribed"}]},
                    "scope": "new", "days": days, "workers": DEFAULT_WORKERS["details"]},
        "images": {**rules.DEFAULT_RULES, "scope": "new", "days": days, "workers": DEFAULT_WORKERS["images"]},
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
    workers = selection.get("workers", DEFAULT_WORKERS[kind])
    if not isinstance(workers, int) or isinstance(workers, bool) or not 1 <= workers <= MAX_WORKERS:
        raise rules.RuleError(f"'workers' must be a whole number from 1 to {MAX_WORKERS}")
    clean = {"videos": selection.get("videos"), "channels": selection.get("channels"), "scope": scope,
             "days": days, "workers": workers}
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
                   estimated_seconds=round(units * SECONDS_ONE_AT_A_TIME["unit"] / speedup(kind, sel["workers"])),
                   api_key=apikey.key_source())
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
                   estimated_seconds=round((len(due_v) * SECONDS_ONE_AT_A_TIME["video_images"]
                                            + len(due_c) * SECONDS_ONE_AT_A_TIME["channel_images"])
                                           / speedup(kind, sel["workers"])))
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
        client = YouTubeClient(key, net.client(net.DOWNLOAD_TIMEOUT))
    result = catalog.new_result()
    try:
        conn = library.history.read()
        videos = _due_details(library, "video", rules.select_videos(conn, sel["videos"]), sel)
        if catalog.fetch_videos(library, client, videos, result, progress, cancelled, sel["workers"]):
            # Channels are chosen after the videos, so channels learned from them are included.
            channels = rules.select_channels(conn, sel["channels"], sel["videos"])
            catalog.fetch_channels(library, client, _due_details(library, "channel", channels, sel),
                                   result, progress, cancelled, sel["workers"])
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
    fetcher = fetcher or images.Fetcher(net.client(net.DOWNLOAD_TIMEOUT))
    result: dict[str, Any] = {"videos": 0, "channels": 0, "new": 0, "same": 0, "gone": 0, "missing": 0,
                              "stopped": None}
    try:
        for owner_type, due, label in (("video", due_v, "Video thumbnails"),
                                       ("channel", due_c, "Channel pictures and banners")):
            progress.phase(f"{owner_type}_images", label, len(due))
            archive = images.archive_video if owner_type == "video" else images.archive_channel
            names = _names(library, owner_type, due)

            def done(owner: str, outcome: dict, _type=owner_type, _names=names) -> None:
                result[f"{_type}s"] += 1
                for k, v in outcome.items():
                    result[k] += v
                progress.count(**outcome)
                progress.advance(1, current=_names.get(owner) or f"{_type.capitalize()} {owner}")

            # Each owner's requests run on one worker; its writes are one short transaction.
            stopped = parallel.run(due, lambda owner, _a=archive: _a(library, fetcher, owner), sel["workers"],
                                   cancelled, done, stop_on=(images.RetryLater,))
            if stopped:
                result["stopped"] = stopped
                break
    finally:
        result.update(fetcher.stats)
        if own:
            fetcher.client.close()
    return result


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
