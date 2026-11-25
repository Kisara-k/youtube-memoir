"""Normalize Takeout JSON records into observations with a stable event identity."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import parse_qs, urlparse

WATCH, SEARCH, POST, VISIT, OTHER = "watch", "search", "post", "visit", "other"
KINDS = (WATCH, SEARCH, POST, VISIT, OTHER)

_VIDEO_ID = re.compile(r"^[0-9A-Za-z_-]{11}$")
_CHANNEL_ID = re.compile(r"/channel/(UC[0-9A-Za-z_-]{22})")
_INVISIBLE = re.compile("[​-‏‪-‮⁠-⁩﻿]")
_PREFIXES = {WATCH: "Watched ", SEARCH: "Searched for ", POST: "Viewed ", VISIT: "Visited "}


@dataclass(frozen=True, slots=True)
class Observation:
    kind: str
    item_key: str
    time_s: int                 # UTC epoch seconds, truncated
    time_ms: int | None         # millisecond part when the source had it
    video_id: str | None
    title: str | None           # video title or search query, None when only a URL is known
    url: str | None
    channel_id: str | None
    channel_name: str | None
    platform: str               # "youtube" or "music"
    is_ad: bool


def video_id_from_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    candidate = None
    if host.endswith("youtube.com"):
        if parsed.path == "/watch":
            candidate = parse_qs(parsed.query).get("v", [None])[0]
        elif parsed.path.startswith(("/shorts/", "/live/", "/embed/")):
            candidate = parsed.path.split("/")[2]
    elif host == "youtu.be":
        candidate = parsed.path.lstrip("/").split("/")[0]
    return candidate if candidate and _VIDEO_ID.match(candidate) else None


def parse_time(value: str) -> tuple[int, int | None]:
    """Parse a Takeout ISO time; return (epoch seconds, milliseconds or None)."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    has_fraction = "." in value
    return int(dt.timestamp() // 1), (dt.microsecond // 1000 if has_fraction else None)


def classify(record: dict) -> str:
    title = record.get("title", "")
    url = record.get("titleUrl", "") or ""
    if title.startswith("Searched for "):
        return SEARCH
    if title.startswith("Watched "):
        return WATCH
    if title.startswith("Viewed ") and "/post/" in url:
        return POST
    if title.startswith("Visited "):
        return VISIT
    return OTHER


def normalize(record: dict) -> Observation:
    """Turn one Takeout JSON record into an Observation. Raises ValueError on malformed input."""
    if "time" not in record or "title" not in record:
        raise ValueError("record lacks title or time")
    kind = classify(record)
    url = record.get("titleUrl")
    title = record["title"]
    prefix = _PREFIXES.get(kind)
    text = title[len(prefix):] if prefix and title.startswith(prefix) else title
    time_s, time_ms = parse_time(record["time"])
    video_id = video_id_from_url(url) if kind == WATCH else None
    is_ad = any(d.get("name") == "From Google Ads" for d in record.get("details", []) or [])
    platform = "music" if record.get("header") == "YouTube Music" or (
        url and "music.youtube.com" in url) else "youtube"
    channel_id = channel_name = None
    subtitles = record.get("subtitles") or []
    if subtitles and kind in (WATCH, POST):
        first = subtitles[0]
        channel_name = first.get("name") or None
        match = _CHANNEL_ID.search(first.get("url", "") or "")
        channel_id = match.group(1) if match else None

    if kind == SEARCH:
        query = None
        if url:
            query = parse_qs(urlparse(url).query).get("search_query", [None])[0]
        item_key = (query if query is not None else text).strip()
        display = item_key
    elif kind == WATCH:
        item_key = video_id or (url or text)
        # Titles that are only the URL (removed or private videos), or only invisible formatting
        # marks, carry no title.
        visible = _INVISIBLE.sub("", text or "").strip()
        display = None if (not visible or text == url or text.startswith("http")) else text
    else:
        item_key = url or text
        display = text or None
    return Observation(kind, item_key, time_s, time_ms, video_id, display, url,
                       channel_id, channel_name, platform, is_ad)
