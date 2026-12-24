"""Corner, border, animation and transparency settings this app adds to the kit's (docs/DESIGN.md, Controls).

A pilot kept in this app, to move into theme-kit once the owner accepts it. The settings live in
`controls.toml` beside this app's `appearance.toml` and are rendered as system variables appended to
`/api/theme.css`.

Corner rounding and border strength each run panels, fields, buttons. Fields and buttons are linked
by default: a key left out of the file means "linked", fields to panels and buttons to fields, so
one slider moves all three until a link is turned off. Reading is tolerant: a bad value falls back
to linked with a warning, as the kit does for its own files.

Animations and transparency are system, on or off. They are how the app behaves, not part of a look, so
Reset keeps them and they do not count as a change to a preset. Transparency alone decides between glass
and solid panels: the kit's own `material` setting, which presets carry, is not used here.
"""

from __future__ import annotations

import hashlib
import tomllib
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from .theme_kit.render import GLASS_ENV, SOLID_ENV
from .theme_kit.store import State, write_atomic

FILE = "controls.toml"
VERSION = 2
MAX_RADIUS = 20  # px, the same range as panel corners so a linked value always fits
# key: (lowest, highest, unit for the file comment)
RANGES = {"field_corners": (0, MAX_RADIUS, "px"), "button_corners": (0, MAX_RADIUS, "px"),
          "panel_border": (0, 100, "%"), "field_border": (0, 100, "%"), "button_border": (0, 100, "%")}
# Files written before links existed: one corner value for fields and buttons, named steps before that.
LEGACY_KEYS = {"corners": "field_corners"}
LEGACY = {"match": None, "square": 0, "small": 3, "medium": 6, "large": 10, "round": 15,
          "none": 0, "subtle": 45, "strong": 100}
# The outline setting as a share of the control border, for a panel border nobody has set.
OUTLINE_SHARE = {"none": 0, "subtle": 22, "strong": 40}

SWITCH = ("system", "on", "off")
SWITCHES = ("animations", "transparency")  # keys that take one of SWITCH


@dataclass(frozen=True)
class Controls:
    """None is "linked": fields to panels, buttons to fields. For the panel border, None follows
    the kit's outline setting."""

    field_corners: int | None = None  # px
    button_corners: int | None = None
    panel_border: int | None = None  # % of the control border color
    field_border: int | None = None
    button_border: int | None = None
    animations: str = "system"
    transparency: str = "system"

    @property
    def customized(self) -> bool:
        return self != self.switches()

    def switches(self) -> Controls:
        """Only the settings Reset keeps."""
        return Controls(animations=self.animations, transparency=self.transparency)

    def effective(self, *, radius: int, outline: str) -> dict[str, int]:
        """The value each slider shows, links followed."""
        field_corners = radius if self.field_corners is None else self.field_corners
        panel_border = OUTLINE_SHARE[outline] if self.panel_border is None else self.panel_border
        field_border = panel_border if self.field_border is None else self.field_border
        return {
            "field_corners": field_corners,
            "button_corners": field_corners if self.button_corners is None else self.button_corners,
            "panel_border": panel_border,
            "field_border": field_border,
            "button_border": field_border if self.button_border is None else self.button_border,
        }


def load(folder: Path) -> tuple[Controls, list[str]]:
    path, warnings = folder / FILE, []
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Controls(), warnings
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        return Controls(), [f"{FILE}: not readable ({exc}); using defaults"]
    old = data.pop("version", None) != VERSION
    values: dict[str, Any] = {}
    for key, value in data.items():
        if key in SWITCHES:
            if value in SWITCH:
                values[key] = value
            else:
                warnings.append(f"{FILE}: {key} must be one of {', '.join(SWITCH)}, got {value!r}")
            continue
        key = LEGACY_KEYS.get(key, key) if old else key
        if key not in RANGES:
            warnings.append(f"{FILE}: unknown key {key!r} ignored")
            continue
        low, high, _ = RANGES[key]
        if old and isinstance(value, str) and value in LEGACY:
            value = LEGACY[value]
            if value is None:
                continue
        if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high:
            values[key] = value
        else:
            warnings.append(f"{FILE}: {key} must be a whole number from {low} to {high}, got {value!r}")
    if old and "button_border" in values and values["button_border"] == values.get("field_border"):
        del values["button_border"]  # equal before links existed: linked now, the same look
    return Controls(**values), warnings


