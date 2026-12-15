"""Presets and an app's appearance on disk (DESIGN D1, D8 to D10, R8).

Layout:
- presets folder (`AGENTIC_PRESETS_DIR`, default `%APPDATA%\\Agentic\\presets`): `*.toml`, one preset
  each, and `schema\\*.json`. Any app, and the preset editor, may read and write it.
- app folder (passed in by the app): `appearance.toml`, the app's own settings and its preset link.
- bundled presets and schemas ship inside this package.

An app's look always comes from its own file, with one exception: while it keeps a preset in sync,
the preset's settings win, and a change made in the app is written to the preset too. No process has
to keep running for that: every app reads the preset file when it starts and watches it while open.

Readers never raise. Writers patch only the keys they change (tomlkit keeps comments, unknown keys
and formatting) and refuse files they cannot safely patch.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
import threading
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomlkit

from .model import (
    DEFAULTS,
    LOOK_KEYS,
    MODES,
    PRESET_ID,
    SCHEMA_VERSION,
    SEED_KEYS,
    SETTING_KEYS,
    Appearance,
    Look,
    ModeBlock,
    Preset,
    SchemaTooNew,
    Values,
    check_schema,
    look_of,
    overlay,
    parse_appearance,
    parse_preset,
    setting_value,
)
from .render import Rendered, render
from .resolve import ROLES

PACKAGE = Path(__file__).parent
BUNDLED_PRESETS = PACKAGE / "presets"
BUNDLED_SCHEMAS = PACKAGE / "schema"
APPEARANCE = "appearance.toml"
DEFAULT_PRESET_ID = "glass-green"
Settings = tuple[Values, dict[str, ModeBlock]]


class WriteRefused(Exception):
    """The target file cannot be changed safely (does not parse, newer schema, keeps changing), or
    the change is not allowed (a built-in preset cannot be renamed or deleted)."""


def presets_root() -> Path:
    override = os.environ.get("AGENTIC_PRESETS_DIR")
    if override:
        return Path(override)
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Agentic" / "presets"


def app_config_dir(app: str, override_env: str | None = None) -> Path:
    """An app's Roaming config folder, overridable for tests by `override_env`."""
    if override_env and os.environ.get(override_env):
        return Path(os.environ[override_env])
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / app


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48].strip("-")
    return slug or "preset"


