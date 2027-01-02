"""Settings, presets and an app's appearance, with field-level, tolerant validation (DESIGN R8).

- A *setting* is one configurable value (`SETTING_KEYS`).
- A *preset* is a named, partial set of settings: each setting has a value or is absent ("none"),
  and an absent setting leaves whatever the app already has.
- An app's *appearance* is its own settings plus an optional link to a preset.

Readers never raise on bad input: invalid fields are dropped with a warning and defaults apply.
`SchemaTooNew` is raised only to tell writers to refuse (DESIGN D10).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any, Literal

SCHEMA_VERSION = 3
MODES = ("light", "dark")
LINKED = "linked"  # fields follow panels, buttons follow fields
SEED_KEYS = ("accent", "surface")
SYSTEM_FONT = "system"  # the kit's own list of Windows fonts
# Density by name, and how far it is from comfortable (0) towards compact (1): --t-compact. Also in model.rs
# and web/appearance.ts.
DENSITY: dict[str, float] = {
    "spacious": -0.5,
    "comfortable": 0,
    "cozy": 0.5,
    "compact": 1,
    "tight": 1.5,
    "dense": 2,
    "densest": 2.5,
}
RENAMED = {"tightest": "dense"}  # a density of 5.3 and 5.4
# Settings with fixed choices, and settings that are whole numbers: (lowest, highest, may be linked, unit).
CHOICES: dict[str, tuple[str, ...]] = {
    "mode": ("system", "light", "dark"),
    "contrast": ("standard", "more"),
    "animations": ("system", "on", "off"),
    "transparency": ("system", "on", "off"),
    "density": tuple(DENSITY),
}
NUMBERS: dict[str, tuple[int, int, bool, str]] = {
    "text_size": (85, 130, False, "percent"),
    "zoom": (70, 160, False, "percent"),
    "radius": (0, 20, False, "pixels"),
    "field_corners": (0, 20, True, "pixels"),
    "button_corners": (0, 20, True, "pixels"),
    "panel_border": (0, 100, False, "percent"),
    "field_border": (0, 100, True, "percent"),
    "button_border": (0, 100, True, "percent"),
    "scrollbar_opacity": (0, 100, False, "percent"),
    "scrollbar_highlight": (0, 100, False, "percent"),
}
SETTING_KEYS = (*CHOICES, "font", *SEED_KEYS, *NUMBERS)
DEFAULTS: dict[str, Any] = {
    "mode": "system",
    "contrast": "standard",
    "animations": "system",
    "transparency": "system",
    "density": "comfortable",
    "font": SYSTEM_FONT,
    "text_size": 100,
    "zoom": 100,
    "accent": "#5fe0a8",
    "surface": "#2f6f5a",
    "radius": 8,
    "field_corners": LINKED,
    "button_corners": LINKED,
    "panel_border": 22,
    "field_border": LINKED,
    "button_border": LINKED,
    "scrollbar_opacity": 55,
    "scrollbar_highlight": 100,
}
OUTLINE_SHARE = {"none": 0, "subtle": 22, "strong": 40}  # schema 2 outline, as a panel border
PRESET_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\Z")
FONT_MARKS = " ._&+-"  # what a font name may hold besides letters and digits
HEX = re.compile(r"^#[0-9a-fA-F]{6}\Z")

Mode = Literal["light", "dark"]
Values = dict[str, Any]  # settings by name; an app's own may be partial


class SchemaTooNew(Exception):
    """A file declares a schema newer than this kit understands; readers fall back, writers refuse."""


@dataclass(frozen=True)
class Seeds:
    accent: str = DEFAULTS["accent"]
    surface: str = DEFAULTS["surface"]


@dataclass(frozen=True)
class ModeBlock:
    """Per-mode extras, written by hand in a file: seeds for one mode, and exact role colors."""

    seeds: dict[str, str] = field(default_factory=dict)
    roles: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Look:
    """What the resolver turns into colors: a color for each mode."""

    seeds: Seeds = Seeds()
    modes: dict[str, ModeBlock] = field(default_factory=dict)

    def seeds_for(self, mode: str) -> Seeds:
        block = self.modes.get(mode)
        return replace(self.seeds, **block.seeds) if block and block.seeds else self.seeds


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    values: Values = field(default_factory=dict)  # every setting: one the file leaves out has its default
    modes: dict[str, ModeBlock] = field(default_factory=dict)
    description: str = ""
    source: str = "bundled"  # bundled | user
    path: str = ""


@dataclass(frozen=True)
class Appearance:
    """An app's own file: its settings, and the preset it last applied or keeps in sync with."""

    values: Values = field(default_factory=dict)
    modes: dict[str, ModeBlock] = field(default_factory=dict)
    preset: str | None = None
    sync: bool = False
    own_colors: tuple[str, ...] = ()  # SEED_KEYS no preset changes, and that change no preset
    palette: tuple[str, ...] = ()


Warnings = list[str]


