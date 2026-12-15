"""Appearance endpoints over the vendored theme-kit (Libraries/theme-kit, DESIGN "youtube-memoir integration")."""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
from collections.abc import AsyncIterator
from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from ..library import Library
from . import controls
from .theme_kit import system
from .theme_kit.model import OVERRIDE_KEYS
from .theme_kit.store import Store, WriteRefused, app_config_dir, shared_root
from .theme_kit.watch import versions

APP_DIR_ENV = "MEMOIR_CONFIG_DIR"
HEX = r"^#[0-9a-fA-F]{6}$"
Share = Annotated[int, Field(ge=0, le=100)]


class ControlsPatch(BaseModel):
    corners: Annotated[int, Field(ge=0, le=controls.MAX_RADIUS)] | None = None
    panel_border: Share | None = None
    field_border: Share | None = None
    button_border: Share | None = None


class ThemePatch(BaseModel):
    theme: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")
    mode: Literal["system", "light", "dark"] | None = None
    contrast: Literal["standard", "more"] | None = None
    palette_add: list[str] = Field(default=[], max_length=50)
    palette_remove: list[str] = Field(default=[], max_length=50)
    overrides: dict[str, dict[str, Any]] = {}
    controls: ControlsPatch | None = None  # this app's corners and borders, kept outside the kit's files
    reset_controls: bool = False  # back to following the theme

    def body(self) -> dict[str, Any]:
        out = self.model_dump(exclude_none=True, exclude_defaults=True, exclude={"controls", "reset_controls"})
        for color in self.palette_add + self.palette_remove:
            if not _is_hex(color):
                raise HTTPException(400, f"{color!r} is not a color like #336699")
        for theme_id, values in self.overrides.items():
            unknown = set(values) - set(OVERRIDE_KEYS)
            if unknown:
                raise HTTPException(400, f"Unknown override for {theme_id}: {', '.join(sorted(unknown))}")
        return out


class SaveAsBody(BaseModel):
    name: str = Field(min_length=1, max_length=60)


def _is_hex(value: str) -> bool:
    return bool(re.match(HEX, value))


def make_store() -> Store:
    """This app's appearance is its own file. The kit's shared folder is used for theme files only."""
    return Store(app_config_dir("youtube-memoir", APP_DIR_ENV), shared_root(), default_follow="app")


def own_appearance(store: Store) -> bool:
    """Make the appearance this app's own (history: 2026-12-15-no-shared-appearance).

    Until then the app followed an appearance shared between apps unless its file said otherwise.
    Where it did, the shared values are copied into the app's file once, so the look does not
    change, and the file is marked `follow = "app"`. The shared file is left as it is. Runs at
    every start, which also undoes a hand-edited `follow = "shared"`. Returns True if it wrote.
    """
    if Store(store.app_dir, store.shared_dir, default_follow="").follow() == "app":
        return False  # the file already says so itself
    body: dict[str, Any] = {"follow": "app"}
    if store.shared_file.exists():  # no "app" in the file meant following the shared one
        shared = Store(store.app_dir, store.shared_dir, default_follow="shared").state().appearance
        overrides = {theme_id: {key: values.get(key) for key in OVERRIDE_KEYS}
                     for theme_id, values in shared.overrides.items()}
        overrides.setdefault(shared.theme, dict.fromkeys(OVERRIDE_KEYS))  # no stale ones for the active theme
        body |= {"theme": shared.theme, "mode": shared.mode, "contrast": shared.contrast,
                 "palette_add": list(shared.palette), "overrides": overrides}
    store.patch(body)
    return True


def migrate_from_v1(store: Store, library: Library) -> None:
    """theme-kit 1.0.0 kept the appearance in the library settings and a shared current.json."""
    legacy = library.legacy_settings(("appearance_source", "appearance_theme"))
    old_json = store.shared_dir / "current.json"
    if store.app_file.exists() or (not legacy and not old_json.exists()):
        if legacy:
            library.drop_settings(tuple(legacy))
        return
    theme = legacy.get("appearance_theme")
    store.migrate_v1(source=legacy.get("appearance_source"), theme=theme if isinstance(theme, dict) else None,
                     old_shared_json=old_json)
    library.drop_settings(tuple(legacy))


def install(app: FastAPI, library: Library, stop: asyncio.Event) -> Store:
    store = make_store()
    try:
        migrate_from_v1(store, library)
    except (OSError, WriteRefused):
        pass  # the app still starts with defaults; the state endpoint reports file problems
    try:
        own_appearance(store)
    except (OSError, WriteRefused, ValueError):
        pass  # likewise; a file this app cannot write stays as it is

    class Versioned:
        """The kit's store with this app's control shape folded into the version, so the ETag, the
        state and the event stream agree and a control change reaches other open pages too."""

        watch_paths = staticmethod(store.watch_paths)

        @staticmethod
        def render(*, transparency: bool = True):
            rendered, version, st = store.render(transparency=transparency)
            shape, warnings = controls.load(store.app_dir)
            more = st.appearance.contrast == "more"
            rendered.css += controls.css(shape, more_contrast=more)
            rendered.warnings = rendered.warnings + warnings
            return rendered, f"{version}{controls.digest(shape)}", st, shape

    def render():
        return Versioned.render(transparency=system.transparency_enabled())

    def state() -> dict[str, Any]:
        rendered, version, st, shape = render()
        return {
            "controls": {
                **asdict(shape),
                # What an unset value follows, so Settings can show it.
                "defaults": {"corners": round(st.theme.style.radius * 0.625),
                             "panel_border": controls.OUTLINE_SHARE[st.theme.style.outline]},
                "customized": shape != controls.Controls(),
            },
            "transparency_available": system.transparency_enabled(),
            "theme": st.theme.id,
            "mode": st.appearance.mode,
            "contrast": st.appearance.contrast,
            "palette": list(st.appearance.palette),
            "overrides": st.appearance.overrides.get(st.theme.id, {}),
            "effective": {"accent": st.theme.seeds.accent, "surface": st.theme.seeds.surface,
                          "material": st.theme.style.material, "radius": st.theme.style.radius,
                          "outline": st.theme.style.outline},
            "themes": [{"id": t.id, "name": t.name, "description": t.description, "source": t.source,
                        "accent": t.seeds.accent, "surface": t.seeds.surface, "material": t.style.material}
                       for t in sorted(st.themes.values(), key=lambda t: t.name.lower())],
            "warnings": st.warnings + rendered.warnings,
            "accent_moved": round(rendered.accent_moved, 3),
            "version": version,
            "paths": {"active": str(st.active_file), "themes": str(store.themes_dir)},
        }

    @app.get("/api/theme")
    def get_theme():
        return state()

    @app.put("/api/theme")
    def put_theme(patch: ThemePatch):
        try:
            if body := patch.body():
                store.patch(body)
            if patch.reset_controls:
                controls.reset(store.app_dir)
            if patch.controls and (changes := patch.controls.model_dump(exclude_none=True)):
                controls.patch(store.app_dir, changes)
        except WriteRefused as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return state()

    @app.post("/api/theme/save-as")
    def save_as(body: SaveAsBody):
        try:
            store.save_as(body.name)
        except WriteRefused as exc:
            raise HTTPException(409, str(exc)) from exc
        return state()

    @app.post("/api/theme/reveal")
    def reveal():
        store.ensure_dirs()
        if sys.platform == "win32":
            os.startfile(store.themes_dir)  # noqa: S606 - a folder this app owns
        else:
            subprocess.Popen(["xdg-open", str(store.themes_dir)])  # noqa: S603, S607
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
