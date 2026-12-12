"""theme-kit 1.0.0 (C:\\Dev\\Agentic\\Tooling\\ui-theming\\theme-kit). Vendored: change the canonical copy,
then copy it into each app. Do not edit a vendored copy. Standard library only.

Reads, validates and writes theme contract v1 files, including the shared theme that synced apps
on this computer have in common (``%APPDATA%\\Agentic\\theme\\current.json``; ``AGENTIC_THEME_FILE``
overrides the path).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

THEME_KIT_VERSION = "1.0.0"
SCHEMA_VERSION = 1
ENV_VAR = "AGENTIC_THEME_FILE"

DEFAULT_THEME: dict[str, Any] = {
    "schemaVersion": 1,
    "mode": "system",
    "accent": "#5fe0a8",
    "surface": "#2f6f5a",
    "material": "glass",
    "radius": 8,
    "border": "subtle",
}

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_CHOICES = {
    "mode": ("system", "light", "dark"),
    "material": ("glass", "solid"),
    "border": ("none", "subtle", "strong"),
}


def parse_theme(raw: Any, base: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a complete v1 theme; invalid or missing fields take the base (default) values."""
    base = base or DEFAULT_THEME
    raw = raw if isinstance(raw, dict) else {}
    theme: dict[str, Any] = {"schemaVersion": 1}
    for key, allowed in _CHOICES.items():
        theme[key] = raw.get(key) if raw.get(key) in allowed else base[key]
    for key in ("accent", "surface"):
        value = raw.get(key)
        theme[key] = value.lower() if isinstance(value, str) and _HEX.match(value) else base[key]
    radius = raw.get("radius")
    if isinstance(radius, (int, float)) and not isinstance(radius, bool) and radius == radius:
        theme["radius"] = round(min(20, max(0, radius)))
    else:
        theme["radius"] = base["radius"]
    name = raw.get("name")
    if isinstance(name, str) and name.strip():
        theme["name"] = name.strip()[:80]
    return {k: theme[k] for k in ("schemaVersion", "name", "mode", "accent", "surface", "material", "radius", "border")
            if k in theme}


def shared_path() -> Path:
    override = os.environ.get(ENV_VAR)
    if override:
        return Path(override)
    appdata = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(appdata) / "Agentic" / "theme" / "current.json"


def read_shared() -> dict[str, Any] | None:
    """The shared theme, or None when no app has written one yet or the file is unreadable."""
    try:
        return parse_theme(json.loads(shared_path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def write_shared(theme: Any) -> dict[str, Any]:
    """Validate and write the shared theme atomically (temporary file, then rename)."""
    clean = parse_theme(theme)
    path = shared_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".current-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(clean, f, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return clean