def _hex(value: Any, where: str, warnings: Warnings) -> str | None:
    if isinstance(value, str) and HEX.match(value):
        return value.lower()
    warnings.append(f'{where} is {value!r}. Use a color like "#336699".')
    return None


def _choice(value: Any, allowed: tuple[str, ...], where: str, warnings: Warnings) -> str | None:
    if isinstance(value, str) and value in allowed:
        return value
    warnings.append(f"{where} is {value!r}. Use one of these: {', '.join(allowed)}.")
    return None


def _font(value: Any, where: str, warnings: Warnings) -> str | None:
    """A font family by name. Its characters are limited because it is written into the stylesheet."""
    if (
        isinstance(value, str)
        and 1 <= len(value) <= 63
        and value[0].isalnum()
        and value[-1] != " "
        and all(c.isalnum() or c in FONT_MARKS for c in value)
    ):
        return value
    warnings.append(f'{where} is {value!r}. Use a font name such as "Verdana", or "system".')
    return None


def _number(key: str, value: Any, where: str, warnings: Warnings) -> int | str | None:
    lowest, highest, linkable, unit = NUMBERS[key]
    if isinstance(value, int) and not isinstance(value, bool) and lowest <= value <= highest:
        return value
    if linkable and value == LINKED:
        return LINKED
    also = ', or "linked"' if linkable else ""
    warnings.append(f"{where} is {value!r}. Use a whole number from {lowest} to {highest} {unit}{also}.")
    return None


def check_schema(data: dict[str, Any], where: str, warnings: Warnings) -> None:
    version = data.get("schema")
    if version is None:
        warnings.append(f"{where} has no version number, so it was read as version {SCHEMA_VERSION}.")
    elif not isinstance(version, int) or isinstance(version, bool):
        warnings.append(
            f"The version number in {where} isn't a whole number, so it was read as version {SCHEMA_VERSION}."
        )
    elif version > SCHEMA_VERSION:
        raise SchemaTooNew(f"{where} was saved by a newer version of the app")


def _unknown(data: dict[str, Any], known: set[str], where: str, warnings: Warnings) -> None:
    for key in data:
        if key not in known:
            warnings.append(f"{where}: unknown setting {key!r} was ignored.")


def setting_value(key: str, value: Any, where: str, warnings: Warnings) -> Any:
    """One setting, checked. None (with a warning) when it is not a valid value for that setting."""
    if key == "density" and isinstance(value, str):
        value = RENAMED.get(value, value)
    if key in CHOICES:
        return _choice(value, CHOICES[key], where, warnings)
    if key in NUMBERS:
        return _number(key, value, where, warnings)
    if key in SEED_KEYS:
        return _hex(value, where, warnings)
    if key == "font":
        return _font(value, where, warnings)
    warnings.append(f"{where} is an unknown setting and was ignored.")
    return None


def upgrade_settings(table: Any) -> None:
    """Rename the settings of a schema 2 `[settings]` table in place: material became transparency,
    outline became the panel border."""
    material, outline = table.pop("material", None), table.pop("outline", None)
    if material in ("glass", "solid") and "transparency" not in table:
        table["transparency"] = "off" if material == "solid" else "system"
    if isinstance(outline, str) and outline in OUTLINE_SHARE and "panel_border" not in table:
        table["panel_border"] = OUTLINE_SHARE[outline]


def outdated(data: Any) -> bool:
    """Written before schema 3 (or without a version, which is read as current)."""
    version = data.get("schema")
    return isinstance(version, int) and not isinstance(version, bool) and version < SCHEMA_VERSION


def _current(data: dict[str, Any]) -> dict[str, Any]:
    if not outdated(data) or not isinstance(data.get("settings"), dict):
        return data
    settings = dict(data["settings"])
    upgrade_settings(settings)
    return {**data, "settings": settings}


def parse_settings(
    data: Any, where: str, warnings: Warnings, role_names: set[str]
) -> tuple[Values, dict[str, ModeBlock]]:
    """A `[settings]` table: the settings that have a value, plus the optional per-mode extras."""
    values: Values = {}
    modes: dict[str, ModeBlock] = {}
    if data is None:
        return values, modes
    if not isinstance(data, dict):
        warnings.append(f"{where} must be a section, not a single value.")
        return values, modes
    _unknown(data, set(SETTING_KEYS) | set(MODES), where, warnings)
    for key in SETTING_KEYS:
        if key in data and (v := setting_value(key, data[key], f"{where}.{key}", warnings)) is not None:
            values[key] = v
    for mode in MODES:
        block = data.get(mode)
        if block is None:
            continue
        if not isinstance(block, dict):
            warnings.append(f"{where}.{mode} must be a section, not a single value.")
            continue
        _unknown(block, {"seeds", "roles"}, f"{where}.{mode}", warnings)
        seeds: dict[str, str] = {}
        raw_seeds = block.get("seeds") or {}
        if isinstance(raw_seeds, dict):
            _unknown(raw_seeds, set(SEED_KEYS), f"{where}.{mode}.seeds", warnings)
            for key in SEED_KEYS:
                if key in raw_seeds and (v := _hex(raw_seeds[key], f"{where}.{mode}.seeds.{key}", warnings)):
                    seeds[key] = v
        roles: dict[str, str] = {}
        raw_roles = block.get("roles") or {}
        if isinstance(raw_roles, dict):
            for role, value in raw_roles.items():
                if role not in role_names:
                    warnings.append(f"{where}.{mode}.roles: unknown color name {role!r} was ignored.")
                elif v := _hex(value, f"{where}.{mode}.roles.{role}", warnings):
                    roles[role] = v
        if seeds or roles:
            modes[mode] = ModeBlock(seeds, roles)
    return values, modes


