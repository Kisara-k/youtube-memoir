"""Run network-bound work items with a few in flight; results are handled on the calling thread."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Any


def run[T](items: Iterable[T], work: Callable[[T], Any], workers: int, cancelled: Callable[[], bool],
        done: Callable[[T, Any], None], stop_on: tuple[type[BaseException], ...] = ()) -> str | None:
    """Call ``work`` for each item with up to ``workers`` in flight and ``done(item, result)`` for each
    result, in completion order, on this thread (progress and counters need no locks).

    Returns None when every item ran, "cancelled" when ``cancelled()`` turned true, or the message of
    the first ``stop_on`` exception. Items in flight when stopping still finish and are reported.
    Any other exception is raised once the items in flight have finished."""
    queue = iter(items)
    stopped: str | None = None
    error: BaseException | None = None
    with ThreadPoolExecutor(max(1, workers), thread_name_prefix="memoir-net") as pool:
        pending: dict[Future, T] = {}

        def fill() -> None:
            nonlocal stopped
            while stopped is None and error is None and len(pending) < max(1, workers):
                item = next(queue, _END)
                if item is _END:
                    return
                if cancelled():
                    stopped = "cancelled"
                    return
                pending[pool.submit(work, item)] = item

        fill()
        while pending:
            finished, _ = wait(pending, return_when=FIRST_COMPLETED)
            for fut in finished:
                item = pending.pop(fut)
                try:
                    value = fut.result()
                except stop_on as exc:
                    stopped = stopped or str(exc)
                    continue
                except BaseException as exc:  # noqa: BLE001 - re-raised after the pool drains
                    error = error or exc
                    continue
                done(item, value)
            fill()
    if error is not None:
        raise error
    return stopped


_END: Any = object()
