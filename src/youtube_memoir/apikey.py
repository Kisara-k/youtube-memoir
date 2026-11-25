"""The YouTube Data API key: the project's git-ignored ``.env`` file, with an environment override.

The owner chose a plain-text file inside the project over the Windows Credential Manager, which
other applications of the same Windows user can read. The key is read on every use (edits apply
without a restart) and is never returned by the server or logged.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV_VAR = "MEMOIR_YOUTUBE_API_KEY"              # process environment override
DOTENV_VAR = "YOUTUBE_DATA_API_V3_KEY"          # name of the key in the .env file
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def read_env_value(path: Path, name: str) -> str | None:
    """The value of ``name`` in a dotenv file (``NAME=value``, optional quotes and ``export``)."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None
    for raw in text.splitlines():
        key, value = _parse(raw)
        if key == name:
            return value or None
    return None


def _parse(raw: str) -> tuple[str | None, str]:
    line = raw.strip()
    if not line or line.startswith("#"):
        return None, ""
    if line.startswith("export "):
        line = line[7:].lstrip()
    key, sep, value = line.partition("=")
    if not sep:
        return None, ""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    else:
        value = value.split(" #", 1)[0].strip()
    return key.strip(), value


def get_api_key() -> str | None:
    value = os.environ.get(ENV_VAR)
    if value:
        return value.strip()
    return read_env_value(ENV_FILE, DOTENV_VAR)


def _rewrite(value: str | None) -> None:
    """Replace (or remove, for None) the key's line in .env, keeping every other line."""
    try:
        lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        lines = []
    kept = [raw for raw in lines if _parse(raw)[0] != DOTENV_VAR]
    if value is not None:
        kept.append(f'{DOTENV_VAR}="{value}"')
    ENV_FILE.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")


def set_api_key(value: str) -> None:
    value = value.strip()
    if not value or any(c in value for c in "\"\r\n"):
        raise ValueError("The key must be one line without quotes")
    _rewrite(value)


def clear_api_key() -> None:
    if read_env_value(ENV_FILE, DOTENV_VAR) is not None:
        _rewrite(None)


def key_source() -> str | None:
    """Where the key comes from, without revealing it: "environment", ".env file" or None."""
    if os.environ.get(ENV_VAR):
        return "environment"
    return ".env file" if read_env_value(ENV_FILE, DOTENV_VAR) else None