# Atomic write ------------------------------------------------------------------------------------
def write_atomic(path: Path, text: str) -> None:
    """Temp file in the same folder, fsync, then replace. Retries the replace for about a second when
    another process (antivirus, indexer, an editor) holds the target (03 point 2)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        delay = 0.01
        for attempt in range(8):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(delay)
                delay *= 2
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# Editing a TOML document ------------------------------------------------------------------------
def _set_values(doc, changes: Values) -> None:
    """Set settings in `[settings]`; None removes one. A seed set here applies in every mode, so any
    per-mode value of that seed is removed."""
    if "settings" not in doc:
        doc["settings"] = tomlkit.table()
    table = doc["settings"]
    for key, value in changes.items():
        if value is None:
            table.pop(key, None)
        else:
            table[key] = value
        if key in SEED_KEYS:
            for mode in MODES:
                block = table.get(mode)
                if block is not None and "seeds" in block:
                    block["seeds"].pop(key, None)
                    if not block["seeds"]:
                        del block["seeds"]
                    if not block:
                        del table[mode]
    if not table:
        del doc["settings"]


def _set_modes(doc, modes: dict[str, ModeBlock]) -> None:
    """Replace the per-mode extras in `[settings]`."""
    if "settings" not in doc:
        doc["settings"] = tomlkit.table()
    table = doc["settings"]
    for mode in MODES:
        if mode in table:
            del table[mode]
        block = modes.get(mode)
        if block and (block.seeds or block.roles):
            sub = tomlkit.table()
            if block.seeds:
                sub["seeds"] = dict(block.seeds)
            if block.roles:
                sub["roles"] = dict(block.roles)
            table[mode] = sub
    if not table:
        del doc["settings"]


def _checked(changes: dict[str, Any], *, allow_none: bool = True) -> Values:
    out: Values = {}
    for key, value in changes.items():
        if key not in SETTING_KEYS:
            raise ValueError(f"unknown setting {key!r}")
        if value is None:
            if not allow_none:
                raise ValueError(f"{key} needs a value")
            out[key] = None
            continue
        problems: list[str] = []
        clean = setting_value(key, value, key, problems)
        if clean is None:
            raise ValueError(problems[0])
        out[key] = clean
    return out


# Store -------------------------------------------------------------------------------------------
@dataclass
class State:
    appearance: Appearance  # the app's own file
    preset: Preset | None  # the preset the app applied or syncs with, when it still exists
    synced: bool  # the preset's settings win, and the app's changes go to the preset too
    modified: bool  # the app's settings differ from that preset's (only when not synced)
    values: Values  # what is in effect: every setting has a value
    look: Look
    presets: dict[str, Preset]
    warnings: list[str] = field(default_factory=list)


@dataclass
class _Cached:
    digest: str
    data: dict[str, Any]


class Store:
    def __init__(
        self,
        app_dir: Path,
        presets_dir: Path | None = None,
        *,
        default_preset: str | None = DEFAULT_PRESET_ID,
        bundled_dir: Path = BUNDLED_PRESETS,
    ):
        """`default_preset` is applied (not synced) the first time, while the app has no file yet."""
        self.app_dir = Path(app_dir)
        self.presets_dir = Path(presets_dir) if presets_dir else presets_root()
        self.bundled_dir = bundled_dir
        self.default_preset = default_preset
        self._last_good: dict[Path, _Cached] = {}
        self._lock = threading.RLock()

    # Locations -----------------------------------------------------------------------------------
    @property
    def app_file(self) -> Path:
        return self.app_dir / APPEARANCE

    def preset_file(self, preset_id: str) -> Path:
        return self.presets_dir / f"{preset_id}.toml"

    def watch_paths(self) -> list[Path]:
        self.ensure_dirs()
        return [self.presets_dir, self.app_dir]

    def ensure_dirs(self) -> None:
        for d in (self.presets_dir, self.app_dir):
            d.mkdir(parents=True, exist_ok=True)
        schema_dir = self.presets_dir / "schema"
        schema_dir.mkdir(exist_ok=True)
        for src in BUNDLED_SCHEMAS.glob("*.json"):
            dest = schema_dir / src.name
            if not dest.exists() or dest.read_bytes() != src.read_bytes():
                shutil.copyfile(src, dest)

    # Reading -------------------------------------------------------------------------------------
    def _read(self, path: Path, warnings: list[str]) -> dict[str, Any] | None:
        """Parse a TOML file tolerantly: retry once, then fall back to the last good copy."""
        for attempt in (0, 1):
            try:
                raw = path.read_bytes()
            except FileNotFoundError:
                self._last_good.pop(path, None)
                return None
            except OSError as e:
                if attempt == 0:
                    time.sleep(0.1)
                    continue
                warnings.append(f"{path.name}: could not read ({e.strerror}); using the last good copy")
                return self._fallback(path)
            try:
                data = tomllib.loads(raw.decode("utf-8-sig"))
            except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
                if attempt == 0:
                    time.sleep(0.1)
                    continue
                warnings.append(f"{path}: not valid TOML ({e}); using the last good copy")
                return self._fallback(path)
            self._last_good[path] = _Cached(_digest(raw), data)
            return data
        return self._fallback(path)

    def _fallback(self, path: Path) -> dict[str, Any] | None:
        cached = self._last_good.get(path)
        return cached.data if cached else {}

    def presets(self, warnings: list[str] | None = None) -> dict[str, Preset]:
        warnings = warnings if warnings is not None else []
        found: dict[str, Preset] = {}
        for source, folder in (("bundled", self.bundled_dir), ("user", self.presets_dir)):
            if not folder.is_dir():
                continue
            for path in sorted(folder.glob("*.toml")):
                preset_id = path.stem.lower()
                if not PRESET_ID.match(preset_id):
                    warnings.append(f"{path.name}: file name must be lowercase letters, digits and dashes; skipped")
                    continue
                data = self._read(path, warnings)
                if data is None:
                    continue
                try:
                    preset, w = parse_preset(data, preset_id, source=source, path=str(path), role_names=set(ROLES))
                except SchemaTooNew as e:
                    warnings.append(f"{e}; skipped")
                    continue
                warnings.extend(w)
                found[preset_id] = preset  # a user file replaces a built-in one with the same id
        return found

    def _appearance(self, warnings: list[str]) -> Appearance | None:
        """The app's own file; None when it does not exist yet."""
        data = self._read(self.app_file, warnings)
        if data is None:
            return None
        try:
            appearance, w = parse_appearance(data, f"app {APPEARANCE}", set(ROLES))
        except SchemaTooNew as e:
            warnings.append(f"{e}; using defaults (this app will not change that file)")
            return Appearance()
        warnings.extend(w)
        return appearance

    def state(self) -> State:
        warnings: list[str] = []
        presets = self.presets(warnings)
        own = self._appearance(warnings)
        if own is None:  # first run: the default preset, as if it had been applied
            first = presets.get(self.default_preset or "")
            own = Appearance(dict(first.values), dict(first.modes), first.id) if first else Appearance()
        preset = presets.get(own.preset) if own.preset else None
        mine: Settings = (own.values, own.modes)
        merged = overlay(mine, (preset.values, preset.modes)) if preset else mine
        synced = bool(preset and own.sync)
        values, modes = merged if synced else mine
        modified = bool(preset) and not synced and _full(merged) != _full(mine)
        full = {**DEFAULTS, **values}
        return State(own, preset, synced, modified, full, look_of(full, modes), presets, warnings)

    def render(self, *, transparency: bool = True, state: State | None = None) -> tuple[Rendered, str, State]:
        st = state or self.state()
        out = render(st.look, mode=st.values["mode"], contrast=st.values["contrast"], transparency=transparency)
        return out, _digest(out.css.encode()), st

    # Writing -------------------------------------------------------------------------------------
    def _head(self, kind: str) -> str:
        # tomlkit.comment() writes "# :schema"; Taplo needs "#:schema" exactly.
        ref = (
            f"./schema/preset.v{SCHEMA_VERSION}.schema.json"
            if kind == "preset"
            else (self.presets_dir / "schema" / f"appearance.v{SCHEMA_VERSION}.schema.json").as_uri()
        )
        return f"#:schema {ref}\nschema = {SCHEMA_VERSION}\n"

    def _patch_file(self, path: Path, *, kind: str, edit) -> None:
        """Re-read, check, edit with tomlkit and replace if the file did not change meanwhile."""
        for _ in range(3):
            try:
                raw = path.read_bytes()
            except FileNotFoundError:
                raw = b""
            text = raw.decode("utf-8-sig")
            if raw:
                try:
                    doc = tomlkit.parse(text)
                    check_schema(doc.unwrap(), path.name, [])
                except SchemaTooNew as e:
                    raise WriteRefused(str(e)) from e
                except Exception as e:  # tomlkit raises several parse error types
                    raise WriteRefused(f"{path} is not valid TOML ({e}); fix or delete it first") from e
            else:
                doc = tomlkit.parse(self._head(kind))
            edit(doc)
            new_text = tomlkit.dumps(doc)
            if text.endswith("\n") and not text.endswith("\n\n"):
                new_text = new_text.rstrip("\n") + "\n"  # removing a table leaves a blank line behind
            try:
                current = path.read_bytes()
            except FileNotFoundError:
                current = b""
            if current != raw:
                continue  # changed while we edited: start over from the new content
            if new_text.encode() != raw:
                write_atomic(path, new_text)
            return
        raise WriteRefused(f"{path} kept changing; try again")

    def _first_write(self) -> None:
        """Before the first change, give the app its own file: the default preset, applied."""
        if not self.app_file.exists() and self.default_preset and self.default_preset in self.presets():
            self._apply(self.default_preset, sync=False)

    def _patch_preset(self, preset: Preset, edit) -> None:
        """Edit a preset's file. A built-in preset is first copied to the presets folder, where the
        copy takes its place."""
        path = self.preset_file(preset.id)
        if not path.exists():
            write_atomic(path, self._preset_text(preset.name, preset.description, preset.values, preset.modes))
        self._patch_file(path, kind="preset", edit=edit)

    def _preset_text(self, name: str, description: str, values: Values, modes: dict[str, ModeBlock]) -> str:
        doc = tomlkit.parse(self._head("preset"))
        doc["name"] = name
        if description:
            doc["description"] = description
        _set_values(doc, {k: values[k] for k in SETTING_KEYS if k in values})
        if modes:
            _set_modes(doc, modes)
        return tomlkit.dumps(doc)

    def patch(self, body: dict[str, Any]) -> None:
        """Apply {settings?: {name: value | None}, palette_add?, palette_remove?} to the app.
        None removes the app's own value of a setting, so its default applies. While the app keeps a
        preset in sync, a setting the preset has a value for is written to the preset as well."""
        unknown = set(body) - {"settings", "palette_add", "palette_remove"}
        if unknown:
            raise ValueError(f"unknown keys {sorted(unknown)}")
        settings = _checked(body.get("settings") or {})
        with self._lock:
            self.ensure_dirs()
            self._first_write()
            st = self.state()
            if settings and st.synced and st.preset:
                shared = {k: v for k, v in settings.items() if v is not None and k in st.preset.values}
                if shared:
                    self._patch_preset(st.preset, lambda doc: _set_values(doc, shared))

            def edit(doc):
                if settings:
                    _set_values(doc, settings)
                if "palette_add" in body or "palette_remove" in body:
                    current = [str(c).lower() for c in doc.get("palette", [])]
                    for color in body.get("palette_add", []):
                        if color.lower() not in current:
                            current.append(color.lower())
                    current = [c for c in current if c not in {x.lower() for x in body.get("palette_remove", [])}]
                    arr = tomlkit.array()
                    arr.extend(current)
                    doc["palette"] = arr

            self._patch_file(self.app_file, kind="appearance", edit=edit)

    def apply(self, preset_id: str | None, *, sync: bool = False) -> None:
        """Copy a preset's settings into the app's own, once. Settings the preset leaves out keep
        the app's value. With `sync`, also keep the two in step from now on. None unlinks the app
        from its preset and changes no setting."""
        with self._lock:
            self.ensure_dirs()
            if preset_id is None:
                self._first_write()
                self.absorb()

                def unlink(doc):
                    doc.pop("preset", None)
                    doc.pop("sync", None)

                self._patch_file(self.app_file, kind="appearance", edit=unlink)
            else:
                self._apply(preset_id, sync=sync)

    def _apply(self, preset_id: str, *, sync: bool) -> None:
        presets = self.presets()
        preset = presets.get(preset_id)
        if preset is None:
            raise ValueError(f"no preset {preset_id!r}")
        own = self._appearance([]) or Appearance()
        _values, modes = overlay((own.values, own.modes), (preset.values, preset.modes))

        def edit(doc):
            doc["preset"] = preset.id
            if sync:
                doc["sync"] = True
            else:
                doc.pop("sync", None)
            if preset.values:
                _set_values(doc, preset.values)  # setting a color clears its per-mode values
            if modes or own.modes:
                _set_modes(doc, modes)

        self._patch_file(self.app_file, kind="appearance", edit=edit)

    def set_sync(self, on: bool) -> None:
        """Start or stop keeping the app and its preset in step. Starting applies the preset first,
        so the preset wins; stopping leaves the app with the look it has now."""
        with self._lock:
            self.ensure_dirs()
            self._first_write()
            st = self.state()
            if on:
                if st.preset is None:
                    raise ValueError("choose a preset before syncing with it")
                self._apply(st.preset.id, sync=True)
            else:
                self.absorb()
                self._patch_file(self.app_file, kind="appearance", edit=lambda doc: doc.pop("sync", None))

    def absorb(self) -> bool:
        """While synced, copy the preset's current settings into the app's own file, so the app keeps
        its look if the preset is deleted or the sync is stopped. Returns True if the file changed.
        Called by the watcher after every change and at start; safe to call at any time."""
        with self._lock:
            st = self.state()
            if not (st.synced and st.preset):
                return False
            mine: Settings = (st.appearance.values, st.appearance.modes)
            merged = overlay(mine, (st.preset.values, st.preset.modes))
            if merged == mine:
                return False
            preset = st.preset

            def edit(doc):
                _set_values(doc, preset.values)
                _set_modes(doc, merged[1])

            self._patch_file(self.app_file, kind="appearance", edit=edit)
            return True

    # Presets -------------------------------------------------------------------------------------
    def create_preset(self, name: str, values: Values | None = None, *, select: bool = True) -> str:
        """Write a new preset and return its id. Without `values` it takes the app's current look
        (colors, transparency, corners, outline; not mode or contrast). With `select` the app is
        linked to it, not synced."""
        with self._lock:
            self.ensure_dirs()
            st = self.state()
            if values is None:
                chosen: Values = {k: st.values[k] for k in LOOK_KEYS}
                modes = st.look.modes
            else:
                chosen, modes = _checked(values, allow_none=False), {}
            base_id = slugify(name)
            preset_id, n = base_id, 2
            while preset_id in st.presets or self.preset_file(preset_id).exists():
                preset_id, n = f"{base_id}-{n}", n + 1
            text = self._preset_text(name.strip() or preset_id, "", chosen, modes)
            fd = os.open(self.preset_file(preset_id), os.O_WRONLY | os.O_CREAT | os.O_EXCL)  # never overwrite
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            if select:
                self._apply(preset_id, sync=False)
            return preset_id

    def _user_preset(self, preset_id: str, action: str) -> Preset:
        preset = self.presets().get(preset_id)
        if preset is None:
            raise ValueError(f"no preset {preset_id!r}")
        if preset.source != "user":
            raise WriteRefused(f"{preset.name} is built in and cannot be {action}")
        return preset

    def rename_preset(self, preset_id: str, name: str) -> None:
        """Change a preset's name. Its id, and so every app's link to it, stays the same."""
        if not name.strip():
            raise ValueError("a preset needs a name")
        with self._lock:
            self._user_preset(preset_id, "renamed")
            self._patch_file(
                self.preset_file(preset_id), kind="preset", edit=lambda doc: doc.__setitem__("name", name.strip())
            )

    def delete_preset(self, preset_id: str) -> None:
        """Delete a preset. Apps that applied or synced it keep their look and lose the link."""
        with self._lock:
            self._user_preset(preset_id, "deleted")
            st = self.state()
            if st.preset and st.preset.id == preset_id:
                self.absorb()
            self.preset_file(preset_id).unlink(missing_ok=True)
            self._last_good.pop(self.preset_file(preset_id), None)

    def update_preset(self, preset_id: str, values: Values) -> None:
        """Set a preset's settings; None makes a setting "none" (apps keep their own value).
        Apps that sync with the preset pick the change up when they next read it."""
        changes = _checked(values)
        with self._lock:
            self.ensure_dirs()
            preset = self.presets().get(preset_id)
            if preset is None:
                raise ValueError(f"no preset {preset_id!r}")
            self._patch_preset(preset, lambda doc: _set_values(doc, changes))

    # Migration from theme-kit 2 -------------------------------------------------------------------
    def migrate_v2(self, old_shared: Path | None = None) -> bool:
        """Move a theme-kit 2 setup to presets, once. `old_shared` is the old shared folder
        (`%APPDATA%\\Agentic\\theme`): its user themes become presets, and the app's file, which named
        a theme and its changes (or followed the shared appearance), becomes the app's own settings
        with that theme applied as a preset. Old files are left in place. Returns True if the app's
        file was rewritten."""
        with self._lock:
            self.ensure_dirs()
            old_themes = old_shared / "themes" if old_shared else None
            if old_themes and old_themes.is_dir():
                for path in sorted(old_themes.glob("*.toml")):
                    preset_id = path.stem.lower()
                    data = _raw(path)
                    if data is None or not PRESET_ID.match(preset_id) or self.preset_file(preset_id).exists():
                        continue
                    values, modes = _v1_theme(data)
                    name = data.get("name") if isinstance(data.get("name"), str) else preset_id
                    desc = data.get("description") if isinstance(data.get("description"), str) else ""
                    write_atomic(self.preset_file(preset_id), self._preset_text(name, desc, values, modes))
            own = _raw(self.app_file)
            if own is None or own.get("schema") != 1:
                return False
            source = own
            if own.get("follow", "shared") != "app" and old_shared:
                source = _raw(old_shared / APPEARANCE) or {}
            presets = self.presets()
            theme_id = source.get("theme") if isinstance(source.get("theme"), str) else DEFAULT_PRESET_ID
            preset = presets.get(theme_id) or presets.get(DEFAULT_PRESET_ID)
            settings: Settings = (dict(preset.values), dict(preset.modes)) if preset else ({}, {})
            changed: Values = {}
            overrides = source.get("overrides")
            table = overrides.get(theme_id) if isinstance(overrides, dict) else None
            for key, value in table.items() if isinstance(table, dict) else ():
                if key in LOOK_KEYS and (v := setting_value(key, value, key, [])) is not None:
                    changed[key] = v
            for key in ("mode", "contrast"):
                if key in source and (v := setting_value(key, source[key], key, [])) is not None:
                    changed[key] = v
            values, modes = overlay(settings, (changed, {}))
            doc = tomlkit.parse(self._head("appearance"))
            if preset:
                doc["preset"] = preset.id
            palette = [
                c.lower()
                for c in source.get("palette", [])
                if isinstance(c, str) and setting_value("accent", c, "", [])
            ]
            if palette:
                arr = tomlkit.array()
                arr.extend(list(dict.fromkeys(palette)))
                doc["palette"] = arr
            _set_values(doc, {k: values[k] for k in SETTING_KEYS if k in values})
            if modes:
                _set_modes(doc, modes)
            backup = self.app_file.with_name("appearance.v1.toml")
            if not backup.exists():
                shutil.copyfile(self.app_file, backup)
            write_atomic(self.app_file, tomlkit.dumps(doc))
            return True


def _full(settings: Settings) -> Settings:
    return {**DEFAULTS, **settings[0]}, settings[1]


def _raw(path: Path) -> dict[str, Any] | None:
    try:
        return tomllib.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
        return None


def _v1_theme(data: dict[str, Any]) -> Settings:
    """A theme-kit 2 theme file ([seeds], [style], [light], [dark]) as preset settings."""
    flat = {
        **(data.get("seeds") if isinstance(data.get("seeds"), dict) else {}),
        **(data.get("style") if isinstance(data.get("style"), dict) else {}),
    }
    values = {k: v for k in LOOK_KEYS if k in flat and (v := setting_value(k, flat[k], k, [])) is not None}
    modes: dict[str, ModeBlock] = {}
    for mode in MODES:
        block = data.get(mode)
        if not isinstance(block, dict):
            continue
        seeds = {
            k: v.lower()
            for k, v in (block.get("seeds") or {}).items()
            if k in SEED_KEYS and setting_value(k, v, k, []) is not None
        }
        roles = {
            k: v.lower()
            for k, v in (block.get("roles") or {}).items()
            if k in ROLES and setting_value("accent", v, k, []) is not None
        }
        if seeds or roles:
            modes[mode] = ModeBlock(seeds, roles)
    return values, modes
