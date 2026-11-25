"""Insert-on-change version store: a new version only when a group's canonical payload changes."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any


def canonical(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def payload_hash(payload: Any) -> str:
    return hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()


def latest(conn: sqlite3.Connection, entity_type: str, entity_id: str, grp: str) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT * FROM versions WHERE entity_type = ? AND entity_id = ? AND grp = ?
           ORDER BY first_seen DESC, id DESC LIMIT 1""", (entity_type, entity_id, grp)).fetchone()


def record(conn: sqlite3.Connection, entity_type: str, entity_id: str, grp: str, payload: Any,
           observed_at: int, source: str = "api") -> bool:
    """Record an observation of one group. Returns True when a new version was appended.

    Observations always describe "now" (API fetches), so an equal hash only extends the latest
    version's ``last_confirmed``; nothing is ever updated in place or deleted otherwise.
    """
    digest = payload_hash(payload)
    current = latest(conn, entity_type, entity_id, grp)
    if current is not None and current["hash"] == digest:
        if observed_at > current["last_confirmed"]:
            conn.execute("UPDATE versions SET last_confirmed = ? WHERE id = ?",
                         (observed_at, current["id"]))
        return False
    conn.execute(
        """INSERT INTO versions(entity_type, entity_id, grp, hash, payload, first_seen, last_confirmed,
               source) VALUES(?,?,?,?,?,?,?,?)""",
        (entity_type, entity_id, grp, digest, canonical(payload), observed_at, observed_at, source))
    return True


def history(conn: sqlite3.Connection, entity_type: str, entity_id: str,
            groups: tuple[str, ...] | None = None) -> dict[str, list[dict]]:
    sql = "SELECT grp, payload, first_seen, last_confirmed, source FROM versions " \
          "WHERE entity_type = ? AND entity_id = ?"
    params: list = [entity_type, entity_id]
    if groups:
        sql += f" AND grp IN ({','.join('?' * len(groups))})"
        params.extend(groups)
    out: dict[str, list[dict]] = {}
    for r in conn.execute(sql + " ORDER BY first_seen, id", params):
        out.setdefault(r["grp"], []).append({"payload": json.loads(r["payload"]),
                                             "first_seen": r["first_seen"],
                                             "last_confirmed": r["last_confirmed"],
                                             "source": r["source"]})
    return out
