"""The operations a settings page needs, the same in every language and over every transport.

`handle(store, op, args)` runs one and returns the new state as JSON-ready data. The browser side
(web/appearance.ts) sends the same `op` and `args` over HTTP, a Tauri command or a pipe, and
rust/theme_kit/src/service.rs is the same function in Rust; vectors/service.v1.json holds both to it.
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Any

from . import system
from .model import effective, setting_value
from .store import Store


def state(store: Store) -> dict[str, Any]:
    available = system.transparency_enabled()
    rendered, version, st = store.render(transparency=available)
    return {
        "settings": st.values,
        "effective": effective(st.values),  # corners and borders with their links followed
        "preset": st.preset.id if st.preset else None,
        "synced": st.synced,
        "own_colors": list(st.appearance.own_colors),
        "modified": st.modified,
        "presets": [
            {
                "id": p.id,
                "name": p.name,
                "built_in": store.is_built_in(p.id),
                "edited": p.source == "user" and store.is_built_in(p.id),
                "accent": p.values.get("accent"),
                "surface": p.values.get("surface"),
            }
            for p in sorted(st.presets.values(), key=lambda p: (p.name.lower(), p.id))
        ],
        "palette": list(st.appearance.palette),
        "transparency_available": available,
        "zoom_available": store.zoom,
        "warnings": st.warnings + rendered.warnings,
        "version": version,
        "paths": {"settings": str(store.app_file), "presets": str(store.presets_dir)},
    }


def css(store: Store) -> dict[str, str]:
    rendered, version, _ = store.render(transparency=system.transparency_enabled())
    return {"css": rendered.css, "version": version}


def _colors(values: Any) -> list[str]:
    if not isinstance(values, list) or any(setting_value("accent", c, "", []) is None for c in values):
        raise ValueError("expected colors like #336699")
    return values


def _text(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > 63:
        raise ValueError(f"{key} must be 1 to 63 characters")
    return value


def handle(store: Store, op: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Raises ValueError for a bad request and store.WriteRefused when a file cannot be changed. After a
    change, `undo` in the answer is its number for the `undo` operation, or None if nothing changed."""
    args = {} if args is None else args
    if not isinstance(args, dict):
        raise ValueError("args must be an object")  # noqa: TRY004 - every bad request is a ValueError
    if op == "css":
        return css(store)
    if op == "undo":  # the number a change was answered with
        change = args.get("change")
        if not isinstance(change, int) or isinstance(change, bool):
            raise ValueError("change must be a number")
        store.undo(change)
    elif op == "reveal":
        store.ensure_dirs()
        if sys.platform == "win32":
            os.startfile(store.presets_dir)
        else:
            subprocess.Popen(["xdg-open", str(store.presets_dir)])
    elif op != "state":
        undo = store.recorded(lambda: _change(store, op, args))
        return {**state(store), "undo": undo}
    return state(store)


def _change(store: Store, op: str, args: dict[str, Any]) -> None:
    if op == "patch":
        body: dict[str, Any] = {}
        if args.get("settings"):
            if not isinstance(args["settings"], dict):
                raise ValueError("settings must be an object")
            body["settings"] = args["settings"]
        for key in ("palette_add", "palette_remove"):
            if args.get(key):
                body[key] = _colors(args[key])
        if body:
            store.patch(body)
    elif op == "apply":  # preset null: no preset
        preset = None if args.get("preset") is None else _text(args, "preset")
        store.apply(preset, sync=args.get("sync") is True and preset is not None)
    elif op == "sync":
        store.set_sync(args.get("on") is True)
    elif op == "own_color":
        store.set_own_color(_text(args, "setting"), args.get("on") is True)
    elif op == "reset":
        store.reset()
    elif op == "create_preset":
        store.create_preset(_text(args, "name"))
    elif op == "rename_preset":
        store.rename_preset(_text(args, "preset"), _text(args, "name"))
    elif op == "save_preset":
        store.save_preset()
    elif op == "reset_preset":
        store.reset_preset(_text(args, "preset"))
    elif op == "delete_preset":
        store.delete_preset(_text(args, "preset"))
    else:
        raise ValueError(f"unknown operation {op!r}")
