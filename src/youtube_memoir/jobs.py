"""A single background worker: imports, detail refreshes and image archiving, plus the scheduler."""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
import traceback
from pathlib import Path
from typing import Any

from . import apikey, net, rules
from .catalog.refresh import refresh
from .catalog.youtube import ApiError, YouTubeClient
from .history.importer import ImportError_, import_archive, rebuild_all, reparse_import
from .library import Library, now
from .media.images import Fetcher, RetryLater, archive_channel, archive_video, due_owners

log = logging.getLogger(__name__)
KINDS = ("import", "refresh", "archive_images", "rebuild", "reparse")
SCHEDULE_SECONDS = 3600


class JobCancelled(Exception):
    pass


def _n(count: int, word: str) -> str:
    return f"{count:,} {word}{'' if count == 1 else 's'}"


def summarize(kind: str, result: dict | None) -> str | None:
    """A one-line outcome for the jobs list."""
    if not isinstance(result, dict):
        return None
    if kind == "archive_images":
        return (f"{_n(result.get('videos', 0), 'video')} and {_n(result.get('channels', 0), 'channel')} checked: "
                f"{_n(result.get('new', 0), 'new image')}, {result.get('same', 0):,} unchanged, "
                f"{result.get('gone', 0):,} removed from YouTube")
    if kind == "refresh":
        return (f"{_n(result.get('videos', 0), 'video')} and {_n(result.get('channels', 0), 'channel')} fetched; "
                f"{result.get('videos_missing', 0):,} videos no longer available")
    if kind == "reparse":
        return f"Re-read: {_n(result.get('events', 0), 'event')}, {result.get('auto_merged', 0):,} merged automatically"
    if kind == "rebuild":
        accounts = result.get("accounts", {})
        return f"Rebuilt {_n(len(accounts), 'account')}"
    return None


