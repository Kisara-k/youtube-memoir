"""Synthetic Takeout archives built in code (no personal data in the repository)."""

from __future__ import annotations

import html
import json
import zipfile
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from youtube_memoir.library import Library

IST = timezone(timedelta(hours=5, minutes=30))
BASE = int(datetime(2025, 3, 1, 12, 0, 0, tzinfo=UTC).timestamp())
YT = "Takeout/YouTube and YouTube Music"
HIST = f"{YT}/history"
CHAN = f"{YT}/channels/channel.csv"


@pytest.fixture(autouse=True)
def isolated_key(monkeypatch, tmp_path):
    """Tests never see the developer's key: a temporary .env file and no environment key."""
    import youtube_memoir.apikey as apikey
    env_file = tmp_path / "test.env"
    monkeypatch.delenv(apikey.ENV_VAR, raising=False)
    monkeypatch.setattr(apikey, "ENV_FILE", env_file)
    return env_file


@pytest.fixture(autouse=True)
def isolated_theme(monkeypatch, tmp_path):
    """Tests never touch the real preset and settings folders in %APPDATA% or depend on the Windows transparency switch."""
    root = tmp_path / "theme"
    monkeypatch.setenv("AGENTIC_THEME_DIR", str(root / "shared"))  # where theme-kit 2 kept files; read once to migrate
    monkeypatch.setenv("AGENTIC_PRESETS_DIR", str(root / "presets"))
    monkeypatch.setenv("MEMOIR_CONFIG_DIR", str(root / "app"))
    monkeypatch.setenv("AGENTIC_THEME_TRANSPARENCY", "1")
    return root


def vid(n: int) -> str:
    return f"vid{n:08d}".replace("0", "A")[:11].ljust(11, "x")


def ist(ts: int) -> str:
    dt = datetime.fromtimestamp(ts, UTC).astimezone(IST)
    hour = dt.hour % 12 or 12
    ampm = "AM" if dt.hour < 12 else "PM"
    return f"{dt.strftime('%b')} {dt.day}, {dt.year}, {hour}:{dt.minute:02d}:{dt.second:02d} {ampm} IST"


def _cell(header: str, body: str, ts: int, details: list[str] | None = None,
          controls: str = "YouTube watch history") -> str:
    det = "".join(f"<b>Details:</b><br>&emsp;{d}<br>" for d in (details or []))
    return (
        '<div class="outer-cell mdl-cell mdl-cell--12-col mdl-shadow--2dp"><div class="mdl-grid">'
        f'<div class="header-cell mdl-cell mdl-cell--12-col"><p class="mdl-typography--title">{header}<br></p></div>'
        f'<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1">{body}{ist(ts)}<br></div>'
        '<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1 mdl-typography--text-right"></div>'
        '<div class="content-cell mdl-cell mdl-cell--12-col mdl-typography--caption"><b>Products:</b><br>&emsp;YouTube<br>'
        f'{det}<b>Why is this here?</b><br>&emsp;This activity was saved to your Google Account because the '
        f'following settings were on:&nbsp;{controls}.&nbsp;You can control these settings &nbsp;'
        '<a href="https://myaccount.google.com/activitycontrols">here</a>.</div></div></div>')


def watch_cell(video: str, ts: int, title: str | None = "A video", channel: tuple | None = (
        "UC" + "c" * 22, "Some Channel"), music: bool = False, ad: bool = False) -> str:
    host = "music.youtube.com" if music else "www.youtube.com"
    url = f"https://{host}/watch?v={video}"
    body = f'Watched\xa0<a href="{url}">{html.escape(title or url)}</a><br>'
    if ad:
        body += "Watched at 3:33 AM<br>"
    elif channel:
        body += f'<a href="https://www.youtube.com/channel/{channel[0]}">{html.escape(channel[1])}</a><br>'
    return _cell("YouTube Music" if music else "YouTube", body, ts,
                 ["From Google Ads"] if ad else None)


def search_cell(query: str, ts: int) -> str:
    from urllib.parse import quote_plus
    body = (f'Searched for\xa0<a href="https://www.youtube.com/results?search_query='
            f'{quote_plus(query)}">{html.escape(query)}</a><br>')
    return _cell("YouTube", body, ts, controls="YouTube search history")


def other_cell(text_html: str, ts: int, details: list[str] | None = None) -> str:
    return _cell("YouTube", text_html + "<br>", ts, details)


def document(cells: list[str]) -> str:
    return ('<html><head><title>My Activity History</title></head><body><div class="mdl-grid">'
            + "".join(cells) + "</div></body></html>")


def watch_json(video: str, ts: int, ms: int | None = 123, title: str | None = None,
               ad: bool = False) -> dict:
    url = f"https://www.youtube.com/watch?v={video}"
    t = datetime.fromtimestamp(ts, UTC)
    time = t.strftime("%Y-%m-%dT%H:%M:%S") + (f".{ms:03d}Z" if ms is not None else "Z")
    rec = {"header": "YouTube", "title": f"Watched {title or url}", "titleUrl": url, "time": time,
           "products": ["YouTube"], "activityControls": ["YouTube watch history"]}
    if ad:
        rec["details"] = [{"name": "From Google Ads"}]
    return rec


def make_archive(directory: Path, name: str, watch: list[str] | list[dict] | None = None,
                 search: list[str] | list[dict] | None = None, channel: tuple | None = None,
                 fmt: str = "html", extra: dict[str, str] | None = None) -> Path:
    """``extra`` adds files by path below "Takeout/YouTube and YouTube Music/"."""
    path = directory / name
    with zipfile.ZipFile(path, "w") as zf:
        for rel, text in (extra or {}).items():
            zf.writestr(f"{YT}/{rel}", text)
        for kind, items in (("watch", watch), ("search", search)):
            if items is None:
                continue
            if fmt == "html":
                zf.writestr(f"{HIST}/{kind}-history.html", document(items))
            else:
                zf.writestr(f"{HIST}/{kind}-history.json", json.dumps(items))
        if channel:
            zf.writestr(CHAN, "Channel ID,Channel Title (Original),Channel Visibility\n"
                              f"{channel[0]},{channel[1]},Public\n")
    return path


@pytest.fixture
def library(tmp_path: Path):
    lib = Library(tmp_path / "library")
    lib.update_settings({"display_timezone": "Asia/Kolkata"})
    yield lib
    lib.close()


def totals(lib: Library, kind: str = "watch", include_merged: bool = False) -> int:
    sql = "SELECT coalesce(sum(multiplicity), 0) FROM events WHERE kind = ? AND is_ad = 0"
    if not include_merged:
        sql += " AND merged_into IS NULL"
    return lib.history.read().execute(sql, (kind,)).fetchone()[0]