def save(folder: Path, controls: Controls) -> None:
    lines = ["# Written by Settings > Appearance in youtube-memoir. Safe to edit by hand.",
             "# A key left out is linked: fields to panels, buttons to fields.",
             f"version = {VERSION}"]
    for key, value in asdict(controls).items():
        if key in SWITCHES:
            if value != "system":
                lines.append(f'{key} = "{value}"  # {", ".join(SWITCH)}')
        elif value is not None:
            low, high, unit = RANGES[key]
            lines.append(f"{key} = {value}  # {low} to {high} {unit}")
    write_atomic(folder / FILE, "\n".join(lines) + "\n")


def patch(folder: Path, changes: dict[str, Any]) -> Controls:
    """Set values; None links one again."""
    current, _ = load(folder)
    updated = Controls(**{**asdict(current), **changes})
    if updated != current:
        save(folder, updated)
    return updated


def reset(folder: Path) -> None:
    kept = load(folder)[0].switches()
    if kept == Controls():
        (folder / FILE).unlink(missing_ok=True)
    else:
        save(folder, kept)


def _edge(share: int) -> str:
    if share >= 100:
        return "var(--t-control-border)"
    return "transparent" if share <= 0 else f"color-mix(in srgb, var(--t-control-border) {share}%, transparent)"


def css(controls: Controls, *, more_contrast: bool) -> str:
    """The system variables the ui-kit stylesheet reads. A linked value is written as a reference to
    the one it follows, so it moves with it. More contrast (setting or system) always restores the
    full field border, since that border is what carries the 3:1 control boundary."""
    full = _edge(100)
    field_radius = "var(--t-radius)" if controls.field_corners is None else f"{controls.field_corners}px"
    button_radius = "var(--t-field-radius)" if controls.button_corners is None else f"{controls.button_corners}px"
    field = "var(--t-outline)" if controls.field_border is None else _edge(controls.field_border)
    if more_contrast:
        field = full
    button = "var(--t-field-border-color)" if controls.button_border is None else _edge(controls.button_border)
    lines = []
    if controls.panel_border is not None:
        lines.append(f"  --t-outline: {_edge(controls.panel_border)};")
    lines += [f"  --t-field-radius: {field_radius};", f"  --t-button-radius: {button_radius};",
              "  --t-control-radius: var(--t-field-radius);",
              f"  --t-field-border-color: {field};", f"  --t-button-border-color: {button};"]
    if controls.animations != "system":  # unset, the stylesheet follows the system's reduced motion setting
        lines.append(f"  --t-motion: {1 if controls.animations == 'on' else 0};")
    out = "/* Corners and borders (youtube-memoir pilot, web/controls.py). */\n:root {\n" + "\n".join(lines) + "\n}\n"
    if field != full:
        out += (
            "@media (prefers-contrast: more), (forced-colors: active) {\n"
            f"  :root {{ --t-field-border-color: {full}; }}\n}}\n"
        )
    return out


def glass(controls: Controls, state: State, *, system: bool) -> tuple[State, bool]:
    """The kit's state and transparency flag for this setting; `system` is what Windows allows."""
    style = replace(state.look.style, material="glass")
    allowed = system if controls.transparency == "system" else controls.transparency == "on"
    return replace(state, look=replace(state.look, style=style)), allowed


def keep_glass(css: str) -> str:
    """For transparency "on": drop the browser's reduced transparency condition, which Windows'
    switch also sets. More contrast and forced colors still give solid panels."""
    return css.replace(GLASS_ENV, "(not (forced-colors: active))").replace(SOLID_ENV, "(forced-colors: active)")


def digest(controls: Controls) -> str:
    return hashlib.sha256(repr(controls).encode()).hexdigest()[:6]
