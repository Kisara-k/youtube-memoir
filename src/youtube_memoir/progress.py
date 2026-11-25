"""Progress of a long job: phases with done and total, counters and the item being worked on.

The base class only keeps the state in memory (tests, scripts); the job worker subclasses it to
persist snapshots for the web interface.
"""

from __future__ import annotations

import time
from typing import Any


class Progress:
    def __init__(self) -> None:
        self.phases: list[dict[str, Any]] = []
        self.counts: dict[str, int] = {}
        self.current: str | None = None
        self.note: str | None = None

    # Updates ---------------------------------------------------------------------------------
    def phase(self, key: str, label: str, total: int) -> None:
        """Start the next phase. Earlier phases keep their final counts."""
        self.phases.append({"key": key, "label": label, "done": 0, "total": total, "started_at": time.time()})
        self.current = None
        self.flush(force=True)

    def advance(self, n: int = 1, current: str | None = None) -> None:
        if self.phases:
            p = self.phases[-1]
            p["done"] = min(p["total"], p["done"] + n)
        if current is not None:
            self.current = current
        self.flush()

    def count(self, **deltas: int) -> None:
        for k, v in deltas.items():
            self.counts[k] = self.counts.get(k, 0) + v

    def say(self, note: str | None) -> None:
        self.note = note
        self.flush(force=True)

    # Reading ---------------------------------------------------------------------------------
    @property
    def done(self) -> int:
        return sum(p["done"] for p in self.phases)

    @property
    def total(self) -> int:
        return sum(p["total"] for p in self.phases)

    def message(self) -> str:
        if self.note:
            return self.note
        if not self.phases:
            return "Starting"
        p = self.phases[-1]
        return f"{p['label']}: {p['done']:,} of {p['total']:,}"

    def snapshot(self) -> dict[str, Any]:
        return {"phases": [dict(p) for p in self.phases], "counts": dict(self.counts),
                "current": self.current, "note": self.note}

    def flush(self, force: bool = False) -> None:
        """Persist the state; the base class keeps it in memory only."""
