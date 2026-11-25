"""SQLite connections: WAL mode, one writer lock per database file, simple migrations."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(path: Path) -> threading.Lock:
    key = str(path.resolve()).lower()
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


def connect(path: Path, *, attach: dict[str, Path] | None = None) -> sqlite3.Connection:
    """Open a connection with the settings every connection in this application uses."""
    conn = sqlite3.connect(path, timeout=30, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    for alias, other in (attach or {}).items():
        conn.execute("ATTACH DATABASE ? AS " + alias, (str(other),))
    return conn


class Database:
    """A database file with a writer lock. Reads use short-lived connections; writes are serialized."""

    def __init__(self, path: Path, migrations: Sequence[str],
                 attach: dict[str, Path] | None = None, page_size: int | None = None) -> None:
        self.path = path
        self.attach = attach or {}
        self._lock = _lock_for(path)
        self._local = threading.local()
        fresh = not path.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = connect(path)
        try:
            if fresh and page_size:
                conn.execute("PRAGMA journal_mode=DELETE")
                conn.execute(f"PRAGMA page_size={int(page_size)}")
                conn.execute("VACUUM")
                conn.execute("PRAGMA journal_mode=WAL")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            for number, script in enumerate(migrations, 1):
                if number > version:
                    conn.executescript("BEGIN;" + script + f";PRAGMA user_version={number};COMMIT;")
        finally:
            conn.close()

    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = connect(self.path, attach=self.attach)
            self._local.conn = conn
        return conn

    def read(self) -> sqlite3.Connection:
        """A per-thread connection for reads (WAL readers never block the writer)."""
        return self._conn()

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """Run one write transaction while holding this file's writer lock."""
        with self._lock:
            conn = self._conn()
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    def close(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None
