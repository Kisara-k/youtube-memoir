"""Appearance endpoints over the vendored theme-kit 3 (Libraries/theme-kit README: settings, presets, apply, sync)."""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
from collections.abc import AsyncIterator
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from ..library import Library
from . import controls
from .theme_kit import system
from .theme_kit.store import Store, WriteRefused, app_config_dir
from .theme_kit.watch import versions

APP_DIR_ENV = "MEMOIR_CONFIG_DIR"
HEX = r"^#[0-9a-fA-F]{6}$"
PRESET_ID = r"^[a-z0-9][a-z0-9-]{0,62}$"
Share = Annotated[int, Field(ge=0, le=100)]
Name = Annotated[str, Field(min_length=1, max_length=60)]


class ControlsPatch(BaseModel):
    """A key left out is not changed; null links it again (fields to panels, buttons to fields)."""

    field_corners: Annotated[int, Field(ge=0, le=controls.MAX_RADIUS)] | None = None
    button_corners: Annotated[int, Field(ge=0, le=controls.MAX_RADIUS)] | None = None
    panel_border: Share | None = None
    field_border: Share | None = None
    button_border: Share | None = None
    animations: Literal[controls.SWITCH] = "system"
    transparency: Literal[controls.SWITCH] = "system"


class SettingsPatch(BaseModel):
    """The kit's settings; a key left out is not changed."""

    mode: Literal["system", "light", "dark"] | None = None
    contrast: Literal["standard", "more"] | None = None
    accent: str | None = Field(default=None, pattern=HEX)
    surface: str | None = Field(default=None, pattern=HEX)
    material: Literal["glass", "solid"] | None = None
    radius: Annotated[int, Field(ge=0, le=20)] | None = None
    outline: Literal["none", "subtle", "strong"] | None = None


class AppearancePatch(BaseModel):
    settings: SettingsPatch | None = None
    palette_add: list[str] = Field(default=[], max_length=50)
    palette_remove: list[str] = Field(default=[], max_length=50)
    controls: ControlsPatch | None = None  # this app's own settings, kept outside the kit's files
    reset_controls: bool = False

    def body(self) -> dict[str, Any]:
        for color in self.palette_add + self.palette_remove:
            if not re.match(HEX, color):
                raise HTTPException(400, f"{color!r} is not a color like #336699")
        out: dict[str, Any] = {}
        if self.settings and (changes := self.settings.model_dump(exclude_none=True)):
            out["settings"] = changes
        if self.palette_add:
            out["palette_add"] = self.palette_add
        if self.palette_remove:
            out["palette_remove"] = self.palette_remove
        return out


class ApplyBody(BaseModel):
    preset: str | None = Field(pattern=PRESET_ID)  # null: no preset
    sync: bool = False


class SyncBody(BaseModel):
    on: bool


class NameBody(BaseModel):
    name: Name


def make_store() -> Store:
    """This app's appearance is its own file; presets are in the folder every app and the preset
    editor use."""
    return Store(app_config_dir("youtube-memoir", APP_DIR_ENV))


def old_shared_root() -> Path:
    """Where theme-kit 2 kept its theme files and the appearance that apps shared."""
    override = os.environ.get("AGENTIC_THEME_DIR")
    if override:
        return Path(override)
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Agentic" / "theme"


