"""HTTP API and static frontend. Routes validate input and delegate; no SQL here."""

from __future__ import annotations

import re
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import apikey, downloads, net, rules
from ..backup import backup
from ..catalog.refresh import channel_versions, check_key, quota_used, video_versions
from ..catalog.youtube import YouTubeClient
from ..history import insights, lists
from ..history.accounts import decide_pair, move_import, rename_account, set_timezone
from ..history.importer import ImportError_, inspect_archive, pending_list_reads
from ..jobs import JobBusy, Jobs
from ..library import Library, now
from ..media import images
from . import theme_kit

FRONTEND_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"
Kind = Literal["details", "images"]
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class LabelBody(BaseModel):
    label: str = Field(min_length=1, max_length=80)


class MoveBody(BaseModel):
    account_id: int


class StageItem(BaseModel):
    id: str
    label: str | None = None
    account_id: int | None = None


class ImportBody(BaseModel):
    items: list[StageItem]


class PathBody(BaseModel):
    path: str


class DecisionBody(BaseModel):
    account_id: int
    kind: str
    item_key: str
    time_a: int
    time_b: int
    decision: Literal["merge", "keep"] | None


class PinBody(BaseModel):
    entity_type: Literal["video", "channel"]
    entity_id: str = Field(min_length=1, max_length=64)
    pinned: bool


class KeyBody(BaseModel):
    key: str = Field(min_length=10, max_length=200)


class JobBody(BaseModel):
    kind: Literal["rebuild", "lists"]
    params: dict[str, Any] = {}


class StartBody(BaseModel):
    selection: dict[str, Any]
    save: bool = True


class BackupBody(BaseModel):
    include_thumbnails: bool = False


class ThemeBody(BaseModel):
    source: Literal["local", "shared"]
    theme: dict[str, Any]


def theme_state(library: Library) -> dict[str, Any]:
    """Appearance as theme-kit sees it: where it comes from, the effective theme and both candidates."""
    settings = library.settings()
    local = settings["appearance_theme"] and theme_kit.parse_theme(settings["appearance_theme"])
    shared = theme_kit.read_shared()
    source = settings["appearance_source"] if settings["appearance_source"] in ("local", "shared") else "local"
    effective = (shared if source == "shared" else None) or local or theme_kit.parse_theme({})
    return {"source": source, "theme": effective, "local": local or None, "shared": shared,
            "shared_path": str(theme_kit.shared_path())}


def _filters(accounts: str | None, start: str | None, end: str | None, platform: str,
             ads: bool, q: str | None) -> insights.Filters:
    # "none" is an explicit empty selection (every account deselected); absent means every account.
    none = accounts == "none"
    try:
        ids = [int(x) for x in accounts.split(",") if x.strip()] if accounts and not none else []
    except ValueError as exc:
        raise HTTPException(400, "accounts must be account ids separated by commas, or none") from exc
    if platform not in insights.PLATFORMS:
        raise HTTPException(400, "platform must be all, youtube or music")
    return insights.Filters(ids, start or None, end or None, platform, ads, (q or "").strip() or None,
                            no_accounts=none)


def _check_display_settings(body: dict[str, Any]) -> None:
    order = body.get("account_order")
    if order is not None and not (isinstance(order, list) and all(type(x) is int for x in order)):
        raise HTTPException(400, "account_order must be a list of account ids")
    if "account_colors" in body:
        colors = body["account_colors"]
        if not isinstance(colors, dict) or not all(
            key.isascii() and key.isdigit() and _valid_account_color(value) for key, value in colors.items()
        ):
            raise HTTPException(400, "Account colors must be palette slots 1 to 8 or hex colors such as #336699.")


def _valid_account_color(value: Any) -> bool:
    if type(value) is int:
        return 1 <= value <= 8
    return isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) is not None


