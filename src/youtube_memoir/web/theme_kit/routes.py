"""The service over HTTP, for FastAPI apps (needs fastapi with `fastapi.sse`; nothing else in the kit does).

GET /api/theme            the state
POST /api/theme           {"op": ..., "args": {...}}, see service.py
GET /api/theme.css        the stylesheet, with an ETag
GET /api/theme/events     a `version` event now and after each change
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel

from . import service, system
from .store import Store, WriteRefused
from .watch import versions


class Call(BaseModel):
    op: str
    args: dict[str, Any] = {}


def install(app: FastAPI, store: Store, stop: asyncio.Event | None = None) -> None:
    @app.get("/api/theme")
    def theme_state():
        return service.state(store)

    @app.post("/api/theme")
    def theme_call(call: Call):
        try:
            return service.handle(store, call.op, call.args)
        except WriteRefused as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/theme.css")
    def theme_css(request: Request):
        out = service.css(store)
        etag = f'"{out["version"]}"'
        headers = {"ETag": etag, "Cache-Control": "no-cache"}
        if request.headers.get("If-None-Match") == etag:
            return Response(status_code=304, headers=headers)
        return Response(out["css"], media_type="text/css", headers=headers)

    @app.get("/api/theme/events", response_class=EventSourceResponse)
    async def theme_events() -> AsyncIterator[ServerSentEvent]:
        async for version in versions(store, system.transparency_enabled, stop):
            yield ServerSentEvent(raw_data=version, event="version")
