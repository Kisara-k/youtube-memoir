"""Control shape settings: corners and border strength of fields and buttons (docs/DESIGN.md, Controls).

A pilot kept in this app, to move into theme-kit once the owner accepts it. The settings live in
`controls.toml` beside this app's `appearance.toml` and are rendered as three system variables that
the stylesheet appended to `/api/theme.css` carries. Reading is tolerant: a bad value falls back to
its default with a warning, as the kit does for theme files.
"""

from __future__ import annotations

import hashlib
import tomllib
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from .theme_kit.store import write_atomic

FILE = "controls.toml"
# Control radius in px; "match" follows the theme's Corners setting (0.625 of the card radius).
CORNERS = {"match": None, "square": 0, "small": 3, "medium": 6, "large": 10, "round": 999}
BORDERS = ("none", "subtle", "strong")
CHOICES = {"corners": tuple(CORNERS), "field_border": BORDERS, "button_border": BORDERS}
# Share of the 3:1 control-border role each strength keeps.
EDGE = {"none": "transparent", "subtle": "color-mix(in srgb, var(--t-control-border) 45%, transparent)",
        "strong": "var(--t-control-border)"}


@dataclass(frozen=True)
class Controls:
    corners: str = "match"
    field_border: str = "strong"
    button_border: str = "none"


def load(folder: Path) -> tuple[Controls, list[str]]:
    path, warnings = folder / FILE, []
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Controls(), warnings
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        return Controls(), [f"{FILE}: not readable ({exc}); using defaults"]
    values = {}
    for key, value in data.items():
        if key not in CHOICES:
            warnings.append(f"{FILE}: unknown key {key!r} ignored")
        elif value not in CHOICES[key]:
            warnings.append(f"{FILE}: {key} must be one of {', '.join(CHOICES[key])}, got {value!r}")
        else:
            values[key] = value
    return Controls(**values), warnings


def save(folder: Path, controls: Controls) -> None:
    lines = ["# Control shape for youtube-memoir, written by Settings > Appearance. Safe to edit by hand."]
    lines += [f'{f.name} = "{getattr(controls, f.name)}"  # {" | ".join(CHOICES[f.name])}' for f in fields(controls)]
    write_atomic(folder / FILE, "\n".join(lines) + "\n")


def patch(folder: Path, changes: dict[str, str]) -> Controls:
    current, _ = load(folder)
    updated = Controls(**{**asdict(current), **changes})
    if updated != current:
        save(folder, updated)
    return updated


def css(controls: Controls, *, more_contrast: bool) -> str:
    """The system variables the ui-kit stylesheet reads. More contrast (setting or system) always
    restores the full field border, since that border is what carries the 3:1 control boundary."""
    px = CORNERS[controls.corners]
    radius = "calc(var(--t-radius) * 0.625)" if px is None else f"{px}px"
    field = EDGE["strong" if more_contrast else controls.field_border]
    out = (
        "/* Control shape (youtube-memoir pilot, web/controls.py). */\n"
        f":root {{\n  --t-control-radius: {radius};\n  --t-field-border-color: {field};\n"
        f"  --t-button-border-color: {EDGE[controls.button_border]};\n}}\n"
    )
    if field != EDGE["strong"]:
        out += (
            "@media (prefers-contrast: more), (forced-colors: active) {\n"
            f"  :root {{ --t-field-border-color: {EDGE['strong']}; }}\n}}\n"
        )
    return out


def digest(controls: Controls) -> str:
    return hashlib.sha256(repr(controls).encode()).hexdigest()[:6]
