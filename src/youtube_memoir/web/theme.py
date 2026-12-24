"""Appearance: the vendored theme-kit (Libraries/theme-kit README) with this app's store and routes."""

from __future__ import annotations

import asyncio
import tomllib
from pathlib import Path

from fastapi import FastAPI

from .theme_kit.app import MANIFEST, open_store
from .theme_kit.model import CHOICES, NUMBERS
from .theme_kit.routes import install as install_routes
from .theme_kit.store import Store, WriteRefused

APP_DIR_ENV = "MEMOIR_CONFIG_DIR"
PROJECT = Path(__file__).resolve().parents[3]


def install(app: FastAPI, stop: asyncio.Event) -> Store:
    store = open_store(PROJECT / MANIFEST, APP_DIR_ENV)
    try:
        adopt_controls(store)
    except (OSError, WriteRefused, ValueError):
        pass  # the app still starts; the state reports file problems
    install_routes(app, store, stop)
    return store


def adopt_controls(store: Store) -> None:
    """Corners, borders, animations and transparency were in this app's own `controls.toml` before
    theme-kit 4 had them. Move them over once and keep the old file under another name."""
    old = store.app_dir / "controls.toml"
    try:
        data = tomllib.loads(old.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return
    known = {key: value for key, value in data.items() if key in NUMBERS or key in CHOICES}
    if known:
        store.patch({"settings": known})
    old.replace(old.with_name("controls.v2.toml"))