def create_app(library: Library, *, allowed_hosts: list[str] | None = None) -> FastAPI:
    jobs = Jobs(library)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        jobs.stop()

    app = FastAPI(title="YouTube Memoir", docs_url=None, redoc_url=None, openapi_url=None,
                  lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware,
                       allowed_hosts=allowed_hosts or ["127.0.0.1", "localhost"])
    staged: dict[str, dict] = {}
    staging_dir = library.root / "staging"
    staging_dir.mkdir(exist_ok=True)
    app.state.library, app.state.jobs = library, jobs

    @app.middleware("http")
    async def require_app_header(request: Request, call_next):
        if request.method not in SAFE_METHODS and request.headers.get("X-Memoir") != "1":
            return JSONResponse({"detail": "Missing X-Memoir header"}, status_code=403)
        return await call_next(request)

    @app.exception_handler(ImportError_)
    async def import_error(_request: Request, exc: ImportError_):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(rules.RuleError)
    async def rule_error(_request: Request, exc: rules.RuleError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(JobBusy)
    async def job_busy(_request: Request, exc: JobBusy):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    def hconn():
        return library.history.read()

    F = dict(accounts=Query(None), start=Query(None), end=Query(None), platform=Query("all"),
             ads=Query(False), q=Query(None))

    # Status and settings ----------------------------------------------------------------------
    @app.get("/api/status")
    def status():
        conn = hconn()
        return {"library": str(library.root), "timezone": library.timezone_name(),
                "api_key": apikey.key_source(), "quota_used": quota_used(library),
                "daily_quota": library.setting("daily_quota"),
                "bounds": insights.date_bounds(conn),
                "accounts": conn.execute("SELECT count(*) FROM accounts").fetchone()[0],
                "pending_pairs": conn.execute("SELECT count(*) FROM near_pairs WHERE status = 'pending'").fetchone()[0],
                "lists_pending": len(pending_list_reads(library)),
                "media": images.stats(library)}

    @app.get("/api/settings")
    def get_settings():
        return {**library.settings(), "effective_timezone": library.timezone_name(),
                "api_key": apikey.key_source()}

    @app.patch("/api/settings")
    def patch_settings(body: dict[str, Any]):
        body = dict(body)
        _check_display_settings(body)
        if "display_timezone" in body:
            set_timezone(library, body.pop("display_timezone"))
        try:
            library.update_settings(body)
        except KeyError as exc:
            raise HTTPException(400, str(exc)) from exc
        return get_settings()

    @app.get("/api/theme")
    def get_theme():
        return theme_state(library)

    @app.put("/api/theme")
    def put_theme(body: ThemeBody):
        if body.source == "shared":
            theme_kit.write_shared(body.theme)
            library.update_settings({"appearance_source": "shared"})
        else:
            library.update_settings({"appearance_source": "local",
                                     "appearance_theme": theme_kit.parse_theme(body.theme)})
        return theme_state(library)

    @app.put("/api/settings/api-key")
    def put_key(body: KeyBody):
        try:
            apikey.set_api_key(body.key)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"api_key": apikey.key_source()}

    @app.delete("/api/settings/api-key")
    def delete_key():
        apikey.clear_api_key()
        return {"api_key": apikey.key_source()}

    @app.post("/api/settings/api-key/test")
    def test_key():
        key = apikey.get_api_key()
        if not key:
            return {"ok": False, "message": "No key is set"}
        client = YouTubeClient(key, net.client())
        try:
            return check_key(library, client)
        finally:
            client.close()

    # Accounts and imports ---------------------------------------------------------------------
    @app.get("/api/accounts")
    def get_accounts():
        return insights.accounts(hconn())

    @app.patch("/api/accounts/{account_id}")
    def patch_account(account_id: int, body: LabelBody):
        rename_account(library, account_id, body.label)
        return insights.accounts(hconn())

    @app.get("/api/imports")
    def get_imports():
        return insights.imports(hconn())

    @app.post("/api/imports/{import_id}/move")
    def post_move(import_id: int, body: MoveBody):
        move_import(library, import_id, body.account_id)
        return insights.imports(hconn())

    @app.post("/api/imports/{import_id}/reparse")
    def post_reparse(import_id: int):
        return {"job_id": jobs.submit("reparse", {"import_id": import_id})}

    def _stage(path: Path, name: str, owned: bool) -> dict:
        token = uuid.uuid4().hex
        try:
            info = inspect_archive(library, path, name)
        except ImportError_:
            if owned:
                path.unlink(missing_ok=True)
            raise
        staged[token] = {"path": str(path), "name": name, "owned": owned}
        return {"id": token, **info}

    @app.post("/api/import/upload")
    def upload(files: list[UploadFile] = File(...)):
        out = []
        for f in files:
            name = Path(f.filename or "archive.zip").name
            dest = staging_dir / f"{uuid.uuid4().hex}.zip"
            with open(dest, "wb") as fh:
                shutil.copyfileobj(f.file, fh)
            out.append(_stage(dest, name, owned=True))
        return out

    @app.post("/api/import/path")
    def stage_path(body: PathBody):
        path = Path(body.path.strip().strip('"'))
        if not path.exists():
            raise HTTPException(400, f"Not found: {path}")
        return [_stage(path, path.name, owned=False)]

    @app.post("/api/import")
    def start_import(body: ImportBody):
        job_ids = []
        for item in body.items:
            st = staged.pop(item.id, None)
            if st is None:
                raise HTTPException(400, "This archive is no longer staged; add it again")
            job_ids.append(jobs.submit("import", {
                "paths": [st["path"]], "names": [st["name"]], "label": item.label,
                "account_id": item.account_id, "delete_after": st["owned"]}))
        return {"job_ids": job_ids}

    # Insights --------------------------------------------------------------------------------
    @app.get("/api/bounds")
    def bounds():
        return insights.date_bounds(hconn())

    @app.get("/api/overview")
    def get_overview(accounts: str | None = F["accounts"], start: str | None = F["start"],
                     end: str | None = F["end"], platform: str = F["platform"], ads: bool = F["ads"]):
        return insights.overview(hconn(), _filters(accounts, start, end, platform, ads, None))

    @app.get("/api/timeline")
    def get_timeline(kind: Literal["watch", "search"] = "watch",
                     granularity: Literal["day", "week", "month", "year"] = "month",
                     accounts: str | None = F["accounts"], start: str | None = F["start"],
                     end: str | None = F["end"], platform: str = F["platform"], ads: bool = F["ads"]):
        return insights.timeline(hconn(), _filters(accounts, start, end, platform, ads, None), kind, granularity)

    @app.get("/api/heatmap")
    def get_heatmap(kind: Literal["watch", "search"] = "watch", accounts: str | None = F["accounts"],
                    start: str | None = F["start"], end: str | None = F["end"],
                    platform: str = F["platform"], ads: bool = F["ads"]):
        return insights.heatmap(hconn(), _filters(accounts, start, end, platform, ads, None), kind)

    def _thumbs(rows: list[dict]) -> None:
        cur = images.current_images(library, "video", [r["video_id"] for r in rows])
        for r in rows:
            r["archived"] = cur.get(r["video_id"], {})

    def _avatars(rows: list[dict]) -> None:
        cur = images.current_images(library, "channel", [r["channel_id"] for r in rows])
        for r in rows:
            r["archived"] = cur.get(r["channel_id"], {})

    @app.get("/api/videos")
    def get_videos(sort: str = "watches", desc: bool = True, page: int = Query(1, ge=1),
                   page_size: int = Query(50, ge=1, le=200), accounts: str | None = F["accounts"],
                   start: str | None = F["start"], end: str | None = F["end"],
                   platform: str = F["platform"], ads: bool = F["ads"], q: str | None = F["q"],
                   min_watches: int = Query(1, ge=1, le=2**53 - 1)):
        data = insights.videos(hconn(), _filters(accounts, start, end, platform, ads, q), sort, desc, page, page_size,
                               min_watches=min_watches)
        _thumbs(data["rows"])
        return data

    @app.get("/api/videos/{video_id}")
    def get_video(video_id: str, accounts: str | None = F["accounts"], start: str | None = F["start"],
                  end: str | None = F["end"], platform: str = F["platform"], ads: bool = F["ads"]):
        conn = hconn()
        data = insights.video_detail(conn, video_id, _filters(accounts, start, end, platform, ads, None))
        if data is None:
            if not lists.known_video(conn, video_id):
                raise HTTPException(404, "Video not found in your history or lists")
            data = insights.unwatched_video_detail(conn, video_id)
        data["lists"] = lists.for_video(conn, video_id)
        data["meta"] = lists.video_meta(conn, [video_id])[video_id]
        data["catalog"] = video_versions(library, video_id)
        data["images"] = images.image_history(library, "video", video_id)
        data["archived"] = images.current_images(library, "video", [video_id]).get(video_id, {})
        return data

    @app.get("/api/channels")
    def get_channels(sort: str = "watches", desc: bool = True, page: int = Query(1, ge=1),
                     page_size: int = Query(50, ge=1, le=200), accounts: str | None = F["accounts"],
                     start: str | None = F["start"], end: str | None = F["end"],
                     platform: str = F["platform"], ads: bool = F["ads"], q: str | None = F["q"]):
        conn = hconn()
        data = insights.channels(conn, _filters(accounts, start, end, platform, ads, q), sort, desc, page, page_size)
        _avatars(data["rows"])
        subscribed = lists.subscribed_channels(conn, [r["channel_id"] for r in data["rows"]])
        for r in data["rows"]:
            r["subscribed"] = r["channel_id"] in subscribed
        return data

    # Other Takeout lists ---------------------------------------------------------------------
    def _list_filters(accounts: str | None, start: str | None, end: str | None, q: str | None):
        return _filters(accounts, start, end, "all", False, q)

    @app.get("/api/lists/summary")
    def get_lists_summary(accounts: str | None = F["accounts"]):
        return lists.lists_summary(hconn(), _list_filters(accounts, None, None, None))

    @app.get("/api/playlists")
    def get_playlists(sort: str = "updated", desc: bool = True, page: int = Query(1, ge=1),
                      page_size: int = Query(200, ge=1, le=500), accounts: str | None = F["accounts"],
                      q: str | None = F["q"]):
        data = lists.playlists(hconn(), _list_filters(accounts, None, None, q), sort, desc, page, page_size)
        cur = images.current_images(library, "video", [r["cover_video_id"] for r in data["rows"]
                                                       if r["cover_video_id"]])
        for r in data["rows"]:
            r["archived"] = cur.get(r["cover_video_id"], {})
        return data

    @app.get("/api/playlist-videos")
    def get_playlist_union(ids: str | None = None, sort: str = "added", desc: bool = True,
                           page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=500),
                           accounts: str | None = F["accounts"], q: str | None = F["q"],
                           min_playlists: int = Query(1, ge=1, le=1000)):
        chosen = [x for x in (ids or "").split(",") if x] or None
        data = lists.playlist_union(hconn(), _list_filters(accounts, None, None, q), chosen, sort, desc, page,
                                    page_size, min_playlists)
        _thumbs(data["rows"])
        return data

    @app.get("/api/playlists/{playlist_id}")
    def get_playlist(playlist_id: str):
        found = lists.playlist(hconn(), playlist_id)
        if found is None:
            raise HTTPException(404, "Playlist not found")
        return {"playlist": found}

    @app.get("/api/playlists/{playlist_id}/videos")
    def get_playlist_videos(playlist_id: str, sort: str = "position", desc: bool = False,
                            page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=500),
                            q: str | None = F["q"]):
        data = lists.playlist_videos(hconn(), playlist_id, sort, desc, page, page_size, (q or "").strip() or None)
        _thumbs(data["rows"])
        return data

    @app.get("/api/subscriptions")
    def get_subscriptions(sort: str = "watches", desc: bool = True, page: int = Query(1, ge=1),
                          page_size: int = Query(100, ge=1, le=500), accounts: str | None = F["accounts"],
                          start: str | None = F["start"], end: str | None = F["end"], q: str | None = F["q"],
                          only: Literal["all", "watched", "unwatched"] = "all"):
        data = lists.subscriptions(hconn(), _list_filters(accounts, start, end, q), sort, desc, page, page_size,
                                   None if only == "all" else only)
        _avatars(data["rows"])
        return data

    @app.get("/api/comments")
    def get_comments(kind: Literal["comment", "live_chat"] = "comment", sort: str = "time", desc: bool = True,
                     page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=500),
                     accounts: str | None = F["accounts"], start: str | None = F["start"],
                     end: str | None = F["end"], q: str | None = F["q"]):
        data = lists.messages(hconn(), _list_filters(accounts, start, end, q), kind, library.timezone_name(),
                              page, page_size, desc, sort)
        _thumbs(data["rows"])
        return data

    @app.get("/api/saved")
    def get_saved(kind: Literal["clip", "music", "upload"] = "clip", sort: str = "time", desc: bool = True,
                  page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=500),
                  accounts: str | None = F["accounts"], q: str | None = F["q"]):
        data = lists.saved(hconn(), _list_filters(accounts, None, None, q), kind, sort, desc, page, page_size)
        _thumbs(data["rows"])
        return data

    @app.get("/api/channels/{channel_id}")
    def get_channel(channel_id: str, accounts: str | None = F["accounts"], start: str | None = F["start"],
                    end: str | None = F["end"], platform: str = F["platform"], ads: bool = F["ads"]):
        conn = hconn()
        data = insights.channel_detail(conn, channel_id, _filters(accounts, start, end, platform, ads, None))
        subscribed = lists.subscribed_by(conn, channel_id)
        if data is None:
            if not subscribed:
                raise HTTPException(404, "Channel not found in your history or subscriptions")
            data = insights.unwatched_channel_detail(conn, channel_id)
        data["subscribed_by"] = subscribed
        data["subscription_name"] = lists.subscription_name(conn, channel_id)
        _thumbs(data["videos"])
        data["catalog"] = channel_versions(library, channel_id)
        data["images"] = images.image_history(library, "channel", channel_id)
        data["archived"] = images.current_images(library, "channel", [channel_id]).get(channel_id, {})
        return data

    @app.get("/api/searches")
    def get_searches(sort: str = "count", desc: bool = True, page: int = Query(1, ge=1),
                     page_size: int = Query(50, ge=1, le=200), accounts: str | None = F["accounts"],
                     start: str | None = F["start"], end: str | None = F["end"],
                     platform: str = F["platform"], ads: bool = F["ads"], q: str | None = F["q"]):
        return insights.search_terms(hconn(), _filters(accounts, start, end, platform, ads, q), sort, desc, page, page_size)

    @app.get("/api/activity")
    def get_activity(kind: Literal["watch", "search", "post", "visit", "other"] = "search",
                     page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=500),
                     accounts: str | None = F["accounts"], start: str | None = F["start"],
                     end: str | None = F["end"], platform: str = F["platform"], ads: bool = F["ads"],
                     q: str | None = F["q"]):
        return insights.activity_list(hconn(), _filters(accounts, start, end, platform, ads, q), kind, page, page_size)

    # Near duplicates and pins ----------------------------------------------------------------
    @app.get("/api/near-pairs")
    def get_pairs(status: str | None = None):
        return insights.near_pairs(hconn(), status)

    @app.post("/api/near-pairs/decide")
    def post_decision(body: DecisionBody):
        decide_pair(library, body.account_id, body.kind, body.item_key, body.time_a, body.time_b, body.decision)
        return insights.near_pairs(hconn())

    @app.post("/api/pins")
    def post_pin(body: PinBody):
        with library.history.write() as conn:
            if body.pinned:
                conn.execute("INSERT OR IGNORE INTO pins(entity_type, entity_id, created_at) VALUES(?,?,?)",
                             (body.entity_type, body.entity_id, now()))
            else:
                conn.execute("DELETE FROM pins WHERE entity_type = ? AND entity_id = ?",
                             (body.entity_type, body.entity_id))
        return {"pinned": body.pinned}

    # Downloads (started by hand only) --------------------------------------------------------
    @app.get("/api/downloads/{kind}")
    def get_download(kind: Kind):
        return {"selection": downloads.get_selection(library, kind), "defaults": downloads.defaults(library)[kind]}

    @app.put("/api/downloads/{kind}")
    def put_download(kind: Kind, body: dict[str, Any]):
        return {"selection": downloads.save_selection(library, kind, body)}

    @app.post("/api/downloads/{kind}/plan")
    def plan_download(kind: Kind, body: dict[str, Any]):
        return downloads.plan(library, kind, body)

    @app.post("/api/downloads/{kind}/start")
    def start_download(kind: Kind, body: StartBody):
        if body.save:
            selection = downloads.save_selection(library, kind, body.selection)
        else:                                   # one-off, such as a single video's page
            selection = downloads.validate(kind, body.selection)
        if kind == "details" and not apikey.get_api_key():
            raise HTTPException(400, "Add a YouTube Data API key in Settings to download details")
        return {"job_id": jobs.submit(kind, {"selection": selection})}

    # Jobs ------------------------------------------------------------------------------------
    @app.get("/api/jobs")
    def get_jobs(kinds: str | None = None, limit: int = Query(30, ge=1, le=200)):
        return jobs.list(limit, [k for k in kinds.split(",") if k] if kinds else None)

    @app.post("/api/jobs")
    def post_job(body: JobBody):
        return {"job_id": jobs.submit(body.kind, body.params)}

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: int):
        jobs.cancel(job_id)
        return {"ok": True}

    @app.get("/api/blobs/{sha256}")
    def get_blob(sha256: str):
        if len(sha256) != 64:
            raise HTTPException(404)
        found = images.blob(library, sha256)
        if found is None:
            raise HTTPException(404)
        data, mime = found
        return Response(data, media_type=mime, headers={"Cache-Control": "public, max-age=31536000, immutable"})

    @app.post("/api/backup")
    def post_backup(body: BackupBody):
        return backup(library, body.include_thumbnails)

    # Frontend --------------------------------------------------------------------------------
    if FRONTEND_DIST.is_dir():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                raise HTTPException(404)
            candidate = (FRONTEND_DIST / path).resolve()
            if path and candidate.is_file() and FRONTEND_DIST in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST / "index.html")

    return app
