"""A single background worker for imports, rebuilds and downloads. Nothing is scheduled: every job
is started by the user, and downloads report their progress for the web interface."""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
import traceback
from pathlib import Path
from typing import Any

from . import downloads
from .catalog.youtube import ApiError
from .history.importer import ImportError_, import_archive, read_pending_lists, rebuild_all, reparse_import
from .library import Library, now
from .media.images import RetryLater
from .progress import Progress

log = logging.getLogger(__name__)
KINDS = ("import", "details", "images", "rebuild", "reparse", "lists")
FLUSH_SECONDS = 0.4


class JobBusy(RuntimeError):
    pass


def _n(count: int, word: str) -> str:
    return f"{count:,} {word}{'' if count == 1 else 's'}"


def summarize(kind: str, result: dict | None) -> str | None:
    """A one-line outcome for the jobs list."""
    if not isinstance(result, dict):
        return None
    if kind in ("images", "archive_images"):
        return (f"{_n(result.get('videos', 0), 'video')} and {_n(result.get('channels', 0), 'channel')} checked: "
                f"{_n(result.get('new', 0), 'new image')}, {result.get('same', 0):,} unchanged, "
                f"{result.get('gone', 0):,} removed from YouTube")
    if kind in ("details", "refresh"):
        changed = result.get("videos_changed", 0) + result.get("channels_changed", 0)
        return (f"{_n(result.get('videos', 0), 'video')} and {_n(result.get('channels', 0), 'channel')} downloaded "
                f"({_n(result.get('units', 0), 'quota unit')}); {changed:,} changed, "
                f"{result.get('videos_missing', 0):,} videos no longer available")
    if kind == "reparse":
        return f"Re-read: {_n(result.get('events', 0), 'event')}, {result.get('auto_merged', 0):,} merged automatically"
    if kind == "rebuild":
        return f"Rebuilt {_n(len(result.get('accounts', {})), 'account')}"
    if kind == "lists":
        return result.get("message")
    return None


class JobProgress(Progress):
    """Progress that writes throttled snapshots to the job's row."""

    def __init__(self, jobs: Jobs, job_id: int) -> None:
        super().__init__()
        self._jobs, self._id, self._last = jobs, job_id, 0.0

    def flush(self, force: bool = False) -> None:
        t = time.monotonic()
        if not force and t - self._last < FLUSH_SECONDS:
            return
        self._last = t
        self._jobs._update(self._id, done=self.done, total=self.total, message=self.message(),
                           progress=json.dumps(self.snapshot()))


