"""Image archive: fetch, revalidate and store thumbnail and channel image versions."""

from __future__ import annotations

import hashlib
import struct
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from ..library import Library, now

MAIN = ("maxresdefault", "sddefault", "hqdefault", "mqdefault", "default")
FRAME1 = ("maxres1", "sd1", "hq1", "mq1", "1")
FRAME2 = ("mq2", "2")
FRAME3 = ("mq3", "3")
VIDEO_SLOTS = {"main": MAIN, "frame1": FRAME1, "frame2": FRAME2, "frame3": FRAME3}
FORMATS = (("webp", "https://i.ytimg.com/vi_webp/{id}/{v}.webp"),
           ("jpg", "https://i.ytimg.com/vi/{id}/{v}.jpg"))
MIME = {"webp": "image/webp", "jpg": "image/jpeg", "png": "image/png"}


class RetryLater(RuntimeError):
    """The image server is throttling or failing; stop and resume later."""


@dataclass
class Fetched:
    status: int
    data: bytes = b""
    etag: str | None = None
    content_type: str | None = None


def hotlink(video_id: str, size: str = "mqdefault") -> str:
    return f"https://i.ytimg.com/vi/{video_id}/{size}.jpg"


def dimensions(data: bytes) -> tuple[int | None, int | None]:
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8 ":
            w, h = struct.unpack("<HH", data[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if chunk == b"VP8L":
            v = int.from_bytes(data[21:25], "little")
            return (v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1
        if chunk == b"VP8X":
            return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", data[16:24])
        return w, h
    return None, None


def _format_of(data: bytes, fallback: str) -> str:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:2] == b"\xff\xd8":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    return fallback


class Fetcher:
    """HTTP access with throttling and backoff; a 404 is a normal answer, 429/5xx are retried."""

    def __init__(self, client: httpx.Client, delay: float = 0.1, retries: int = 4,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.client, self.delay, self.retries, self.sleep = client, delay, retries, sleep
        self.stats = {"requests": 0, "retried": 0, "throttled": 0, "bytes": 0}
        self._stats_lock = threading.Lock()         # several download threads share one fetcher

    def _note(self, **deltas: int) -> None:
        with self._stats_lock:
            for k, v in deltas.items():
                self.stats[k] += v

    def get(self, url: str, etag: str | None = None) -> Fetched:
        headers = {"If-None-Match": etag} if etag else {}
        wait = 1.0
        for attempt in range(self.retries + 1):
            if self.delay:
                self.sleep(self.delay)
            self._note(requests=1, retried=int(attempt > 0))
            try:
                r = self.client.get(url, headers=headers)
            except httpx.HTTPError as exc:
                if attempt == self.retries:
                    raise RetryLater(f"Network error fetching images: {exc.__class__.__name__}") from exc
            else:
                if r.status_code in (200, 304, 404, 410, 400, 403):
                    self._note(bytes=len(r.content) if r.status_code == 200 else 0)
                    return Fetched(r.status_code, r.content if r.status_code == 200 else b"",
                                   r.headers.get("ETag"), r.headers.get("Content-Type"))
                self._note(throttled=int(r.status_code == 429))
                if attempt == self.retries:
                    raise RetryLater(f"Image server answered {r.status_code}; try again later")
            self.sleep(wait)
            wait = min(wait * 2, 60)
        raise RetryLater("Image server unavailable")


# Storage -------------------------------------------------------------------------------------

def _store(conn, owner_type: str, owner_id: str, slot: str, variant: str, fmt: str, url: str,
           fetched: Fetched, ts: int) -> str:
    """Store an image for a slot. Returns 'new' (new version), 'same' (confirmed) ."""
    sha = hashlib.sha256(fetched.data).hexdigest()
    fmt = _format_of(fetched.data, fmt)
    w, h = dimensions(fetched.data)
    conn.execute("INSERT OR IGNORE INTO blobs(sha256, mime, width, height, size, data) VALUES(?,?,?,?,?,?)",
                 (sha, MIME.get(fmt, "application/octet-stream"), w, h, len(fetched.data), fetched.data))
    last = conn.execute("""SELECT id, sha256 FROM image_versions WHERE owner_type = ? AND owner_id = ?
                           AND slot = ? ORDER BY first_seen DESC, id DESC LIMIT 1""",
                        (owner_type, owner_id, slot)).fetchone()
    if last and last["sha256"] == sha:
        conn.execute("UPDATE image_versions SET last_confirmed = ?, etag = coalesce(?, etag) WHERE id = ?",
                     (ts, fetched.etag, last["id"]))
        version_id, outcome = last["id"], "same"
    else:
        cur = conn.execute(
            """INSERT INTO image_versions(owner_type, owner_id, slot, variant, format, url, etag, sha256,
                   width, height, first_seen, last_confirmed) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (owner_type, owner_id, slot, variant, fmt, url, fetched.etag, sha, w, h, ts, ts))
        version_id, outcome = cur.lastrowid, "new"
    _slot(conn, owner_type, owner_id, slot, url, fetched.etag, "ok", version_id, ts)
    return outcome


def _slot(conn, owner_type, owner_id, slot, url, etag, state, version_id, ts) -> None:
    conn.execute(
        """INSERT INTO image_slots(owner_type, owner_id, slot, url, etag, state, current_version, last_checked)
           VALUES(?,?,?,?,?,?,?,?)
           ON CONFLICT(owner_type, owner_id, slot) DO UPDATE SET url = coalesce(excluded.url, url),
               etag = coalesce(excluded.etag, etag), state = excluded.state,
               current_version = coalesce(excluded.current_version, current_version),
               last_checked = excluded.last_checked""",
        (owner_type, owner_id, slot, url, etag, state, version_id, ts))


def _confirm(conn, owner_type, owner_id, slot, ts) -> None:
    conn.execute("""UPDATE image_versions SET last_confirmed = ? WHERE id =
                    (SELECT current_version FROM image_slots WHERE owner_type = ? AND owner_id = ? AND slot = ?)""",
                 (ts, owner_type, owner_id, slot))
    conn.execute("UPDATE image_slots SET last_checked = ?, state = 'ok' WHERE owner_type = ? AND owner_id = ? "
                 "AND slot = ?", (ts, owner_type, owner_id, slot))


# Video thumbnails ----------------------------------------------------------------------------

def _fetch_chain(fetcher: Fetcher, video_id: str, chain: tuple[str, ...]):
    for variant in chain:
        for fmt, pattern in FORMATS:
            url = pattern.format(id=video_id, v=variant)
            got = fetcher.get(url)
            if got.status == 200 and got.data:
                return variant, fmt, url, got
    return None


def archive_video(library: Library, fetcher: Fetcher, video_id: str) -> dict:
    """Fetch or revalidate all four slots of a video. Network first, then one short transaction."""
    db = library.thumbnails
    slots = {r["slot"]: dict(r) for r in db.read().execute(
        "SELECT * FROM image_slots WHERE owner_type = 'video' AND owner_id = ?", (video_id,))}
    planned: list[tuple] = []                  # (slot, action, payload)
    frames_unchanged = False
    for slot, chain in VIDEO_SLOTS.items():
        known = slots.get(slot)
        if slot in ("frame2", "frame3") and frames_unchanged and known and known["state"] == "ok":
            planned.append((slot, "confirm", None))
            continue
        if known and known["url"] and known["state"] == "ok":
            got = fetcher.get(known["url"], known["etag"])
            if got.status == 304:
                planned.append((slot, "confirm", None))
                if slot == "frame1":
                    frames_unchanged = True     # frames share one ETag group
                continue
            if got.status == 200 and got.data:
                planned.append((slot, "store", (known_variant(known["url"]), known["url"].rsplit(".", 1)[-1],
                                                known["url"], got)))
                continue
        found = _fetch_chain(fetcher, video_id, chain)
        if found:
            planned.append((slot, "store", found))
        else:
            planned.append((slot, "gone" if known and known.get("current_version") else "missing", None))
    ts = now()
    outcome = {"new": 0, "same": 0, "gone": 0, "missing": 0}
    with db.write() as conn:
        for slot, action, payload in planned:
            if action == "confirm":
                _confirm(conn, "video", video_id, slot, ts)
                outcome["same"] += 1
            elif action == "store":
                variant, fmt, url, got = payload
                outcome[_store(conn, "video", video_id, slot, variant, fmt, url, got, ts)] += 1
            else:
                _slot(conn, "video", video_id, slot, None, None, action, None, ts)
                outcome[action] += 1
    return outcome


def known_variant(url: str) -> str:
    return url.rsplit("/", 1)[-1].rsplit(".", 1)[0]


# Channel images ------------------------------------------------------------------------------

def full_size(url: str) -> str:
    """Channel banner addresses from the API carry no size and serve a 512x288 preview; ``=s0`` asks
    for the original upload (2560x1440 in a live check). Addresses that already set a size are kept."""
    tail = url.rsplit("/", 1)[-1]
    return url if "=" in tail else url + "=s0"


def archive_channel(library: Library, fetcher: Fetcher, channel_id: str) -> dict:
    cur = library.catalog.read().execute(
        "SELECT avatar_url, banner_url FROM channel_current WHERE channel_id = ?", (channel_id,)).fetchone()
    outcome = {"new": 0, "same": 0, "gone": 0, "missing": 0}
    if cur is None:
        return outcome
    db = library.thumbnails
    planned = []
    for slot, url in (("avatar", cur["avatar_url"]), ("banner", cur["banner_url"] and full_size(cur["banner_url"]))):
        if not url:
            continue
        known = db.read().execute("SELECT * FROM image_slots WHERE owner_type = 'channel' AND owner_id = ? "
                                  "AND slot = ?", (channel_id, slot)).fetchone()
        same_url = known is not None and known["url"] == url and known["state"] == "ok"
        got = fetcher.get(url, known["etag"] if same_url else None)
        if got.status == 304 and same_url:
            planned.append((slot, "confirm", None))
        elif got.status == 200 and got.data:
            planned.append((slot, "store", (slot, url.rsplit(".", 1)[-1] if "." in url[-5:] else "jpg", url, got)))
        else:
            planned.append((slot, "gone" if known and known["current_version"] else "missing", None))
    ts = now()
    with db.write() as conn:
        for slot, action, payload in planned:
            if action == "confirm":
                _confirm(conn, "channel", channel_id, slot, ts)
                outcome["same"] += 1
            elif action == "store":
                variant, fmt, url, got = payload
                outcome[_store(conn, "channel", channel_id, slot, variant, fmt, url, got, ts)] += 1
            else:
                _slot(conn, "channel", channel_id, slot, None, None, action, None, ts)
                outcome[action] += 1
    return outcome


# Queries -------------------------------------------------------------------------------------

def current_images(library: Library, owner_type: str, owner_ids: list[str]) -> dict[str, dict[str, str]]:
    """Current blob hash per slot for each owner: {owner_id: {slot: sha256}}."""
    if not owner_ids:
        return {}
    out: dict[str, dict[str, str]] = {}
    conn = library.thumbnails.read()
    for start in range(0, len(owner_ids), 500):
        chunk = owner_ids[start:start + 500]
        for r in conn.execute(
                f"""SELECT s.owner_id, s.slot, v.sha256, s.state FROM image_slots s
                    JOIN image_versions v ON v.id = s.current_version
                    WHERE s.owner_type = ? AND s.owner_id IN ({','.join('?' * len(chunk))})""",
                [owner_type, *chunk]):
            out.setdefault(r["owner_id"], {})[r["slot"]] = r["sha256"]
    return out


def image_history(library: Library, owner_type: str, owner_id: str) -> list[dict]:
    rows = library.thumbnails.read().execute(
        """SELECT v.slot, v.variant, v.format, v.width, v.height, v.sha256, v.first_seen, v.last_confirmed,
                  b.size, s.state
           FROM image_versions v JOIN blobs b ON b.sha256 = v.sha256
           LEFT JOIN image_slots s ON s.owner_type = v.owner_type AND s.owner_id = v.owner_id AND s.slot = v.slot
           WHERE v.owner_type = ? AND v.owner_id = ? ORDER BY v.slot, v.first_seen""",
        (owner_type, owner_id)).fetchall()
    return [dict(r) for r in rows]


def blob(library: Library, sha256: str) -> tuple[bytes, str] | None:
    row = library.thumbnails.read().execute("SELECT data, mime FROM blobs WHERE sha256 = ?", (sha256,)).fetchone()
    return (bytes(row["data"]), row["mime"]) if row else None


def stats(library: Library) -> dict:
    conn = library.thumbnails.read()
    row = conn.execute("SELECT count(*) AS blobs, coalesce(sum(size), 0) AS bytes FROM blobs").fetchone()
    owners = conn.execute("""SELECT owner_type, count(DISTINCT owner_id) AS n FROM image_slots
                             WHERE state = 'ok' GROUP BY owner_type""").fetchall()
    return {"blobs": row["blobs"], "bytes": row["bytes"], **{f"{r['owner_type']}s": r["n"] for r in owners}}


def last_checked(library: Library, owner_type: str, selected: list[str]) -> dict[str, int]:
    """When each owner's images were last checked (the oldest of its slots); unarchived are absent."""
    conn = library.thumbnails.read()
    checked: dict[str, int] = {}
    for start in range(0, len(selected), 500):
        chunk = selected[start:start + 500]
        for r in conn.execute(f"""SELECT owner_id, min(last_checked) AS t FROM image_slots WHERE owner_type = ?
                                  AND owner_id IN ({','.join('?' * len(chunk))}) GROUP BY owner_id""",
                              [owner_type, *chunk]):
            checked[r["owner_id"]] = r["t"]
    return checked


def due_owners(library: Library, owner_type: str, selected: list[str], refresh_days: float) -> list[str]:
    """Selected owners never archived, or last checked before the refresh cutoff (oldest first)."""
    checked = last_checked(library, owner_type, selected)
    cutoff = now() - int(refresh_days * 86400)
    due = [o for o in selected if checked.get(o) is None or checked[o] <= cutoff]
    return sorted(due, key=lambda o: (o in checked, checked.get(o, 0), o))
