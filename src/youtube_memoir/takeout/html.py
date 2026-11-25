"""Convert Google Takeout YouTube history HTML into Takeout JSON records.

Every record keeps the field names and value forms of Takeout's own JSON export (header, title,
titleUrl, subtitles, description, time, products, details, activityControls), so the rest of the
application handles a single record format. Timestamps are converted to UTC with second precision,
which is the precision the HTML export carries.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, timezone
from html.parser import HTMLParser

# Abbreviations seen in Takeout exports. IST in these exports is India Standard Time (UTC+05:30).
# Ambiguous abbreviations are never guessed: an unknown one stops the import with a clear message,
# and the user can supply its offset in settings (``extra_offsets``).
DEFAULT_OFFSETS: dict[str, int] = {
    "IST": 330, "UTC": 0, "GMT": 0, "PST": -480, "PDT": -420, "EST": -300, "EDT": -240,
}

_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_TIME_RE = re.compile(r"(\w{3})\s+(\d+),\s+(\d{4}),\s+(\d+):(\d+):(\d+)\s+(AM|PM)")
_CELL_SPLIT = re.compile(r'<div\s+class="outer-cell\b[^"]*"[^>]*>')
_HEADER_RE = re.compile(r'<p class="mdl-typography--title">(.*?)</p>', re.S)
_BODY_RE = re.compile(
    r'<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1">(.*?)</div>', re.S)
_CAPTION_RE = re.compile(r'<div class="[^"]*mdl-typography--caption">(.*?)</div>', re.S)
_CONTROLS_RE = re.compile(r"following settings were on:\s*(.*?)\.\s*You can control")
_AD_TIME_RE = re.compile(r"^Watched at \d")


class TakeoutFormatError(ValueError):
    """The input does not have the structure of a Takeout history file."""


class _CellParser(HTMLParser):
    """Split a cell into lines at <br>, keeping the links found on each line."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = [""]
        self.links: list[list[str]] = [[]]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br":
            self.lines.append("")
            self.links.append([])
        elif tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links[-1].append(href)

    def handle_data(self, data: str) -> None:
        self.lines[-1] += data


def _parse_cell(markup: str) -> list[tuple[str, list[str]]]:
    parser = _CellParser()
    parser.feed(markup)
    parser.close()
    return [(line, links) for line, links in zip(parser.lines, parser.links, strict=True)
            if line.strip() or links]


def parse_timestamp(raw: str, extra_offsets: Mapping[str, int] | None = None) -> str:
    """Return an ISO 8601 UTC timestamp (``...Z``) for a Takeout HTML date line."""
    try:
        date, zone = raw.strip().rsplit(None, 1)
    except ValueError as exc:
        raise TakeoutFormatError(f"Unsupported timestamp: {raw!r}") from exc
    offsets = {**DEFAULT_OFFSETS, **(extra_offsets or {})}
    if zone in offsets:
        offset = timedelta(minutes=offsets[zone])
    elif re.fullmatch(r"[+-]\d{2}:?\d{2}", zone):
        digits = zone[1:].replace(":", "")
        offset = timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))
        if zone.startswith("-"):
            offset = -offset
    else:
        raise TakeoutFormatError(
            f"Unknown time zone abbreviation {zone!r}; add its UTC offset in Settings")
    match = _TIME_RE.fullmatch(date)
    if not match:
        raise TakeoutFormatError(f"Unsupported timestamp: {raw!r}")
    month, day, year, hour, minute, second, ampm = match.groups()
    if month not in _MONTHS:
        raise TakeoutFormatError(f"Unsupported month in timestamp: {raw!r}")
    dt = datetime(int(year), _MONTHS.index(month) + 1, int(day),
                  int(hour) % 12 + (12 if ampm == "PM" else 0), int(minute), int(second),
                  tzinfo=timezone(offset))
    return dt.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _section(meta: list[str], name: str, headings: tuple[str, ...]) -> list[str] | None:
    """Return the lines after heading ``name`` up to the next heading, or None if absent."""
    if name not in meta:
        return None
    start = meta.index(name) + 1
    end = next((i for i in range(start, len(meta)) if meta[i] in headings), len(meta))
    return [line for line in meta[start:end] if line]


def convert_html(source: str, extra_offsets: Mapping[str, int] | None = None) -> list[dict]:
    """Convert the text of a Takeout ``watch-history.html`` or ``search-history.html``."""
    blocks = _CELL_SPLIT.split(source)[1:]
    if not blocks:
        raise TakeoutFormatError("No Google Takeout history records found")
    headings = ("Products:", "Details:", "Why is this here?")
    records: list[dict] = []
    for number, block in enumerate(blocks, 1):
        try:
            header = _HEADER_RE.search(block)
            body = _BODY_RE.search(block)
            caption = _CAPTION_RE.search(block)
            if not (header and body and caption):
                raise TakeoutFormatError("Missing expected record fields")
            lines = _parse_cell(body.group(1))
            if len(lines) < 2:
                raise TakeoutFormatError("Record has no timestamp")
            title, urls = lines[0]
            # "Watched\xa0<title>" -> "Watched <title>", as in Takeout JSON.
            title = re.sub(r"^(\S+(?: for)?)\s", r"\1 ", title, count=1)
            record: dict = {"header": _parse_cell(header.group(1))[0][0].strip(), "title": title}
            if urls:
                record["titleUrl"] = urls[0]
            subtitles = []
            for name, links in lines[1:-1]:
                if not links and _AD_TIME_RE.match(name.strip()):
                    record["description"] = name.strip()
                    continue
                subtitles.append({"name": name, **({"url": links[0]} if links else {})})
            if subtitles:
                record["subtitles"] = subtitles
            record["time"] = parse_timestamp(lines[-1][0], extra_offsets)
            meta = [line.strip() for line, _ in _parse_cell(caption.group(1))]
            products = _section(meta, "Products:", headings)
            if products is None or "Why is this here?" not in meta:
                raise TakeoutFormatError("Missing products or activity controls")
            record["products"] = products
            details = _section(meta, "Details:", headings)
            if details:
                record["details"] = [{"name": d} for d in details]
            why = meta.index("Why is this here?")
            controls = _CONTROLS_RE.search(" ".join(meta[why + 1:]))
            if not controls:
                raise TakeoutFormatError("Missing activity controls")
            record["activityControls"] = [x.strip() for x in controls.group(1).split(",")]
            records.append(record)
        except (TakeoutFormatError, IndexError, AttributeError) as exc:
            raise TakeoutFormatError(f"Record {number}: {exc}") from exc
    return records
