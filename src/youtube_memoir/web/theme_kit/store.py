"""Theme and appearance files on disk (DESIGN D1, D8 to D10, R8).

Layout:
- shared root (`AGENTIC_THEME_DIR`, default `%APPDATA%\\Agentic\\theme`): `themes\\*.toml`,
  `appearance.toml`, `schema\\*.json`
- app folder (passed in by the app): `appearance.toml` with `follow`
- bundled themes and schemas ship inside this package

Readers never raise. Writers patch only the keys they change (tomlkit keeps comments, unknown keys
and formatting) and refuse files they cannot safely patch.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import tomlkit

from .model import (
    DEFAULT_THEME_ID,
    OVERRIDE_KEYS,
    SCHEMA_VERSION,
    THEME_ID,
    Appearance,
    SchemaTooNew,
    Seeds,
    Theme,
    apply_overrides,
    check_schema,
    parse_appearance,
    parse_theme,
    style_value,
)
from .render import Rendered, render
from .resolve import ROLES

PACKAGE = Path(__file__).parent
BUNDLED_THEMES = PACKAGE / "themes"
BUNDLED_SCHEMAS = PACKAGE / "schema"
APPEARANCE = "appearance.toml"


class WriteRefused(Exception):
    """The target file cannot be patched safely (does not parse, newer schema, or keeps changing)."""


def shared_root() -> Path:
    override = os.environ.get("AGENTIC_THEME_DIR")
    if override:
        return Path(override)
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Agentic" / "theme"


def app_config_dir(app: str, override_env: str | None = None) -> Path:
    """An app's Roaming config folder, overridable for tests by `override_env`."""
    if override_env and os.environ.get(override_env):
        return Path(os.environ[override_env])
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / app


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48].strip("-")
    return slug or "theme"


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


# Store -------------------------------------------------------------------------------------------
@dataclass
class State:
    follow: str
    appearance: Appearance
    active_file: Path
    theme: Theme  # effective: overrides applied
    base_theme: Theme  # as defined by its file
    themes: dict[str, Theme]
    warnings: list[str] = field(default_factory=list)


@dataclass
class _Cached:
    digest: str
    data: dict[str, Any]