def parse_preset(
    data: dict[str, Any], preset_id: str, *, source: str, path: str, role_names: set[str]
) -> tuple[Preset, Warnings]:
    warnings: Warnings = []
    where = f"{preset_id}.toml"
    data = _current(data)
    check_schema(data, where, warnings)
    _unknown(data, {"schema", "name", "description", "settings"}, where, warnings)
    values, modes = parse_settings(data.get("settings"), f"{where}: settings", warnings, role_names)
    name = data.get("name") if isinstance(data.get("name"), str) and data["name"].strip() else preset_id
    desc = data.get("description") if isinstance(data.get("description"), str) else ""
    return Preset(preset_id, name.strip(), {**DEFAULTS, **values}, modes, desc, source, path), warnings


def parse_appearance(data: dict[str, Any], where: str, role_names: set[str]) -> tuple[Appearance, Warnings]:
    warnings: Warnings = []
    data = _current(data)
    check_schema(data, where, warnings)
    _unknown(data, {"schema", "preset", "sync", "own_colors", "palette", "settings"}, where, warnings)
    values, modes = parse_settings(data.get("settings"), f"{where}: settings", warnings, role_names)
    preset: str | None = None
    if "preset" in data:
        if isinstance(data["preset"], str) and PRESET_ID.match(data["preset"]):
            preset = data["preset"]
        else:
            warnings.append(
                f'{where}: preset is {data["preset"]!r}. Use the preset\'s file name without ".toml", such as "glass-green".'
            )
    sync = False
    if "sync" in data:
        if isinstance(data["sync"], bool):
            sync = data["sync"] and preset is not None
        else:
            warnings.append(f"{where}: sync is {data['sync']!r}. Use true or false.")
    own_colors: tuple[str, ...] = ()
    if "own_colors" in data:
        raw = data["own_colors"]
        if isinstance(raw, list) and all(item in SEED_KEYS for item in raw):
            own_colors = tuple(key for key in SEED_KEYS if key in raw)
        else:
            warnings.append(f'{where}: own_colors is {raw!r}. Use a list of "accent" and "surface".')
    palette: tuple[str, ...] = ()
    if "palette" in data:
        if isinstance(data["palette"], list):
            seen: list[str] = []
            for i, item in enumerate(data["palette"]):
                if (v := _hex(item, f"{where}: palette[{i}]", warnings)) and v not in seen:
                    seen.append(v)
            palette = tuple(seen)
        else:
            warnings.append(f"{where}: palette must be a list of colors.")
    return Appearance(values, modes, preset, sync, own_colors, palette), warnings


def overlay(
    base: tuple[Values, dict[str, ModeBlock]], top: tuple[Values, dict[str, ModeBlock]]
) -> tuple[Values, dict[str, ModeBlock]]:
    """`top`'s settings over `base`'s. A seed set by `top` wins in every mode, unless `top` itself
    gives that seed per mode; roles are merged per mode."""
    values = {**base[0], **top[0]}
    modes: dict[str, ModeBlock] = {}
    for mode in MODES:
        below, above = base[1].get(mode, ModeBlock()), top[1].get(mode, ModeBlock())
        seeds = {k: v for k, v in below.seeds.items() if k not in top[0]} | above.seeds
        roles = {**below.roles, **above.roles}
        if seeds or roles:
            modes[mode] = ModeBlock(seeds, roles)
    return values, modes


def without(
    settings: tuple[Values, dict[str, ModeBlock]], colors: tuple[str, ...]
) -> tuple[Values, dict[str, ModeBlock]]:
    """These settings without some colors, also where a mode has its own."""
    values = {k: v for k, v in settings[0].items() if k not in colors}
    modes: dict[str, ModeBlock] = {}
    for mode, block in settings[1].items():
        seeds = {k: v for k, v in block.seeds.items() if k not in colors}
        if seeds or block.roles:
            modes[mode] = ModeBlock(seeds, block.roles)
    return values, modes


def look_of(values: Values, modes: dict[str, ModeBlock]) -> Look:
    return Look(Seeds(values["accent"], values["surface"]), modes)


def effective(values: Values) -> dict[str, int]:
    """What each corner and border setting comes to with its links followed."""
    out: dict[str, int] = {}
    for group in (("radius", "field_corners", "button_corners"), ("panel_border", "field_border", "button_border")):
        above = 0
        for key in group:
            above = above if values[key] == LINKED else values[key]
            out[key] = above
    return out
