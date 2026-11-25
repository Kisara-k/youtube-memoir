"""YouTube Data API v3 and oEmbed client. The key travels in a header, never in a URL."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from .. import net

API = "https://www.googleapis.com/youtube/v3"
OEMBED = "https://www.youtube.com/oembed"
BATCH = 50
VIDEO_PARTS = "snippet,contentDetails,status,statistics,topicDetails,liveStreamingDetails"
CHANNEL_PARTS = "snippet,statistics,brandingSettings,status,topicDetails"
PACIFIC = ZoneInfo("America/Los_Angeles")


class ApiError(RuntimeError):
    pass


class QuotaExceeded(ApiError):
    pass


class KeyRejected(ApiError):
    pass


class RateLimited(ApiError):
    """A short-term limit or server error: worth retrying after a pause."""


def quota_day() -> str:
    """Quota resets at midnight Pacific Time."""
    return datetime.now(PACIFIC).strftime("%Y-%m-%d")


def _raise_for(response: httpx.Response) -> None:
    if response.status_code < 400:
        return
    reason, message = "", ""
    try:
        err = response.json().get("error", {})
        message = err.get("message", "")
        reason = (err.get("errors") or [{}])[0].get("reason", "")
    except ValueError:
        pass
    if reason in ("quotaExceeded", "dailyLimitExceeded"):
        raise QuotaExceeded(f"YouTube API quota exhausted ({reason})")
    if reason in ("rateLimitExceeded", "userRateLimitExceeded") or response.status_code == 429 \
            or response.status_code >= 500:
        raise RateLimited(f"YouTube API is limiting requests ({reason or response.status_code})")
    if reason in ("keyInvalid", "keyExpired", "accessNotConfigured", "forbidden") or (
            response.status_code in (400, 403) and "API key" in message):
        raise KeyRejected(f"The YouTube API rejected the key ({reason or response.status_code})")
    raise ApiError(f"YouTube API error {response.status_code} ({reason or 'unknown'})")


class YouTubeClient:
    """Thread-safe: several download threads may share one client.

    ``charge`` is called before every API request (retries included, as Google counts them), so the
    caller can record quota and refuse at its daily limit by raising ``QuotaExceeded``."""

    def __init__(self, api_key: str, client: httpx.Client | None = None, *, retries: int = 4,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self._key = api_key
        self._http = client or net.client()
        self.retries, self.sleep = retries, sleep
        self.charge: Callable[[], None] = lambda: None
        self.stats = {"calls": 0, "retried": 0, "throttled": 0}
        self._lock = threading.Lock()

    def _note(self, **deltas: int) -> None:
        with self._lock:
            for k, v in deltas.items():
                self.stats[k] += v

    def close(self) -> None:
        self._http.close()

    def _list(self, resource: str, parts: str, ids: list[str]) -> list[dict]:
        if not ids:
            return []
        if len(ids) > BATCH:
            raise ValueError(f"at most {BATCH} ids per call")
        wait = 1.0
        for attempt in range(self.retries + 1):
            self.charge()
            self._note(calls=1, retried=int(attempt > 0))
            try:
                response = self._http.get(f"{API}/{resource}", params={"part": parts, "id": ",".join(ids)},
                                          headers={"X-goog-api-key": self._key})
                _raise_for(response)
                return response.json().get("items", [])
            except RateLimited:
                self._note(throttled=1)
                if attempt == self.retries:
                    raise
            except httpx.HTTPError as exc:
                if attempt == self.retries:
                    raise ApiError(f"Could not reach the YouTube API ({exc.__class__.__name__})") from exc
            self.sleep(wait)
            wait = min(wait * 2, 30)
        raise ApiError("unreachable")

    def videos(self, ids: list[str]) -> list[dict]:
        return self._list("videos", VIDEO_PARTS, ids)

    def channels(self, ids: list[str]) -> list[dict]:
        return self._list("channels", CHANNEL_PARTS, ids)

    def oembed_status(self, video_id: str) -> int:
        """HTTP status of the oEmbed lookup: evidence for availability (no key, no quota)."""
        url = f"https://www.youtube.com/watch?v={video_id}"
        try:
            return self._http.get(OEMBED, params={"url": url, "format": "json"}).status_code
        except httpx.HTTPError:
            return 0


def classify_oembed(status: int) -> str:
    """Map an oEmbed status to availability. Live check (2026-11-26): YouTube answers 403 for private
    videos (the watch page says "Private video") and 404 for every other unavailable video (deleted,
    terminated: "Video unavailable"), so those cannot be told apart. 401 is kept from the oEmbed spec."""
    if status == 200:
        return "restricted"        # oEmbed works but the API omitted it (region or other limits)
    if status in (401, 403):
        return "private"
    if status in (400, 404):
        return "unavailable"
    return "unknown"