class Store:
    def __init__(
        self,
        app_dir: Path,
        shared_dir: Path | None = None,
        *,
        default_follow: str = "shared",
        bundled_dir: Path = BUNDLED_THEMES,
    ):
        self.app_dir = Path(app_dir)
        self.shared_dir = Path(shared_dir) if shared_dir else shared_root()
        self.bundled_dir = bundled_dir
        self.default_follow = default_follow
        self._last_good: dict[Path, _Cached] = {}
        self._lock = threading.Lock()

    # Locations -----------------------------------------------------------------------------------
    @property
    def themes_dir(self) -> Path:
        return self.shared_dir / "themes"

    @property
    def app_file(self) -> Path:
        return self.app_dir / APPEARANCE

    @property
    def shared_file(self) -> Path:
        return self.shared_dir / APPEARANCE

    def watch_paths(self) -> list[Path]:
        self.ensure_dirs()
        return [self.shared_dir, self.themes_dir, self.app_dir]

    def ensure_dirs(self) -> None:
        for d in (self.shared_dir, self.themes_dir, self.app_dir):
            d.mkdir(parents=True, exist_ok=True)
        schema_dir = self.shared_dir / "schema"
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

    def themes(self, warnings: list[str] | None = None) -> dict[str, Theme]:
        warnings = warnings if warnings is not None else []
        found: dict[str, Theme] = {}
        for source, folder in (("bundled", self.bundled_dir), ("user", self.themes_dir)):
            if not folder.is_dir():
                continue
            for path in sorted(folder.glob("*.toml")):
                theme_id = path.stem.lower()
                if not THEME_ID.match(theme_id):
                    warnings.append(f"{path.name}: file name must be lowercase letters, digits and dashes; skipped")
                    continue
                data = self._read(path, warnings)
                if data is None:
                    continue
                try:
                    theme, w = parse_theme(data, theme_id, source=source, path=str(path), role_names=set(ROLES))
                except SchemaTooNew as e:
                    warnings.append(f"{e}; skipped")
                    continue
                warnings.extend(w)
                if theme:
                    found[theme_id] = theme  # a user file shadows a bundled one with the same id
        return found

    def _appearance(self, path: Path, *, app_file: bool, warnings: list[str]) -> Appearance:
        data = self._read(path, warnings)
        if not data:
            return Appearance()
        try:
            appearance, w = parse_appearance(data, path.name if not app_file else f"app {path.name}", app_file=app_file)
        except SchemaTooNew as e:
            warnings.append(f"{e}; using defaults (this app will not change that file)")
            return Appearance()
        warnings.extend(w)
        return appearance

    def follow(self, warnings: list[str] | None = None) -> str:
        own = self._appearance(self.app_file, app_file=True, warnings=warnings if warnings is not None else [])
        return own.follow or self.default_follow

    def state(self) -> State:
        warnings: list[str] = []
        themes = self.themes(warnings)
        own = self._appearance(self.app_file, app_file=True, warnings=warnings)
        follow = own.follow or self.default_follow
        if follow == "shared":
            active_file = self.shared_file
            appearance = replace(self._appearance(self.shared_file, app_file=False, warnings=warnings), follow=follow)
        else:
            active_file, appearance = self.app_file, replace(own, follow=follow)
        base = themes.get(appearance.theme)
        if base is None:
            if appearance.theme != DEFAULT_THEME_ID or not themes:
                warnings.append(f"theme {appearance.theme!r} not found; using {DEFAULT_THEME_ID}")
            base = (
                themes.get(DEFAULT_THEME_ID)
                or next(iter(themes.values()), None)
                or Theme(DEFAULT_THEME_ID, "Default", Seeds())
            )
        theme = apply_overrides(base, appearance.overrides.get(base.id, {}))
        return State(follow, appearance, active_file, theme, base, themes, warnings)

    def render(self, *, transparency: bool = True, state: State | None = None) -> tuple[Rendered, str, State]:
        st = state or self.state()
        out = render(st.theme, mode=st.appearance.mode, contrast=st.appearance.contrast, transparency=transparency)
        return out, _digest(out.css.encode()), st

    def preview(self, patch: dict[str, Any], *, transparency: bool = True) -> Rendered:
        """Render an unsaved patch over the current state (DESIGN D12)."""
        st = self.state()
        appearance = st.appearance
        theme_id = patch.get("theme") if patch.get("theme") in st.themes else appearance.theme
        base = st.themes.get(theme_id, st.base_theme)
        overrides = dict(appearance.overrides.get(base.id, {}))
        for key, value in (patch.get("overrides") or {}).get(base.id, {}).items():
            if value is None:
                overrides.pop(key, None)
            elif key in OVERRIDE_KEYS and style_value(key, value, key, []) is not None:
                overrides[key] = value
        mode = patch.get("mode", appearance.mode)
        contrast = patch.get("contrast", appearance.contrast)
        return render(apply_overrides(base, overrides), mode=mode, contrast=contrast, transparency=transparency)

    # Writing -------------------------------------------------------------------------------------
    def _patch_file(self, path: Path, *, app_file: bool, edit) -> None:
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
                schema_ref = (
                    "./schema/appearance.v1.schema.json"
                    if not app_file
                    else (self.shared_dir / "schema" / "appearance.v1.schema.json").as_uri()
                )
                # tomlkit.comment() writes "# :schema"; Taplo needs "#:schema" exactly.
                doc = tomlkit.parse(f"#:schema {schema_ref}\nschema = {SCHEMA_VERSION}\n")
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

    def patch(self, body: dict[str, Any]) -> None:
        """Apply {follow?, theme?, mode?, contrast?, palette_add?, palette_remove?, overrides?}.
        Values are validated by the caller's schema (the API model); this re-checks types."""
        with self._lock:
            self.ensure_dirs()
            if "follow" in body:
                if body["follow"] not in ("shared", "app"):
                    raise ValueError("follow must be shared or app")
                self._patch_file(self.app_file, app_file=True, edit=lambda d: d.__setitem__("follow", body["follow"]))
            rest = {k: v for k, v in body.items() if k != "follow"}
            if not rest:
                return
            target_app = self.follow() == "app"
            path = self.app_file if target_app else self.shared_file

            def edit(doc):
                for key in ("theme", "mode", "contrast"):
                    if key in rest:
                        doc[key] = rest[key]
                if "palette_add" in rest or "palette_remove" in rest:
                    current = [str(c).lower() for c in doc.get("palette", [])]
                    for color in rest.get("palette_add", []):
                        if color.lower() not in current:
                            current.append(color.lower())
                    current = [c for c in current if c not in {x.lower() for x in rest.get("palette_remove", [])}]
                    arr = tomlkit.array()
                    arr.extend(current)
                    doc["palette"] = arr
                for theme_id, values in (rest.get("overrides") or {}).items():
                    if not THEME_ID.match(theme_id):
                        raise ValueError(f"bad theme id {theme_id!r}")
                    if "overrides" not in doc:
                        doc["overrides"] = tomlkit.table(is_super_table=True)
                    tables = doc["overrides"]
                    if theme_id not in tables:
                        tables[theme_id] = tomlkit.table()
                    table = tables[theme_id]
                    for key, value in values.items():
                        if key not in OVERRIDE_KEYS:
                            raise ValueError(f"unknown override {key!r}")
                        if value is None:
                            table.pop(key, None)
                        else:
                            table[key] = value
                    if not table:
                        del tables[theme_id]
                if "overrides" in doc and not doc["overrides"]:
                    del doc["overrides"]

            self._patch_file(path, app_file=target_app, edit=edit)

    def save_as(self, name: str) -> str:
        """Write the effective theme as a new user theme file and select it. Returns the new id."""
        with self._lock:
            st = self.state()
            base_id = slugify(name)
            theme_id, n = base_id, 2
            while theme_id in st.themes or (self.themes_dir / f"{theme_id}.toml").exists():
                theme_id, n = f"{base_id}-{n}", n + 1
            t = st.theme
            doc = tomlkit.parse(f"#:schema ../schema/theme.v1.schema.json\nschema = {SCHEMA_VERSION}\n")
            doc["name"] = name.strip() or theme_id
            doc["description"] = f"Based on {st.base_theme.name}."
            doc["seeds"] = {"accent": t.seeds.accent, "surface": t.seeds.surface}
            doc["style"] = {"material": t.style.material, "radius": t.style.radius, "outline": t.style.outline}
            for mode, block in t.modes.items():
                table = tomlkit.table()
                if block.seeds:
                    table["seeds"] = dict(block.seeds)
                if block.roles:
                    table["roles"] = dict(block.roles)
                if block.seeds or block.roles:
                    doc[mode] = table
            self.ensure_dirs()
            path = self.themes_dir / f"{theme_id}.toml"
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)  # never overwrite
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                f.write(tomlkit.dumps(doc))
        self.patch({"theme": theme_id})
        return theme_id

    # Migration from theme-kit 1.0.0 ---------------------------------------------------------------
    def migrate_v1(self, *, source: str | None, theme: dict[str, Any] | None, old_shared_json: Path | None) -> bool:
        """Create the app file from 1.0.0 settings, once (returns False if the app file exists)."""
        if self.app_file.exists():
            return False
        self.ensure_dirs()
        if old_shared_json and old_shared_json.exists() and not self.shared_file.exists():
            try:
                old = json.loads(old_shared_json.read_text(encoding="utf-8"))
                self._write_v1(self.shared_file, None, old if isinstance(old, dict) else {}, app_file=False)
            except (OSError, ValueError):
                pass
            os.replace(old_shared_json, old_shared_json.with_name(old_shared_json.name + ".migrated"))
        follow = "shared" if source == "shared" else "app"
        self._write_v1(self.app_file, follow, theme or {}, app_file=True)
        return True

    def _write_v1(self, path: Path, follow: str | None, old: dict[str, Any], *, app_file: bool) -> None:
        # 1.0.0 stored every value; keep only those that differ from the theme they now override, so an
        # untouched 1.0.0 setup migrates to no overrides (and the theme's own light-mode accent applies).
        base = self.themes().get(DEFAULT_THEME_ID)
        defaults = {**vars(base.seeds), **vars(base.style)} if base else {}
        overrides: dict[str, Any] = {}
        for old_key, new_key in (
            ("accent", "accent"),
            ("surface", "surface"),
            ("material", "material"),
            ("radius", "radius"),
            ("border", "outline"),
        ):
            value = style_value(new_key, old[old_key], new_key, []) if old_key in old else None
            if value is not None and value != defaults.get(new_key):
                overrides[new_key] = value
        body: dict[str, Any] = {}
        if old.get("mode") in ("system", "light", "dark"):
            body["mode"] = old["mode"]
        if overrides:
            body["overrides"] = {DEFAULT_THEME_ID: overrides}

        def edit(doc):
            if follow:
                doc["follow"] = follow
            if "mode" in body:
                doc["mode"] = body["mode"]
            if overrides:
                doc["overrides"] = tomlkit.table(is_super_table=True)
                doc["overrides"][DEFAULT_THEME_ID] = overrides

        self._patch_file(path, app_file=app_file, edit=edit)
