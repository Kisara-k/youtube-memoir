"""An app's `theme-kit.json`: its id and first look, in one file at the project's root.

    {"app": "engram", "defaults": {"accent": "#7aa2f7", "light": {"seeds": {"accent": "#3b5bdb"}}}}

`app` names the settings folder, `%APPDATA%\\<app>`. `defaults` is a `[settings]` table; without it
the app starts with the default preset. `"zoom": true` says that the app zooms its own windows, so
the panel offers it; a web app leaves that to the browser. The app reads the file, and so does Atlas, which finds the
apps to show by it and so sees the same settings the app does.
"""

from __future__ import annotations

import json
from pathlib import Path

from .store import Store, app_config_dir

MANIFEST = "theme-kit.json"


def open_store(manifest: Path, override_env: str | None = None) -> Store:
    data = json.loads(Path(manifest).read_text(encoding="utf-8"))
    return Store(
        app_config_dir(data["app"], override_env), defaults=data.get("defaults"), zoom=data.get("zoom") is True
    )
