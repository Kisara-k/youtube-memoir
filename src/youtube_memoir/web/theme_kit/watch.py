"""Version stream for change notification (DESIGN D11).

`versions()` yields the current stylesheet version at once, then again whenever a watched file
change produces a different stylesheet. The version is a hash of the rendered CSS, so an edit that
changes nothing visible (a comment) sends nothing.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable

from watchfiles import awatch

from .store import Store

log = logging.getLogger(__name__)


async def versions(
    store: Store, transparency: Callable[[], bool], stop: asyncio.Event | None = None, debounce_ms: int = 150
) -> AsyncIterator[str]:
    noisy = logging.getLogger("watchfiles")
    if noisy.level == logging.NOTSET:  # it reports every saved setting at INFO; an app may still choose a level
        noisy.setLevel(logging.WARNING)

    def current() -> str:
        try:
            store.absorb()  # keep the app's own file level with a synced preset
        except Exception:  # a file that cannot be patched must not stop notifications
            log.warning("could not copy the synced preset into the app's file", exc_info=True)
        return store.render(transparency=transparency())[1]

    last = await asyncio.to_thread(current)
    yield last
    while stop is None or not stop.is_set():
        try:
            async for _changes in awatch(*store.watch_paths(), debounce=debounce_ms, stop_event=stop, recursive=False):
                version = await asyncio.to_thread(current)
                if version != last:
                    last = version
                    yield version
            return  # stop_event set
        except Exception:  # a watched folder vanished or the watcher failed: recreate and restart
            log.exception("theme watcher failed; restarting")
            await asyncio.sleep(1)
