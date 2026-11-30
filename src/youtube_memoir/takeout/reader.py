"""Read a Takeout archive (zip file or extracted folder) into Takeout JSON records."""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from . import lists as takeout_lists
from .html import TakeoutFormatError, convert_html

_HISTORY = re.compile(r"(?:^|/)history/(watch|search)-history\.(html|json)$", re.I)
_CHANNEL = re.compile(r"(?:^|/)channels/channel\.csv$", re.I)
_EXPORT_TIME = re.compile(r"takeout-(\d{8}T\d{6})Z", re.I)
_LABEL = re.compile(r"^(.*?)\s*takeout-\d{8}T\d{6}Z", re.I)


@dataclass
class HistoryFile:
    kind: str          # "watch" or "search"
    fmt: str           # "html" or "json"
    path: str          # path inside the archive
    records: list[dict]


@dataclass
class TakeoutArchive:
    name: str
    suggested_label: str
    export_time: int | None            # epoch seconds from the archive name, when present
    channel_id: str | None
    channel_title: str | None
    files: list[HistoryFile] = field(default_factory=list)
    lists: takeout_lists.TakeoutLists = field(default_factory=takeout_lists.TakeoutLists)

    @property
    def has_history(self) -> bool:
        return any(f.records for f in self.files)

    @property
    def has_lists(self) -> bool:
        """Lists beyond the channel file, which alone does not make an archive worth importing."""
        return any(i.kind != "channel" for i in self.lists.items)


def _wanted(path: str, history: bool) -> bool:
    return bool((history and _HISTORY.search(path)) or _CHANNEL.search(path)
                or takeout_lists.is_list_file(path))


def _members(source: Path, history: bool = True) -> dict[str, bytes]:
    """Return relevant members (history files, channel file, list files) keyed by POSIX path."""
    wanted: dict[str, bytes] = {}
    if source.is_dir():
        for path in source.rglob("*"):
            rel = path.relative_to(source).as_posix()
            if path.is_file() and _wanted(rel, history):
                wanted[rel] = path.read_bytes()
    elif zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as zf:
            for info in zf.infolist():
                name = PurePosixPath(info.filename).as_posix()
                if not info.is_dir() and _wanted(name, history):
                    wanted[name] = zf.read(info)
    else:
        raise TakeoutFormatError(f"{source.name} is neither a zip archive nor a folder")
    return wanted


def _export_time(name: str) -> int | None:
    match = _EXPORT_TIME.search(name)
    if not match:
        return None
    dt = datetime.strptime(match.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
    return int(dt.timestamp())


def suggest_label(name: str) -> str:
    match = _LABEL.match(name)
    label = (match.group(1) if match else Path(name).stem).strip(" -_")
    return label or Path(name).stem


def read_archive(source: Path, extra_offsets: Mapping[str, int] | None = None,
                 display_name: str | None = None) -> TakeoutArchive:
    name = display_name or source.name
    members = _members(source)
    channel_id = channel_title = None
    for path, data in members.items():
        if _CHANNEL.search(path):
            rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
            if rows:
                channel_id = (rows[0].get("Channel ID") or "").strip() or None
                channel_title = (rows[0].get("Channel Title (Original)") or "").strip() or None
    archive = TakeoutArchive(name, suggest_label(name), _export_time(name), channel_id, channel_title)
    archive.lists = takeout_lists.parse(members)
    # One file per kind: JSON is preferred when an archive somehow holds both formats, because it
    # carries millisecond times; reading both would double every event of that import.
    chosen: dict[str, tuple[str, str]] = {}
    for path in sorted(members):
        match = _HISTORY.search(path)
        if not match:
            continue
        kind, fmt = match.group(1).lower(), match.group(2).lower()
        if kind not in chosen or fmt == "json":
            chosen[kind] = (path, fmt)
    for kind, (path, fmt) in sorted(chosen.items()):
        text = members[path].decode("utf-8-sig")
        try:
            if fmt == "html":
                records = convert_html(text, extra_offsets)
            else:
                records = json.loads(text)
                if not isinstance(records, list):
                    raise TakeoutFormatError("JSON history is not a list of records")
        except (TakeoutFormatError, json.JSONDecodeError) as exc:
            raise TakeoutFormatError(f"{path}: {exc}") from exc
        archive.files.append(HistoryFile(kind, fmt, path, records))
    return archive


def read_lists(source: Path) -> takeout_lists.TakeoutLists:
    """Only the list files (for imports stored before lists were read); skips history conversion."""
    return takeout_lists.parse(_members(source, history=False))
