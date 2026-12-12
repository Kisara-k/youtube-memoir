"""The library folder: database files, original archives, backups, settings and the process lock."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from platformdirs import user_data_dir

from . import schema
from .db import Database

APP_NAME = "YouTube Memoir"
ENV_LIBRARY = "MEMOIR_LIBRARY"

DEFAULT_SETTINGS: dict[str, Any] = {
    "display_timezone": None,          # IANA name; None means the machine's zone
    "near_auto_seconds": 600,          # history record 2026-11-26-duplicate-windows
    "near_review_seconds": 7200,
    "refresh_days": 30,                # default age for "older than N days" downloads
    "daily_quota": 10000,
    "extra_tz_offsets": {},            # abbreviation -> minutes east of UTC
    "account_order": [],               # account ids in display order; others follow by id
    "account_colors": {},              # account id (string) -> series palette slot 1..8 or #rrggbb
}
# Appearance lives in theme-kit files (web/theme.py), not here; the 1.0.0 rows are migrated and dropped.


def default_library_path() -> Path:
    env = os.environ.get(ENV_LIBRARY)
    if env:
        return Path(env)
    return Path(user_data_dir(APP_NAME, appauthor=False))


class LibraryLockedError(RuntimeError):
    pass


class _ProcessLock:
    """An exclusive lock file so only one process writes a library at a time."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._fh = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(self.path, "a+b")
        try:
            if sys.platform == "win32":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            fh.close()
            raise LibraryLockedError(
                f"The library at {self.path.parent} is in use by another YouTube Memoir process") from exc
        self._fh = fh

    def release(self) -> None:
        if self._fh is None:
            return
        try:
            if sys.platform == "win32":
                import msvcrt
                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        finally:
            self._fh.close()
            self._fh = None


class Library:
    def __init__(self, root: Path | None = None, *, lock: bool = True) -> None:
        self.root = (root or default_library_path()).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.sources_dir = self.root / "sources"
        self.backups_dir = self.root / "backups"
        self.sources_dir.mkdir(exist_ok=True)
        self._lock = _ProcessLock(self.root / "library.lock")
        if lock:
            self._lock.acquire()
        self.history_path = self.root / "history.sqlite"
        self.catalog_path = self.root / "catalog.sqlite"
        self.thumbnails_path = self.root / "thumbnails.sqlite"
        self.catalog = Database(self.catalog_path, schema.CATALOG)
        self.thumbnails = Database(self.thumbnails_path, schema.THUMBNAILS, page_size=16384)
        # History readers may join current catalog values (titles, channels).
        self.history = Database(self.history_path, schema.HISTORY,
                                attach={"cat": self.catalog_path})

    def close(self) -> None:
        for db in (self.history, self.catalog, self.thumbnails):
            db.close()
        self._lock.release()

    # Settings -------------------------------------------------------------------------------
    def settings(self) -> dict[str, Any]:
        rows = self.history.read().execute("SELECT key, value FROM settings").fetchall()
        values = dict(DEFAULT_SETTINGS)
        values.update({r["key"]: json.loads(r["value"]) for r in rows if r["key"] in DEFAULT_SETTINGS})
        return values

    def setting(self, key: str) -> Any:
        return self.settings()[key]

    def update_settings(self, changes: dict[str, Any]) -> dict[str, Any]:
        unknown = set(changes) - set(DEFAULT_SETTINGS)
        if unknown:
            raise KeyError(f"Unknown settings: {', '.join(sorted(unknown))}")
        with self.history.write() as conn:
            for key, value in changes.items():
                conn.execute("INSERT INTO settings(key, value) VALUES(?, ?) "
                             "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                             (key, json.dumps(value)))
        return self.settings()

    def legacy_settings(self, keys: tuple[str, ...]) -> dict[str, Any]:
        """Stored values of retired settings keys (not in DEFAULT_SETTINGS), for one-time migrations."""
        marks = ", ".join("?" * len(keys))
        rows = self.history.read().execute(f"SELECT key, value FROM settings WHERE key IN ({marks})", keys).fetchall()
        return {r["key"]: json.loads(r["value"]) for r in rows}

    def drop_settings(self, keys: tuple[str, ...]) -> None:
        if not keys:
            return
        marks = ", ".join("?" * len(keys))
        with self.history.write() as conn:
            conn.execute(f"DELETE FROM settings WHERE key IN ({marks})", keys)

    def timezone_name(self) -> str:
        name = self.setting("display_timezone")
        if name:
            return name
        try:
            from tzlocal import get_localzone_name
            return get_localzone_name() or "UTC"
        except Exception:  # noqa: BLE001 - any failure falls back to UTC
            return "UTC"


def now() -> int:
    return int(time.time())
