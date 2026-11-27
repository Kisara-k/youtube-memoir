"""Derive canonical events for an account from active observations and merge decisions."""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from ..takeout.records import WATCH


@dataclass
class _Event:
    kind: str
    item_key: str
    time_s: int
    multiplicity: int = 0
    time_ms: int | None = None
    video_id: str | None = None
    title: str | None = None
    channel_id: str | None = None
    channel_name: str | None = None
    platform: str = "youtube"
    is_ad: bool = False
    imports: set[int] = field(default_factory=set)
    source_hashes: set[str] = field(default_factory=set)
    newest_export: int = -1
    _title_rank: tuple = (-1, -1)
    _channel_rank: tuple = (-1, -1)
    id: int | None = None
    merged_into: int | None = None


def local_fields(time_s: int, tz: ZoneInfo) -> tuple[str, int, int]:
    dt = datetime.fromtimestamp(time_s, UTC).astimezone(tz)
    return dt.strftime("%Y-%m-%d"), dt.hour, dt.weekday()


def rebuild_account(conn: sqlite3.Connection, account_id: int, tz_name: str,
                    auto_seconds: int, review_seconds: int) -> dict:
    """Replace the derived events and near pairs of one account. Must run inside a write transaction."""
    tz = ZoneInfo(tz_name)
    rows = conn.execute(
        """SELECT o.source, o.kind, o.item_key, o.time_s, o.time_ms, o.video_id, o.title, o.channel_id,
                  o.channel_name, o.platform, o.is_ad, i.id AS import_id, i.export_time,
                  i.source_sha256
           FROM observations o
           JOIN imports i ON o.run_id = i.active_run_id
           WHERE i.account_id = ?""", (account_id,)).fetchall()

    # A watch without a video ID adopts the single ID-bearing watch at the same second in another
    # import (removed videos lose their URL in later exports).
    ids_at: dict[int, dict[str, set[int]]] = defaultdict(lambda: defaultdict(set))
    for r in rows:
        if r["kind"] == WATCH and r["video_id"]:
            ids_at[r["time_s"]][r["video_id"]].add(r["import_id"])

    per_import: Counter = Counter()
    events: dict[tuple, _Event] = {}
    for r in rows:
        kind, item_key, video_id = r["kind"], r["item_key"], r["video_id"]
        if kind == WATCH and not video_id:
            others = {v: imps for v, imps in ids_at.get(r["time_s"], {}).items()
                      if imps - {r["import_id"]}}
            if len(others) == 1:
                video_id = item_key = next(iter(others))
        key = (kind, item_key, r["time_s"])
        # Counted per history file: Takeout repeats some events (ads) in both the watch and the
        # search file of one export, which must not double them.
        per_import[(key, r["import_id"], r["source"])] += 1
        ev = events.get(key)
        if ev is None:
            ev = events[key] = _Event(kind, item_key, r["time_s"])
        ev.imports.add(r["import_id"])
        ev.source_hashes.add(r["source_sha256"])
        ev.newest_export = max(ev.newest_export, r["export_time"])
        if r["time_ms"] is not None and ev.time_ms is None:
            ev.time_ms = r["time_ms"]
        ev.video_id = ev.video_id or video_id
        rank = (r["export_time"], r["import_id"])
        if r["title"] and rank > ev._title_rank:
            ev.title, ev._title_rank = r["title"], rank
        if (r["channel_id"] or r["channel_name"]) and rank > ev._channel_rank:
            ev.channel_id, ev.channel_name, ev._channel_rank = (
                r["channel_id"], r["channel_name"], rank)
        if r["platform"] == "music":
            ev.platform = "music"
        ev.is_ad = ev.is_ad or bool(r["is_ad"])
    for (key, _import_id, _source), count in per_import.items():
        events[key].multiplicity = max(events[key].multiplicity, count)

    conn.execute("DELETE FROM events WHERE account_id = ?", (account_id,))
    ordered = sorted(events.values(), key=lambda e: (e.time_s, e.kind, e.item_key))
    for ev in ordered:
        day, hour, weekday = local_fields(ev.time_s, tz)
        cur = conn.execute(
            """INSERT INTO events(account_id, kind, item_key, time_s, multiplicity, time_ms, video_id,
                   title, channel_id, channel_name, platform, is_ad, import_ids, newest_export,
                   local_day, local_hour, local_weekday)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (account_id, ev.kind, ev.item_key, ev.time_s, ev.multiplicity, ev.time_ms, ev.video_id,
             ev.title, ev.channel_id, ev.channel_name, ev.platform, int(ev.is_ad),
             ",".join(map(str, sorted(ev.imports))), ev.newest_export, day, hour, weekday))
        ev.id = cur.lastrowid

    pairs = _near_duplicates(conn, account_id, events, auto_seconds, review_seconds)
    return {"events": len(events), **pairs}


def _coverage(conn: sqlite3.Connection, account_id: int) -> dict[tuple[int, str], tuple[int, int]]:
    rows = conn.execute(
        """SELECT i.id AS import_id, c.kind, c.min_s, c.max_s FROM coverage c
           JOIN imports i ON c.run_id = i.active_run_id WHERE i.account_id = ?""",
        (account_id,)).fetchall()
    return {(r["import_id"], r["kind"]): (r["min_s"], r["max_s"]) for r in rows}


def _covered(ev: _Event, other: _Event, cov: dict) -> bool:
    """True if ev's time lies inside the covered period of at least one import containing other."""
    for imp in other.imports:
        span = cov.get((imp, ev.kind))
        if span and span[0] <= ev.time_s <= span[1]:
            return True
    return False


def _survivor(a: _Event, b: _Event) -> tuple[_Event, _Event]:
    """Return (survivor, merged): millisecond precision wins, then the newest export."""
    def rank(e: _Event) -> tuple:
        return (e.time_ms is not None, e.newest_export, -e.time_s)
    return (a, b) if rank(a) >= rank(b) else (b, a)


def _near_duplicates(conn: sqlite3.Connection, account_id: int, events: dict[tuple, _Event],
                     auto_seconds: int, review_seconds: int) -> dict:
    conn.execute("DELETE FROM near_pairs WHERE account_id = ?", (account_id,))
    cov = _coverage(conn, account_id)
    used: set[int] = set()
    stats = Counter()

    def merge(a: _Event, b: _Event) -> None:
        keep, gone = _survivor(a, b)
        gone.merged_into = keep.id
        conn.execute("UPDATE events SET merged_into = ? WHERE id = ?", (keep.id, gone.id))

    def record(a: _Event, b: _Event, status: str) -> None:
        first, second = sorted((a, b), key=lambda e: e.time_s)
        conn.execute(
            """INSERT OR REPLACE INTO near_pairs(account_id, kind, item_key, time_a, time_b, distance, status)
               VALUES(?,?,?,?,?,?,?)""",
            (account_id, a.kind, a.item_key, first.time_s, second.time_s,
             second.time_s - first.time_s, status))
        stats[status] += 1

    # 1. Stored decisions, matched by natural identity.
    for d in conn.execute("SELECT * FROM merge_decisions WHERE account_id = ?", (account_id,)):
        a = events.get((d["kind"], d["item_key"], d["time_a"]))
        b = events.get((d["kind"], d["item_key"], d["time_b"]))
        if (a is None or b is None or not a.source_hashes.isdisjoint(b.source_hashes)
                or a.id in used or b.id in used):
            conn.execute(
                """INSERT OR REPLACE INTO near_pairs(account_id, kind, item_key, time_a, time_b,
                       distance, status) VALUES(?,?,?,?,?,?, 'stale')""",
                (account_id, d["kind"], d["item_key"], d["time_a"], d["time_b"],
                 d["time_b"] - d["time_a"]))
            stats["stale"] += 1
            continue
        used.update((a.id, b.id))
        if d["decision"] == "merge":
            merge(a, b)
            record(a, b, "merged")
        else:
            record(a, b, "kept")

    # 2. Candidates among the rest.
    groups: dict[tuple, list[_Event]] = defaultdict(list)
    for ev in events.values():
        if ev.multiplicity == 1 and ev.id not in used:
            groups[(ev.kind, ev.item_key)].append(ev)
    candidates = []
    for group in groups.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda e: e.time_s)
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                distance = b.time_s - a.time_s
                if distance > review_seconds:
                    break
                if not a.source_hashes.isdisjoint(b.source_hashes):
                    continue
                if _covered(a, b, cov) and _covered(b, a, cov):
                    candidates.append((distance, a.time_s, b.time_s, a, b))
    # 3. Deterministic greedy one-to-one matching.
    candidates.sort(key=lambda c: (c[0], c[1], c[2], c[3].kind, c[3].item_key))
    for distance, _ta, _tb, a, b in candidates:
        if a.id in used or b.id in used:
            continue
        used.update((a.id, b.id))
        if distance <= auto_seconds:
            merge(a, b)
            record(a, b, "auto")
        else:
            record(a, b, "pending")
    return {"auto_merged": stats["auto"], "pending": stats["pending"],
            "decided": stats["merged"] + stats["kept"], "stale": stats["stale"]}


def refresh_local_fields(conn: sqlite3.Connection, tz_name: str) -> int:
    """Recompute day, hour and weekday of every event for a new display time zone."""
    tz = ZoneInfo(tz_name)
    rows = conn.execute("SELECT id, time_s FROM events").fetchall()
    conn.executemany(
        "UPDATE events SET local_day = ?, local_hour = ?, local_weekday = ? WHERE id = ?",
        [(*local_fields(r["time_s"], tz), r["id"]) for r in rows])
    return len(rows)
