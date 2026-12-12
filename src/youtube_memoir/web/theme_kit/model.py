"""Theme and appearance data model with field-level, tolerant validation (DESIGN R8).

Readers never raise on bad input: invalid fields are dropped with a warning and defaults apply.
`SchemaTooNew` is raised only to tell writers to refuse (DESIGN D10).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any, Literal

SCHEMA_VERSION = 1
MODES = ("light", "dark")
MATERIALS = ("glass", "solid")
OUTLINES = ("none", "subtle", "strong")
CONTRASTS = ("standard", "more")
MODE_PREFS = ("system", "light", "dark")
FOLLOW = ("shared", "app")
SEED_KEYS = ("accent", "surface")
STYLE_KEYS = ("material", "radius", "outline")
OVERRIDE_KEYS = SEED_KEYS + STYLE_KEYS
THEME_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
DEFAULT_THEME_ID = "glass-green"

Mode = Literal["light", "dark"]


class SchemaTooNew(Exception):
    """A file declares a schema newer than this kit understands; readers fall back, writers refuse."""


@dataclass(frozen=True)
class Seeds:
    accent: str = "#5fe0a8"
    surface: str = "#2f6f5a"


@dataclass(frozen=True)
class Style:
    material: str = "glass"
    radius: int = 8
    outline: str = "subtle"


@dataclass(frozen=True)
class ModeBlock:
    seeds: dict[str, str] = field(default_factory=dict)
    roles: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    seeds: Seeds
    style: Style = Style()
    description: str = ""
    modes: dict[str, ModeBlock] = field(default_factory=dict)
    source: str = "bundled"  # bundled | user
    path: str = ""

    def seeds_for(self, mode: str) -> Seeds:
        block = self.modes.get(mode)
        return replace(self.seeds, **block.seeds) if block and block.seeds else self.seeds


@dataclass(frozen=True)
class Appearance:
    theme: str = DEFAULT_THEME_ID
    mode: str = "system"
    contrast: str = "standard"
    palette: tuple[str, ...] = ()
    overrides: dict[str, dict[str, Any]] = field(default_factory=dict)
    follow: str | None = None  # only in an app's own file


Warnings = list[str]


def _hex(value: Any, where: str, warnings: Warnings) -> str | None:
    if isinstance(value, str) and HEX.match(value):
        return value.lower()
    warnings.append(f'{where}: expected a color like "#336699", got {value!r}')
    return None


def _choice(value: Any, allowed: tuple[str, ...], where: str, warnings: Warnings) -> str | None:
    if value in allowed:
        return value
    warnings.append(f"{where}: expected one of {', '.join(allowed)}, got {value!r}")
    return None


def _radius(value: Any, where: str, warnings: Warnings) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 20:
        return value
    warnings.append(f"{where}: expected a whole number of pixels from 0 to 20, got {value!r}")
    return None


def check_schema(data: dict[str, Any], where: str, warnings: Warnings) -> None:
    version = data.get("schema")
    if version is None:
        warnings.append(f"{where}: no schema version, assuming {SCHEMA_VERSION}")
    elif not isinstance(version, int) or isinstance(version, bool):
        warnings.append(f"{where}: schema must be a whole number, assuming {SCHEMA_VERSION}")
    elif version > SCHEMA_VERSION:
        raise SchemaTooNew(f"{where}: schema {version} is newer than this app understands ({SCHEMA_VERSION})")


def _unknown(data: dict[str, Any], known: set[str], where: str, warnings: Warnings) -> None:
    for key in data:
        if key not in known:
            warnings.append(f"{where}: unknown key {key!r} ignored")


def _seed_values(data: Any, where: str, warnings: Warnings) -> dict[str, str]:
    out: dict[str, str] = {}
    if not isinstance(data, dict):
        warnings.append(f"{where}: expected a table")
        return out
    _unknown(data, set(SEED_KEYS), where, warnings)
    for key in SEED_KEYS:
        if key in data and (v := _hex(data[key], f"{where}.{key}", warnings)):
            out[key] = v
    return out


def style_value(key: str, value: Any, where: str, warnings: Warnings) -> Any:
    if key == "material":
        return _choice(value, MATERIALS, where, warnings)
    if key == "outline":
        return _choice(value, OUTLINES, where, warnings)
    if key == "radius":
        return _radius(value, where, warnings)
    if key in SEED_KEYS:
        return _hex(value, where, warnings)
    warnings.append(f"{where}: unknown key ignored")
    return None


def parse_theme(
    data: dict[str, Any], theme_id: str, *, source: str, path: str, role_names: set[str]
) -> tuple[Theme | None, Warnings]:
    """Parse a theme table. Returns None (with warnings) when it is unusable, e.g. no valid seeds."""
    warnings: Warnings = []
    where = f"theme {theme_id}"
    check_schema(data, where, warnings)
    _unknown(data, {"schema", "name", "description", "seeds", "style", "light", "dark"}, where, warnings)
    seeds = _seed_values(data.get("seeds", {}), f"{where} [seeds]", warnings)
    if set(seeds) != set(SEED_KEYS):
        warnings.append(f"{where}: [seeds] needs both accent and surface; theme skipped")
        return None, warnings
    style_in = data.get("style", {})
    style: dict[str, Any] = {}
    if isinstance(style_in, dict):
        _unknown(style_in, set(STYLE_KEYS), f"{where} [style]", warnings)
        for key in STYLE_KEYS:
            if (
                key in style_in
                and (v := style_value(key, style_in[key], f"{where} [style].{key}", warnings)) is not None
            ):
                style[key] = v
    modes: dict[str, ModeBlock] = {}
    for mode in MODES:
        block = data.get(mode)
        if block is None:
            continue
        if not isinstance(block, dict):
            warnings.append(f"{where} [{mode}]: expected a table")
            continue
        _unknown(block, {"seeds", "roles"}, f"{where} [{mode}]", warnings)
        mode_seeds = _seed_values(block.get("seeds", {}), f"{where} [{mode}.seeds]", warnings)
        roles: dict[str, str] = {}
        for role, value in (block.get("roles") or {}).items():
            if role not in role_names:
                warnings.append(f"{where} [{mode}.roles]: unknown role {role!r} ignored")
            elif v := _hex(value, f"{where} [{mode}.roles].{role}", warnings):
                roles[role] = v
        modes[mode] = ModeBlock(mode_seeds, roles)
    name = data.get("name") if isinstance(data.get("name"), str) and data["name"].strip() else theme_id
    desc = data.get("description") if isinstance(data.get("description"), str) else ""
    return Theme(theme_id, name.strip(), Seeds(**seeds), Style(**style), desc, modes, source, path), warnings


def parse_appearance(data: dict[str, Any], where: str, *, app_file: bool) -> tuple[Appearance, Warnings]:
    warnings: Warnings = []
    check_schema(data, where, warnings)
    known = {"schema", "theme", "mode", "contrast", "palette", "overrides"} | ({"follow"} if app_file else set())
    _unknown(data, known, where, warnings)
    values: dict[str, Any] = {}
    if "theme" in data:
        if isinstance(data["theme"], str) and THEME_ID.match(data["theme"]):
            values["theme"] = data["theme"]
        else:
            warnings.append(f'{where}: theme must be a theme id such as "glass-green", got {data["theme"]!r}')
    for key, allowed in (("mode", MODE_PREFS), ("contrast", CONTRASTS)) + ((("follow", FOLLOW),) if app_file else ()):
        if key in data and (v := _choice(data[key], allowed, f"{where}.{key}", warnings)):
            values[key] = v
    if "palette" in data:
        if isinstance(data["palette"], list):
            seen: list[str] = []
            for i, item in enumerate(data["palette"]):
                if (v := _hex(item, f"{where}.palette[{i}]", warnings)) and v not in seen:
                    seen.append(v)
            values["palette"] = tuple(seen)
        else:
            warnings.append(f"{where}.palette: expected a list of colors")
    overrides: dict[str, dict[str, Any]] = {}
    raw = data.get("overrides", {})
    if isinstance(raw, dict):
        for tid, table in raw.items():
            if not THEME_ID.match(str(tid)) or not isinstance(table, dict):
                warnings.append(f"{where} [overrides.{tid}]: expected a table named by a theme id")
                continue
            clean = {}
            for key, value in table.items():
                if key not in OVERRIDE_KEYS:
                    warnings.append(f"{where} [overrides.{tid}]: unknown key {key!r} ignored")
                elif (v := style_value(key, value, f"{where} [overrides.{tid}].{key}", warnings)) is not None:
                    clean[key] = v
            overrides[str(tid)] = clean
    else:
        warnings.append(f"{where}.overrides: expected a table")
    return Appearance(overrides=overrides, **values), warnings


def apply_overrides(theme: Theme, overrides: dict[str, Any]) -> Theme:
    seeds = {k: v for k, v in overrides.items() if k in SEED_KEYS}
    style = {k: v for k, v in overrides.items() if k in STYLE_KEYS}
    t = theme
    if seeds:
        # A seed override replaces that seed in every mode (per-mode seeds stay a theme-file feature).
        t = replace(
            t,
            seeds=replace(t.seeds, **seeds),
            modes={
                m: replace(b, seeds={k: v for k, v in b.seeds.items() if k not in seeds}) for m, b in t.modes.items()
            },
        )
    if style:
        t = replace(t, style=replace(t.style, **style))
    return t
