"""Parse a Takeout archive's other YouTube lists (playlists, subscriptions, comments, ...) into rows.

Pure: no database access. Each CSV family becomes ``ListItem``s of one kind:

    playlist        item_id = playlist ID, title, time_s = created; data: visibility, order, updated
    playlist_video  parent_id = playlist ID, position = row order, video_id, time_s = added
    subscription    item_id = channel_id = channel ID, title = channel name; data: url
    comment         item_id = comment ID, channel_id = author channel, video_id, parent_id = parent
                    comment, time_s, text (plain); data: segments, price, top_level_id
    live_chat       like comment, without parent
    clip            item_id = clip ID, video_id, title, time_s; data: start_s, duration_s
    music           item_id = video_id, title = song; data: album, artists
    channel         item_id = channel_id, title; data: visibility
    upload          item_id = video_id, channel_id, title, text = description, time_s = published;
                    data: duration_s, privacy, state, category, language, created

Takeout names a playlist's video file after the playlist title (``<title>-videos.csv``); titles that
differ only in case get ``(n)`` before the extension. Files are matched to ``playlists.csv`` rows by
exact title first, then case-insensitively in file order.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from datetime import datetime

KINDS = ("playlist", "playlist_video", "subscription", "comment", "live_chat", "clip", "music",
         "channel", "upload")

_FOLDER = r"(?:^|/)"
PATTERNS = {
    "playlists": re.compile(_FOLDER + r"playlists/playlists\.csv$", re.I),
    "playlist_videos": re.compile(_FOLDER + r"playlists/(.+)-videos(?:\((\d+)\))?\.csv$", re.I),
    "subscriptions": re.compile(_FOLDER + r"subscriptions/subscriptions(?:\(\d+\))?\.csv$", re.I),
    "comments": re.compile(_FOLDER + r"comments/comments(?:\(\d+\))?\.csv$", re.I),
    "live_chats": re.compile(_FOLDER + r"live chats/live chats(?:\(\d+\))?\.csv$", re.I),
    "clips": re.compile(_FOLDER + r"clips/clips(?:\(\d+\))?\.csv$", re.I),
    "music": re.compile(_FOLDER + r"music \(library and uploads\)/music library songs(?:\(\d+\))?\.csv$", re.I),
    "channel": re.compile(_FOLDER + r"channels/channel\.csv$", re.I),
    "uploads": re.compile(_FOLDER + r"video metadata/videos(?:\(\d+\))?\.csv$", re.I),
}


def is_list_file(path: str) -> bool:
    return any(p.search(path) for p in PATTERNS.values())


@dataclass
class ListItem:
    kind: str
    item_id: str
    parent_id: str | None = None
    position: int | None = None
    time_s: int | None = None
    video_id: str | None = None
    channel_id: str | None = None
    title: str | None = None
    text: str | None = None
    data: dict = field(default_factory=dict)


@dataclass
class ListFile:
    path: str
    family: str
    rows: int
    sha256: str


@dataclass
class TakeoutLists:
    items: list[ListItem] = field(default_factory=list)
    files: list[ListFile] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for item in self.items:
            out[item.kind] = out.get(item.kind, 0) + 1
        return out

    def families(self) -> str:
        """The list file families present, header-only files included (an emptied list is still a list)."""
        names = {"playlists" if f.family == "playlist_videos" else f.family for f in self.files}
        return "," + ",".join(sorted(names)) + "," if names else ","

    def fingerprint(self) -> str:
        digest = hashlib.sha256()
        for f in sorted(self.files, key=lambda f: (f.family, f.sha256)):
            digest.update(f"{f.family}:{f.sha256};".encode())
        return digest.hexdigest()


def _time(value: str | None) -> int | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _seconds(value: str | None) -> float | None:
    """Clip offsets are written like '23.9 min', '14.2 s' or '1.2 h'."""
    match = re.match(r"^\s*([\d.]+)\s*(ms|s|min|h)?\s*$", value or "")
    if not match:
        return None
    factor = {"ms": 0.001, "s": 1, "min": 60, "h": 3600, None: 1}[match.group(2)]
    return round(float(match.group(1)) * factor, 1)


def segments(value: str | None) -> list[dict]:
    """Takeout writes rich text as comma-joined JSON objects: {"text": ...}, {"text": ..., "mention": ...}."""
    value = (value or "").strip()
    if not value:
        return []
    if value.startswith("{"):
        try:
            parsed = json.loads("[" + value + "]")
            if all(isinstance(s, dict) for s in parsed):
                return parsed
        except json.JSONDecodeError:
            pass
    return [{"text": value}]


def plain(segs: list[dict]) -> str:
    return "".join(str(s.get("text", "")) for s in segs)


def _rows(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def _get(row: dict, *names: str) -> str | None:
    for name in names:
        if name in row:
            return _clean(row[name])
    lowered = {k.lower(): v for k, v in row.items() if k}
    for name in names:
        if name.lower() in lowered:
            return _clean(lowered[name.lower()])
    return None


def parse(members: dict[str, bytes]) -> TakeoutLists:
    """Parse every list file among ``members`` (POSIX path -> bytes)."""
    out = TakeoutLists()
    playlist_files: list[tuple[str, str, int]] = []
    playlists: list[ListItem] = []
    for path in sorted(members):
        family = next((name for name, p in PATTERNS.items() if p.search(path)), None)
        if family is None:
            continue
        data = members[path]
        try:
            rows = _rows(data)
        except (UnicodeDecodeError, csv.Error) as exc:
            out.warnings.append(f"{path}: {exc}")
            continue
        out.files.append(ListFile(path, family, len(rows), hashlib.sha256(data).hexdigest()))
        if family == "playlist_videos":
            match = PATTERNS[family].search(path)
            playlist_files.append((path, match.group(1).split("/")[-1], int(match.group(2) or 0)))
            continue
        parser = _PARSERS[family]
        for number, row in enumerate(rows, 1):
            item = parser(row, number)
            if item is None:
                continue
            if item.kind == "playlist":
                playlists.append(item)
            out.items.append(item)
    extra, videos = _playlist_videos(members, playlists, playlist_files, out.warnings)
    out.items.extend(extra + videos)
    return out


def _loose(title: str | None) -> str:
    """Titles compared without case and without characters a file name may have replaced."""
    return re.sub(r"[\W_]+", "", (title or "").casefold())


def _playlist_videos(members: dict[str, bytes], playlists: list[ListItem], files: list[tuple[str, str, int]],
                     warnings: list[str]) -> tuple[list[ListItem], list[ListItem]]:
    unmatched = list(playlists)
    chosen: dict[str, ListItem] = {}
    ordered = sorted(files, key=lambda f: (f[2], f[0]))
    # Exact titles first, so "One Direction" and "one Direction" each find their own file; then
    # without case; then ignoring characters that file names cannot hold.
    for same in (lambda a, b: a == b, lambda a, b: (a or "").casefold() == b.casefold(),
                 lambda a, b: _loose(a) == _loose(b) and _loose(b) != ""):
        for path, title, _n in ordered:
            if path in chosen:
                continue
            hit = next((p for p in unmatched if same(p.title, title)), None)
            if hit:
                chosen[path] = hit
                unmatched.remove(hit)
    extra: list[ListItem] = []
    for path, title, _n in ordered:
        if path not in chosen:
            # Kept as a playlist known only by its file, so its videos are not lost.
            warnings.append(f"{path}: no playlist titled '{title}' in playlists.csv")
            chosen[path] = ListItem("playlist", f"file:{path.rsplit('/', 1)[-1]}", title=title,
                                    data={"visibility": None, "order": None, "updated_s": None,
                                          "add_to_top": False, "from_file_only": True})
            extra.append(chosen[path])
    items: list[ListItem] = []
    for path, playlist in chosen.items():
        for position, row in enumerate(_rows(members[path]), 1):
            video_id = _get(row, "Video ID", "Video Id")
            if not video_id:
                continue
            items.append(ListItem("playlist_video", video_id, parent_id=playlist.item_id, position=position,
                                  time_s=_time(_get(row, "Playlist Video Creation Timestamp")),
                                  video_id=video_id))
        playlist.data["videos_file"] = path
    return extra, items


def _playlist(row: dict, _n: int) -> ListItem | None:
    pid = _get(row, "Playlist ID", "Playlist Id")
    if not pid:
        return None
    return ListItem("playlist", pid, title=_get(row, "Playlist Title (Original)", "Playlist Title"),
                    time_s=_time(_get(row, "Playlist Create Timestamp")),
                    data={"visibility": _get(row, "Playlist Visibility"),
                          "order": _get(row, "Playlist Video Order"),
                          "updated_s": _time(_get(row, "Playlist Update Timestamp")),
                          "add_to_top": (_get(row, "Add new videos to top") or "").lower() == "true"})


def _subscription(row: dict, _n: int) -> ListItem | None:
    cid = _get(row, "Channel Id", "Channel ID")
    if not cid:
        return None
    return ListItem("subscription", cid, channel_id=cid, title=_get(row, "Channel Title"),
                    data={"url": _get(row, "Channel Url", "Channel URL")})


def _message(kind: str, id_col: str, time_col: str, text_col: str):
    def parse_row(row: dict, _n: int) -> ListItem | None:
        mid = _get(row, id_col)
        if not mid:
            return None
        segs = segments(row.get(text_col))
        data = {"segments": segs, "price": _get(row, "Price")}
        top = _get(row, "Top-Level Comment ID")
        if top:
            data["top_level_id"] = top
        return ListItem(kind, mid, parent_id=_get(row, "Parent Comment ID"), time_s=_time(_get(row, time_col)),
                        video_id=_get(row, "Video ID"), channel_id=_get(row, "Channel ID"),
                        text=plain(segs), data=data)
    return parse_row


def _clip(row: dict, _n: int) -> ListItem | None:
    cid = _get(row, "Clip ID")
    if not cid:
        return None
    return ListItem("clip", cid, time_s=_time(_get(row, "Time Created")), video_id=_get(row, "Video ID 1", "Video ID"),
                    title=plain(segments(row.get("Title"))) or None,
                    data={"start_s": _seconds(_get(row, "Start Time 1", "Start Time")),
                          "duration_s": _seconds(_get(row, "Duration 1", "Duration"))})


def _music(row: dict, _n: int) -> ListItem | None:
    vid = _get(row, "Video ID")
    if not vid:
        return None
    artists = [v.strip() for k, v in sorted(row.items()) if k and k.startswith("Artist Name") and v and v.strip()]
    return ListItem("music", vid, video_id=vid, title=_get(row, "Song Title"),
                    data={"album": _get(row, "Album Title"), "artists": artists})


def _channel(row: dict, _n: int) -> ListItem | None:
    cid = _get(row, "Channel ID")
    if not cid:
        return None
    return ListItem("channel", cid, channel_id=cid, title=_get(row, "Channel Title (Original)", "Channel Title"),
                    data={"visibility": _get(row, "Channel Visibility")})


def _upload(row: dict, _n: int) -> ListItem | None:
    vid = _get(row, "Video ID")
    if not vid:
        return None
    duration = _get(row, "Approx Duration (ms)")
    return ListItem("upload", vid, video_id=vid, channel_id=_get(row, "Channel ID"),
                    title=_get(row, "Video Title (Original)", "Video Title"),
                    text=_get(row, "Video Description (Original)"),
                    time_s=_time(_get(row, "Video Publish Timestamp")) or _time(_get(row, "Video Create Timestamp")),
                    data={"duration_s": round(int(duration) / 1000) if duration and duration.isdigit() else None,
                          "privacy": _get(row, "Privacy"), "state": _get(row, "Video State"),
                          "category": _get(row, "Video Category"), "language": _get(row, "Video Audio Language"),
                          "created_s": _time(_get(row, "Video Create Timestamp"))})


_PARSERS = {
    "playlists": _playlist,
    "subscriptions": _subscription,
    "comments": _message("comment", "Comment ID", "Comment Create Timestamp", "Comment Text"),
    "live_chats": _message("live_chat", "Live Chat ID", "Live Chat Create Timestamp", "Live Chat Text"),
    "clips": _clip,
    "music": _music,
    "channel": _channel,
    "uploads": _upload,
}