def install(app: FastAPI, library: Library, stop: asyncio.Event) -> Store:
    store = make_store()
    legacy = library.legacy_settings(("appearance_source", "appearance_theme"))
    if legacy:  # theme-kit 1.0.0 rows; that version is no longer migrated from
        library.drop_settings(tuple(legacy))
    try:
        store.migrate_v2(old_shared_root())  # themes and a shared appearance become presets and own settings
    except (OSError, WriteRefused, ValueError):
        pass  # the app still starts; the state endpoint reports file problems

    class Versioned:
        """The kit's store with this app's control shape folded into the version, so the ETag, the
        state and the event stream agree and a control change reaches other open pages too."""

        watch_paths = staticmethod(store.watch_paths)
        absorb = staticmethod(store.absorb)

        @staticmethod
        def render(*, transparency: bool = True):
            shape, warnings = controls.load(store.app_dir)
            st, allowed = controls.glass(shape, store.state(), system=transparency)
            rendered, version, st = store.render(transparency=allowed, state=st)
            if shape.transparency == "on":
                rendered.css = controls.keep_glass(rendered.css)
            rendered.css += controls.css(shape, more_contrast=st.values["contrast"] == "more")
            rendered.warnings = rendered.warnings + warnings
            return rendered, f"{version}{controls.digest(shape)}", st, shape

    def render():
        return Versioned.render(transparency=system.transparency_enabled())

    def state() -> dict[str, Any]:
        rendered, version, st, shape = render()
        return {
            "settings": st.values,
            "preset": st.preset.id if st.preset else None,
            "synced": st.synced,
            "modified": st.modified,  # the applied preset's settings differ from the app's
            "presets": [{"id": p.id, "name": p.name, "built_in": p.source == "bundled",
                         "accent": p.values.get("accent"), "surface": p.values.get("surface")}
                        for p in sorted(st.presets.values(), key=lambda p: p.name.lower())],
            "palette": list(st.appearance.palette),
            "controls": {
                **asdict(shape),  # null: linked
                "effective": shape.effective(radius=st.values["radius"], outline=st.values["outline"]),
                "customized": shape.customized,
            },
            "transparency_available": system.transparency_enabled(),
            "warnings": st.warnings + rendered.warnings,
            "accent_moved": round(rendered.accent_moved, 3),
            "version": version,
            "paths": {"settings": str(store.app_file), "presets": str(store.presets_dir)},
        }

    def change(action) -> dict[str, Any]:
        try:
            action()
        except WriteRefused as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return state()

    @app.get("/api/theme")
    def get_appearance():
        return state()

    @app.put("/api/theme")
    def put_appearance(patch: AppearancePatch):
        def action():
            if body := patch.body():
                store.patch(body)
            if patch.reset_controls:
                controls.reset(store.app_dir)
            if patch.controls and (changes := patch.controls.model_dump(exclude_unset=True)):
                controls.patch(store.app_dir, changes)

        return change(action)

    @app.post("/api/theme/preset")
    def apply_preset(body: ApplyBody):
        """Copy a preset into this app's settings, optionally keeping the two in sync; null unlinks."""
        return change(lambda: store.apply(body.preset, sync=body.sync and body.preset is not None))

    @app.post("/api/theme/sync")
    def set_sync(body: SyncBody):
        return change(lambda: store.set_sync(body.on))

    @app.post("/api/theme/presets")
    def create_preset(body: NameBody):
        """Save the current look as a new preset and select it."""
        return change(lambda: store.create_preset(body.name))

    @app.patch("/api/theme/presets/{preset_id}")
    def rename_preset(preset_id: str, body: NameBody):
        return change(lambda: store.rename_preset(preset_id, body.name))

    @app.delete("/api/theme/presets/{preset_id}")
    def delete_preset(preset_id: str):
        return change(lambda: store.delete_preset(preset_id))

    @app.post("/api/theme/reveal")
    def reveal():
        store.ensure_dirs()
        if sys.platform == "win32":
            os.startfile(store.presets_dir)  # noqa: S606 - a folder this app owns
        else:
            subprocess.Popen(["xdg-open", str(store.presets_dir)])  # noqa: S603, S607
        return {"ok": True}

    @app.get("/api/theme.css")
    def theme_css(request: Request):
        rendered, version, _, _ = render()
        etag = f'"{version}"'
        headers = {"ETag": etag, "Cache-Control": "no-cache"}
        if request.headers.get("If-None-Match") == etag:
            return Response(status_code=304, headers=headers)
        return Response(rendered.css, media_type="text/css", headers=headers)

    @app.get("/api/theme/events", response_class=EventSourceResponse)
    async def theme_events() -> AsyncIterator[ServerSentEvent]:
        async for version in versions(Versioned, system.transparency_enabled, stop):
            yield ServerSentEvent(raw_data=version, event="version")

    return store