class Jobs:
    def __init__(self, library: Library) -> None:
        self.library = library
        self._queue: queue.Queue[int | None] = queue.Queue()
        self._cancel: set[int] = set()
        self._lock = threading.Lock()
        with library.history.write() as conn:
            conn.execute("UPDATE jobs SET state = 'failed', finished_at = ?, message = "
                         "'Interrupted when the application stopped' WHERE state IN ('running', 'queued')",
                         (now(),))
        self._worker = threading.Thread(target=self._run, name="memoir-worker", daemon=True)
        self._worker.start()

    # Public API ------------------------------------------------------------------------------
    def submit(self, kind: str, params: dict[str, Any]) -> int:
        if kind not in KINDS:
            raise ValueError(f"Unknown job kind {kind}")
        with self.library.history.write() as conn:
            if kind in downloads.KINDS and conn.execute(
                    "SELECT 1 FROM jobs WHERE kind = ? AND state IN ('queued', 'running')", (kind,)).fetchone():
                raise JobBusy("This download is already running; stop it or wait for it to finish")
            cur = conn.execute("INSERT INTO jobs(kind, params, state, created_at) VALUES(?,?, 'queued', ?)",
                               (kind, json.dumps(params), now()))
            job_id = cur.lastrowid
        self._queue.put(job_id)
        return job_id

    def cancel(self, job_id: int) -> None:
        with self._lock:
            self._cancel.add(job_id)
        # A queued job is cancelled at once; a running one stops at its next item.
        with self.library.history.write() as conn:
            conn.execute("UPDATE jobs SET state = 'cancelled', finished_at = ?, message = 'Cancelled before it started' "
                         "WHERE id = ? AND state = 'queued'", (now(), job_id))

    def list(self, limit: int = 30, kinds: list[str] | None = None) -> list[dict]:
        sql, params = "SELECT * FROM jobs", []
        if kinds:
            sql += f" WHERE kind IN ({','.join('?' * len(kinds))})"
            params.extend(kinds)
        rows = self.library.history.read().execute(sql + " ORDER BY id DESC LIMIT ?", (*params, limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            for k in ("params", "result", "progress"):
                d[k] = json.loads(d[k]) if d[k] else None
            out.append(d)
        return out

    def wait_idle(self, timeout: float = 60) -> None:
        """Block until no job is queued or running (tests and the CLI)."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            busy = self.library.history.read().execute(
                "SELECT 1 FROM jobs WHERE state IN ('queued', 'running') LIMIT 1").fetchone()
            if not busy:
                return
            time.sleep(0.05)
        raise TimeoutError("jobs still running")

    def stop(self) -> None:
        self._queue.put(None)

    # Worker ----------------------------------------------------------------------------------
    def _update(self, job_id: int, **fields: Any) -> None:
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self.library.history.write() as conn:
            conn.execute(f"UPDATE jobs SET {cols} WHERE id = ?", (*fields.values(), job_id))

    def _run(self) -> None:
        while True:
            job_id = self._queue.get()
            if job_id is None:
                return
            row = self.library.history.read().execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None or row["state"] != "queued":
                continue
            self._update(job_id, state="running", started_at=now())
            progress = JobProgress(self, job_id)

            def cancelled(_id=job_id) -> bool:
                with self._lock:
                    return _id in self._cancel

            try:
                result = self._execute(row["kind"], json.loads(row["params"]), progress, cancelled)
                state = "cancelled" if cancelled() else "done"
                message = result.pop("message", None) if isinstance(result, dict) else None
                message = message or summarize(row["kind"], result)
                if isinstance(result, dict) and result.get("stopped") and result["stopped"] != "cancelled":
                    state, message = "stopped", result["stopped"]
                progress.note = None
                self._update(job_id, state=state, finished_at=now(), result=json.dumps(result),
                             message=message or state.capitalize(), done=progress.done, total=progress.total,
                             progress=json.dumps(progress.snapshot()))
            except (ImportError_, ApiError, RetryLater, ValueError) as exc:
                self._update(job_id, state="failed", finished_at=now(), message=str(exc),
                             progress=json.dumps(progress.snapshot()))
            except Exception as exc:  # noqa: BLE001 - keep the worker alive, record the failure
                log.error("Job %s failed:\n%s", job_id, traceback.format_exc())
                self._update(job_id, state="failed", finished_at=now(),
                             message=f"Unexpected error: {exc.__class__.__name__}: {exc}")

    def _execute(self, kind: str, params: dict, progress: Progress, cancelled) -> dict:
        lib = self.library
        if kind == "import":
            paths = [Path(p) for p in params["paths"]]
            names = params.get("names") or [p.name for p in paths]
            progress.phase("import", "Archives", len(paths))
            results = []
            for path, name in zip(paths, names, strict=True):
                progress.advance(0, current=name)
                try:
                    r = import_archive(lib, path, label=params.get("label"),
                                       account_id=params.get("account_id"), display_name=name)
                    results.append(r.__dict__)
                except ImportError_ as exc:
                    results.append({"status": "failed", "message": str(exc)})
                finally:
                    if params.get("delete_after"):
                        path.unlink(missing_ok=True)
                progress.advance(1)
            failed = [r for r in results if r["status"] == "failed"]
            return {"results": results,
                    "message": "; ".join(r["message"] for r in results) if results else "Nothing to import",
                    **({"stopped": failed[0]["message"]} if failed and len(failed) == len(results) else {})}
        if kind == "rebuild":
            return {"accounts": rebuild_all(lib)}
        if kind == "lists":
            return read_pending_lists(lib, progress, cancelled)
        if kind == "reparse":
            return reparse_import(lib, int(params["import_id"]))
        if kind == "details":
            return downloads.run_details(lib, params["selection"], progress, cancelled)
        if kind == "images":
            return downloads.run_images(lib, params["selection"], progress, cancelled)
        raise ValueError(f"Unknown job kind {kind}")