class Jobs:
    def __init__(self, library: Library, *, start_scheduler: bool = True) -> None:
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
        self._stop = threading.Event()
        self._scheduler = None
        if start_scheduler:
            self._scheduler = threading.Thread(target=self._schedule, name="memoir-scheduler", daemon=True)
            self._scheduler.start()

    # Public API ------------------------------------------------------------------------------
    def submit(self, kind: str, params: dict[str, Any]) -> int:
        if kind not in KINDS:
            raise ValueError(f"Unknown job kind {kind}")
        with self.library.history.write() as conn:
            cur = conn.execute("INSERT INTO jobs(kind, params, state, created_at) VALUES(?,?, 'queued', ?)",
                               (kind, json.dumps(params), now()))
            job_id = cur.lastrowid
        self._queue.put(job_id)
        return job_id

    def cancel(self, job_id: int) -> None:
        with self._lock:
            self._cancel.add(job_id)

    def list(self, limit: int = 30) -> list[dict]:
        rows = self.library.history.read().execute(
            "SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["params"] = json.loads(d["params"])
            d["result"] = json.loads(d["result"]) if d["result"] else None
            out.append(d)
        return out

    def active(self, kind: str) -> bool:
        return self.library.history.read().execute(
            "SELECT 1 FROM jobs WHERE kind = ? AND state IN ('queued', 'running') LIMIT 1", (kind,)).fetchone() is not None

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
        self._stop.set()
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
            last = [0.0]

            def progress(done: int, total: int, message: str, _id=job_id, _last=last) -> None:
                if time.time() - _last[0] > 0.5 or done == total:
                    _last[0] = time.time()
                    self._update(_id, done=done, total=total, message=message)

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
                self._update(job_id, state=state, finished_at=now(), result=json.dumps(result),
                             message=message or state.capitalize())
            except (ImportError_, ApiError, RetryLater, ValueError) as exc:
                self._update(job_id, state="failed", finished_at=now(), message=str(exc))
            except Exception as exc:  # noqa: BLE001 - keep the worker alive, record the failure
                log.error("Job %s failed:\n%s", job_id, traceback.format_exc())
                self._update(job_id, state="failed", finished_at=now(),
                             message=f"Unexpected error: {exc.__class__.__name__}: {exc}")

    def _execute(self, kind: str, params: dict, progress, cancelled) -> dict:
        lib = self.library
        if kind == "import":
            paths = [Path(p) for p in params["paths"]]
            names = params.get("names") or [p.name for p in paths]
            results = []
            for i, (path, name) in enumerate(zip(paths, names, strict=True)):
                progress(i, len(paths), f"Importing {name}")
                try:
                    r = import_archive(lib, path, label=params.get("label"),
                                       account_id=params.get("account_id"), display_name=name)
                    results.append(r.__dict__)
                except ImportError_ as exc:
                    results.append({"status": "failed", "message": str(exc)})
                finally:
                    if params.get("delete_after"):
                        path.unlink(missing_ok=True)
            progress(len(paths), len(paths), "Import finished")
            if any(r["status"] == "imported" for r in results):
                self._after_import()
            failed = [r for r in results if r["status"] == "failed"]
            return {"results": results,
                    "message": "; ".join(r["message"] for r in results) if results else "Nothing to import",
                    **({"stopped": failed[0]["message"]} if failed and len(failed) == len(results) else {})}
        if kind == "rebuild":
            return {"accounts": rebuild_all(lib)}
        if kind == "reparse":
            return reparse_import(lib, int(params["import_id"]))
        if kind == "refresh":
            key = apikey.get_api_key()
            if not key:
                raise ValueError("Add a YouTube Data API key in Settings to fetch details")
            client = YouTubeClient(key, net.client())
            try:
                result = refresh(lib, client, older_than_days=params.get("older_than_days"),
                                 video_ids=params.get("video_ids"), channel_ids=params.get("channel_ids"),
                                 only_unavailable=bool(params.get("only_unavailable")),
                                 progress=progress, cancelled=cancelled)
            finally:
                client.close()
            if params.get("then_archive", True) and not result.get("stopped"):
                self.submit("archive_images", {})
            return result
        if kind == "archive_images":
            return self._archive_images(params, progress, cancelled)
        raise ValueError(f"Unknown job kind {kind}")

    def _archive_images(self, params: dict, progress, cancelled) -> dict:
        lib = self.library
        if not lib.setting("thumbnails_enabled"):
            return {"message": "Image archiving is turned off in Settings"}
        videos, channels = rules.select(lib.history.read(), rules.get_rules(lib))
        if params.get("video_ids") is not None or params.get("channel_ids") is not None:
            videos = params.get("video_ids") or []
            channels = params.get("channel_ids") or []
            days = 0.0
        else:
            days = float(params.get("older_than_days", lib.setting("refresh_days")))
        due_v = due_owners(lib, "video", videos, days)
        due_c = due_owners(lib, "channel", channels, days)
        total = len(due_v) + len(due_c)
        result = {"videos": 0, "channels": 0, "new": 0, "same": 0, "gone": 0, "missing": 0, "stopped": None}
        client = net.client()
        fetcher = Fetcher(client)
        try:
            for i, owner in enumerate(due_v + due_c):
                if cancelled():
                    result["stopped"] = "cancelled"
                    break
                is_video = i < len(due_v)
                outcome = archive_video(lib, fetcher, owner) if is_video else archive_channel(lib, fetcher, owner)
                result["videos" if is_video else "channels"] += 1
                for k, v in outcome.items():
                    result[k] += v
                progress(i + 1, total, f"Images for {i + 1:,} of {total:,}")
        except RetryLater as exc:
            result["stopped"] = str(exc)
        finally:
            client.close()
        return result

    def _after_import(self) -> None:
        if apikey.get_api_key() and self.library.setting("auto_refresh") and not self.active("refresh"):
            self.submit("refresh", {})

    # Scheduler -------------------------------------------------------------------------------
    def _schedule(self) -> None:
        while not self._stop.wait(5 if not hasattr(self, "_scheduled_once") else SCHEDULE_SECONDS):
            self._scheduled_once = True
            try:
                if not self.library.setting("auto_refresh"):
                    continue
                if apikey.get_api_key() and not self.active("refresh"):
                    from .catalog.refresh import estimate
                    est = estimate(self.library, self.library.setting("refresh_days"))
                    if est["videos"] or est["channels"]:
                        self.submit("refresh", {})
                        continue
                if (self.library.setting("thumbnails_enabled") and not self.active("archive_images")
                        and not self.active("refresh")):
                    videos, channels = rules.select(self.library.history.read(), rules.get_rules(self.library))
                    days = self.library.setting("refresh_days")
                    if due_owners(self.library, "video", videos, days) or due_owners(
                            self.library, "channel", channels, days):
                        self.submit("archive_images", {})
            except Exception:  # noqa: BLE001 - the scheduler must never die
                log.exception("Scheduler check failed")
