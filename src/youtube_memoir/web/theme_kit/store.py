"""Presets and an app's appearance on disk (DESIGN D1, D8 to D10, R8).

Layout:
- presets folder (`AGENTIC_PRESETS_DIR`, default `%APPDATA%\\Agentic\\presets`): `*.toml`, one preset
  each, and `schema\\*.json`. Any app, and the preset editor, may read and write it.
- app folder (passed in by the app): `appearance.toml`, the app's own settings and its preset link.
- bundled presets and schemas ship inside this package.

An app's look always comes from its own file, with one exception: while it keeps a preset in sync,
the preset's settings win, and a change made in the app is written to the preset too. No process has
to keep running for that: every app reads the preset file when it starts and watches it while open.
Colors in `own_colors` take no part in any of this: they are only ever the app's own.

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
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomlkit

from .model import (
    DEFAULTS,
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
    outdated,
    overlay,
    parse_appearance,
    parse_preset,
    parse_settings,
    setting_value,
    upgrade_settings,
    without,
)
from .render import Rendered, render
from .resolve import ROLES

PACKAGE = Path(__file__).parent
BUNDLED_PRESETS = PACKAGE / "presets"
BUNDLED_SCHEMAS = PACKAGE / "schema"
APPEARANCE = "appearance.toml"
DEFAULT_PRESET_ID = "glass-green"
Settings = tuple[Values, dict[str, ModeBlock]]
Files = dict[Path, bytes]
UNDO_STEPS = 50  # changes that can still be undone; a notification offers it for seconds only


class WriteRefused(Exception):
    """The target file cannot be changed safely (does not parse, newer schema, keeps changing), or
    the change is not allowed (a built-in preset cannot be deleted)."""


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
def write_atomic(path: Path, text: str | bytes) -> None:
    """Temp file in the same folder, fsync, then replace. Retries the replace for about a second when
    another process (antivirus, indexer, an editor) holds the target (03 point 2)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode() if isinstance(text, str) else text)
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
    modified: bool  # not synced, and the settings differ from that preset's (without one, from the app's defaults)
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
        defaults: dict[str, Any] | None = None,
        zoom: bool = False,
        bundled_dir: Path = BUNDLED_PRESETS,
    ):
        """The app's first look, while it has no file yet: `defaults`, a `[settings]` table with the
        app's own look, or else `default_preset`, applied and not synced. `zoom`: the app zooms its
        own windows."""
        self.app_dir = Path(app_dir)
        self.presets_dir = Path(presets_dir) if presets_dir else presets_root()
        self.bundled_dir = bundled_dir
        self.zoom = zoom
        self.defaults: Settings = parse_settings(defaults, "app defaults", [], set(ROLES))
        self.default_preset = None if defaults else default_preset
        self._last_good: dict[Path, _Cached] = {}
        self._lock = threading.RLock()
        self._changes: OrderedDict[int, tuple[Files, Files]] = OrderedDict()  # each file before and after
        self._last_change = 0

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
                warnings.append(f"{path} can't be read ({e.strerror}). Changes in it are ignored until this is fixed.")
                return self._fallback(path)
            try:
                data = tomllib.loads(raw.decode("utf-8-sig"))
            except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
                if attempt == 0:
                    time.sleep(0.1)
                    continue
                warnings.append(f"{path} can't be read ({e}). Changes in it are ignored until this is fixed.")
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
                    warnings.append(
                        f"{path.name} wasn't loaded. Preset file names can only have lowercase letters, digits and dashes."
                    )
                    continue
                data = self._read(path, warnings)
                if data is None:
                    continue
                try:
                    preset, w = parse_preset(data, preset_id, source=source, path=str(path), role_names=set(ROLES))
                except SchemaTooNew as e:
                    warnings.append(f"{e}, so it wasn't loaded.")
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
            appearance, w = parse_appearance(data, APPEARANCE, set(ROLES))
        except SchemaTooNew as e:
            warnings.append(f"{e}, so the default settings are used.")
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
        merged = overlay(mine, without((preset.values, preset.modes), own.own_colors)) if preset else mine
        synced = bool(preset and own.sync)
        values, modes = merged if synced else mine
        full = self._full((values, modes))
        modified = not synced and full != self._full(merged if preset else ({}, {}))
        return State(own, preset, synced, modified, full[0], look_of(*full), presets, warnings)

    def _full(self, settings: Settings) -> Settings:
        """The settings with the app's defaults under them, so every one has a value."""
        return overlay(({**DEFAULTS, **self.defaults[0]}, self.defaults[1]), settings)

    def render(self, *, transparency: bool = True, state: State | None = None) -> tuple[Rendered, str, State]:
        st = state or self.state()
        out = render(st.values, st.look.modes, transparency=transparency)
        # The version also covers what the stylesheet does not show, so open pages update their settings too.
        link = (
            st.values,
            st.preset,
            st.synced,
            st.appearance.own_colors,
            st.appearance.palette,
            [(p.id, p.name, p.source) for p in st.presets.values()],
        )
        return out, _digest((out.css + repr(link)).encode()), st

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
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError as e:
                raise WriteRefused(
                    f"{path} can't be read (it isn't UTF-8 text). Fix or delete the file, then try again."
                ) from e
            if raw:
                try:
                    doc = tomlkit.parse(re.sub(r"^(#:schema .*)\.v[12]\.schema", rf"\1.v{SCHEMA_VERSION}.schema", text))
                    check_schema(doc.unwrap(), path.name, [])
                except SchemaTooNew as e:
                    raise WriteRefused(f"{e}, so it can't be changed.") from e
                except Exception as e:  # tomlkit raises several parse error types
                    raise WriteRefused(f"{path} can't be read ({e}). Fix or delete the file, then try again.") from e
            else:
                doc = tomlkit.parse(self._head(kind))
            if not isinstance(doc.get("settings", {}), dict):
                raise WriteRefused(f"The settings in {path} can't be read. Fix or delete the file, then try again.")
            if outdated(doc):
                if "settings" in doc:
                    upgrade_settings(doc["settings"])
                doc["schema"] = SCHEMA_VERSION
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
        raise WriteRefused(f"{path} is being changed by another program. Try again.")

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
        preset in sync, a change is written to the preset as well."""
        unknown = set(body) - {"settings", "palette_add", "palette_remove"}
        if unknown:
            raise ValueError(f"unknown keys {sorted(unknown)}")
        settings = _checked(body.get("settings") or {})
        with self._lock:
            self.ensure_dirs()
            self._first_write()
            st = self.state()
            if settings and st.synced and st.preset:
                shared = {k: v for k, v in settings.items() if v is not None and k not in st.appearance.own_colors}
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
        """Copy a preset's settings into the app's own, once. With `sync`, also keep the two in step from now on.
        None unlinks the app from its preset and changes no setting."""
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
            raise ValueError(f"Can't find the preset {preset_id!r}.")
        own = self._appearance([]) or Appearance()
        shared = without((preset.values, preset.modes), own.own_colors)
        _values, modes = overlay((own.values, own.modes), shared)

        def edit(doc):
            doc["preset"] = preset.id
            if sync:
                doc["sync"] = True
            else:
                doc.pop("sync", None)
            if shared[0]:
                _set_values(doc, shared[0])  # setting a color clears its per-mode values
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
                    raise ValueError("Select a preset first.")
                self._apply(st.preset.id, sync=True)
            else:
                self.absorb()
                self._patch_file(self.app_file, kind="appearance", edit=lambda doc: doc.pop("sync", None))

    def set_own_color(self, key: str, on: bool) -> None:
        """Keep one of the app's colors out of its preset, or let it follow the preset again. The
        color stays as it is, unless the app syncs: then a color that follows again is the preset's at once."""
        if key not in SEED_KEYS:
            raise ValueError(f"{key!r} isn't a color setting")
        with self._lock:
            self.ensure_dirs()
            self._first_write()
            self.absorb()
            st = self.state()
            keys = [k for k in SEED_KEYS if (on if k == key else k in st.appearance.own_colors)]

            def edit(doc):
                if keys:
                    doc["own_colors"] = keys
                else:
                    doc.pop("own_colors", None)
                if on:  # written out, so that it no longer depends on the preset or the defaults
                    _set_values(doc, {key: st.values[key]})
                    _set_modes(doc, st.look.modes)

            self._patch_file(self.app_file, kind="appearance", edit=edit)
            self.absorb()

    def reset(self) -> None:
        """Back to the preset the app has, or without one to the app's defaults."""
        with self._lock:
            self.ensure_dirs()
            st = self.state()
            if st.preset:
                self._apply(st.preset.id, sync=st.synced)
            elif self.app_file.exists():
                self._patch_file(self.app_file, kind="appearance", edit=lambda doc: doc.pop("settings", None))

    def absorb(self) -> bool:
        """While synced, copy the preset's current settings into the app's own file, so the app keeps
        its look if the preset is deleted or the sync is stopped. Returns True if the file changed.
        Called by the watcher after every change and at start; safe to call at any time."""
        with self._lock:
            st = self.state()
            if not (st.synced and st.preset):
                return False
            mine: Settings = (st.appearance.values, st.appearance.modes)
            shared = without((st.preset.values, st.preset.modes), st.appearance.own_colors)
            merged = overlay(mine, shared)
            if merged == mine:
                return False

            def edit(doc):
                _set_values(doc, shared[0])
                _set_modes(doc, merged[1])

            self._patch_file(self.app_file, kind="appearance", edit=edit)
            return True

    # Undo ----------------------------------------------------------------------------------------
    def _files(self) -> Files:
        """Every file a change can write: the app's own and the presets."""
        found: Files = {}
        for path in (self.app_file, *self.presets_dir.glob("*.toml")):
            try:
                found[path] = path.read_bytes()
            except OSError:
                continue  # not there, or not readable and so not changed here either
        return found

    def recorded(self, change: Callable[[], object]) -> int | None:
        """Make a change and return its number for `undo`; None if no file changed."""
        with self._lock:
            before = self._files()
            change()
            after = self._files()
            touched = [p for p in before.keys() | after.keys() if before.get(p) != after.get(p)]
            if not touched:
                return None
            self._last_change += 1
            self._changes[self._last_change] = (
                {p: before[p] for p in touched if p in before},
                {p: after[p] for p in touched if p in after},
            )
            while len(self._changes) > UNDO_STEPS:
                self._changes.popitem(last=False)
            return self._last_change

    def undo(self, change: int) -> None:
        """Put the files of one recorded change back as they were, unless one has changed again since."""
        with self._lock:
            if change not in self._changes:
                raise WriteRefused("This can't be undone anymore.")
            before, after = self._changes[change]
            now = self._files()
            touched = before.keys() | after.keys()
            if any(now.get(p) != after.get(p) for p in touched):
                raise WriteRefused("The settings have changed since then, so this can't be undone.")
            for path in sorted(touched):
                if path in before:
                    write_atomic(path, before[path])
                else:
                    path.unlink(missing_ok=True)
                    self._last_good.pop(path, None)
            del self._changes[change]

    # Presets -------------------------------------------------------------------------------------
    def create_preset(self, name: str, values: Values | None = None, *, select: bool = True) -> str:
        """Write a new preset and return its id. Without `values` it takes the settings the app has
        now; one that `values` leaves out has its default. With `select` the app is linked to it, not synced."""
        with self._lock:
            self.ensure_dirs()
            st = self.state()
            if values is None:
                chosen: Values = dict(st.values)
                modes = st.look.modes
            else:
                chosen, modes = {**DEFAULTS, **_checked(values, allow_none=False)}, {}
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

    def is_built_in(self, preset_id: str) -> bool:
        return (self.bundled_dir / f"{preset_id}.toml").is_file()

    def _existing(self, preset_id: str) -> Preset:
        preset = self.presets().get(preset_id)
        if preset is None:
            raise ValueError(f"Can't find the preset {preset_id!r}.")
        return preset

    def rename_preset(self, preset_id: str, name: str) -> None:
        """Change a preset's name. Its id, and so every app's link to it, stays the same."""
        if not name.strip():
            raise ValueError("Enter a name for the preset.")
        with self._lock:
            self.ensure_dirs()
            self._patch_preset(self._existing(preset_id), lambda doc: doc.__setitem__("name", name.strip()))

    def save_preset(self) -> None:
        """Write the app's settings to the preset it has, which keeps its own value of a color the app
        keeps to itself."""
        with self._lock:
            self.ensure_dirs()
            st = self.state()
            preset = st.preset
            if preset is None:
                raise ValueError("Select a preset first.")
            if not st.modified:
                return

            own = st.appearance.own_colors
            values, modes = without((st.values, st.look.modes), own)
            for mode, block in preset.modes.items():
                theirs = {k: v for k, v in block.seeds.items() if k in own}
                if theirs:
                    mine = modes.get(mode, ModeBlock())
                    modes[mode] = ModeBlock({**mine.seeds, **theirs}, mine.roles)

            def edit(doc):
                _set_values(doc, values)
                _set_modes(doc, modes)

            self._patch_preset(preset, edit)

    def reset_preset(self, preset_id: str) -> None:
        """Make a built-in preset the original again. Apps synced with it follow; others keep their look."""
        with self._lock:
            preset = self._existing(preset_id)
            if not self.is_built_in(preset_id):
                raise WriteRefused(f"{preset.name} isn't a built-in preset, so it has no default settings.")
            self._remove_preset_file(preset_id)
            self.absorb()

    def delete_preset(self, preset_id: str) -> None:
        """Delete a preset. Apps that applied or synced it keep their look and lose the link."""
        with self._lock:
            preset = self._existing(preset_id)
            if self.is_built_in(preset_id):
                raise WriteRefused(f"{preset.name} is a built-in preset and can't be deleted.")
            st = self.state()
            if st.preset and st.preset.id == preset_id:
                self.absorb()
            self._remove_preset_file(preset_id)

    def _remove_preset_file(self, preset_id: str) -> None:
        self.preset_file(preset_id).unlink(missing_ok=True)
        self._last_good.pop(self.preset_file(preset_id), None)

    def update_preset(self, preset_id: str, values: Values) -> None:
        """Set a preset's settings; None puts one back to its default.
        Apps that sync with the preset pick the change up when they next read it."""
        changes = _checked(values)
        with self._lock:
            self.ensure_dirs()
            self._patch_preset(self._existing(preset_id), lambda doc: _set_values(doc, changes))
