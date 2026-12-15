"""Shape settings this app adds to the theme: control corners and border strengths (docs/DESIGN.md, Controls).

A pilot kept in this app, to move into theme-kit once the owner accepts it. The settings live in
`controls.toml` beside this app's `appearance.toml` and are rendered as system variables appended to
`/api/theme.css`. A missing key means "follow the theme". Reading is tolerant: a bad value falls
back to its default with a warning, as the kit does for theme files.
"""

from __future__ import annotations

import hashlib
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .theme_kit.store import write_atomic

FILE = "controls.toml"
MAX_RADIUS = 15  # px; half the control height, so the maximum is fully round
# key: (lowest, highest, unit for the file comment)
RANGES = {"corners": (0, MAX_RADIUS, "px"), "panel_border": (0, 100, "%"), "field_border": (0, 100, "%"),
          "button_border": (0, 100, "%")}
# Values written by the first version of this file, which had named steps.
LEGACY = {"match": None, "square": 0, "small": 3, "medium": 6, "large": 10, "round": MAX_RADIUS,
          "none": 0, "subtle": 45, "strong": 100}
# The theme's outline setting as a share of the control border, for a panel border nobody has set.
OUTLINE_SHARE = {"none": 0, "subtle": 22, "strong": 40}


@dataclass(frozen=True)
class Controls:
    corners: int | None = None  # control radius in px; None follows the theme corners (0.625 of them)
    panel_border: int | None = None  # % of the control border color; None follows the theme outline
    field_border: int = 100
    button_border: int = 0


def load(folder: Path) -> tuple[Controls, list[str]]:
    path, warnings = folder / FILE, []
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Controls(), warnings
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        return Controls(), [f"{FILE}: not readable ({exc}); using defaults"]
    values: dict[str, Any] = {}
    for key, value in data.items():
        if key not in RANGES:
            warnings.append(f"{FILE}: unknown key {key!r} ignored")
            continue
        low, high, _ = RANGES[key]
        if isinstance(value, str) and value in LEGACY:
            value = LEGACY[value]
            if value is None:
                continue
        if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high:
            values[key] = value
        else:
            warnings.append(f"{FILE}: {key} must be a whole number from {low} to {high}, got {value!r}")
    return Controls(**values), warnings


def save(folder: Path, controls: Controls) -> None:
    lines = ["# Corners and borders for youtube-memoir, written by Settings > Appearance. Safe to edit by hand.",
             "# A key left out follows the theme."]
    for key, value in asdict(controls).items():
        if value is not None:
            low, high, unit = RANGES[key]
            lines.append(f"{key} = {value}  # {low} to {high} {unit}")
    write_atomic(folder / FILE, "\n".join(lines) + "\n")


def patch(folder: Path, changes: dict[str, int]) -> Controls:
    current, _ = load(folder)
    updated = Controls(**{**asdict(current), **changes})
    if updated != current:
        save(folder, updated)
    return updated


def reset(folder: Path) -> None:
    (folder / FILE).unlink(missing_ok=True)


def _edge(share: int) -> str:
    if share >= 100:
        return "var(--t-control-border)"
    return "transparent" if share <= 0 else f"color-mix(in srgb, var(--t-control-border) {share}%, transparent)"


def css(controls: Controls, *, more_contrast: bool) -> str:
    """The system variables the ui-kit stylesheet reads. More contrast (setting or system) always
    restores the full field border, since that border is what carries the 3:1 control boundary."""
    radius = "calc(var(--t-radius) * 0.625)" if controls.corners is None else f"{controls.corners}px"
    field = _edge(100 if more_contrast else controls.field_border)
    lines = [f"  --t-control-radius: {radius};", f"  --t-field-border-color: {field};",
             f"  --t-button-border-color: {_edge(controls.button_border)};"]
    if controls.panel_border is not None:
        lines.append(f"  --t-outline: {_edge(controls.panel_border)};")
    out = "/* Corners and borders (youtube-memoir pilot, web/controls.py). */\n:root {\n" + "\n".join(lines) + "\n}\n"
    if field != _edge(100):
        out += (
            "@media (prefers-contrast: more), (forced-colors: active) {\n"
            f"  :root {{ --t-field-border-color: {_edge(100)}; }}\n}}\n"
        )
    return out


def digest(controls: Controls) -> str:
    return hashlib.sha256(repr(controls).encode()).hexdigest()[:6]
