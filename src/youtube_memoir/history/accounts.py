"""Account management and near-duplicate decisions."""

from __future__ import annotations

from ..library import Library, now
from .events import rebuild_account, refresh_local_fields
from .importer import ImportError_


def _rebuild(library: Library, conn, account_ids: set[int]) -> None:
    settings = library.settings()
    for acc in sorted(account_ids):
        rebuild_account(conn, acc, library.timezone_name(), settings["near_auto_seconds"],
                        settings["near_review_seconds"])


def rename_account(library: Library, account_id: int, label: str) -> None:
    label = label.strip()
    if not label:
        raise ImportError_("Account name cannot be empty")
    with library.history.write() as conn:
        clash = conn.execute("SELECT id FROM accounts WHERE label = ? AND id != ?",
                             (label, account_id)).fetchone()
        if clash:
            raise ImportError_(f"Another account is already named '{label}'")
        conn.execute("UPDATE accounts SET label = ? WHERE id = ?", (label, account_id))


def move_import(library: Library, import_id: int, account_id: int) -> None:
    """Assign an import to another account and rebuild both accounts."""
    with library.history.write() as conn:
        row = conn.execute("SELECT account_id FROM imports WHERE id = ?", (import_id,)).fetchone()
        if row is None:
            raise ImportError_(f"Import {import_id} does not exist")
        if not conn.execute("SELECT 1 FROM accounts WHERE id = ?", (account_id,)).fetchone():
            raise ImportError_(f"Account {account_id} does not exist")
        conn.execute("UPDATE imports SET account_id = ? WHERE id = ?", (account_id, import_id))
        _rebuild(library, conn, {row["account_id"], account_id})


def decide_pair(library: Library, account_id: int, kind: str, item_key: str, time_a: int,
                time_b: int, decision: str | None) -> None:
    """Store (or with None, withdraw) a merge decision for a near-duplicate pair, then rebuild."""
    time_a, time_b = sorted((time_a, time_b))
    with library.history.write() as conn:
        if decision is None:
            conn.execute("""DELETE FROM merge_decisions WHERE account_id = ? AND kind = ? AND
                            item_key = ? AND time_a = ? AND time_b = ?""",
                         (account_id, kind, item_key, time_a, time_b))
        else:
            if decision not in ("merge", "keep"):
                raise ImportError_("Decision must be 'merge' or 'keep'")
            conn.execute(
                """INSERT INTO merge_decisions(account_id, kind, item_key, time_a, time_b, decision,
                       decided_at) VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(account_id, kind, item_key, time_a, time_b)
                   DO UPDATE SET decision = excluded.decision, decided_at = excluded.decided_at""",
                (account_id, kind, item_key, time_a, time_b, decision, now()))
        _rebuild(library, conn, {account_id})


def set_timezone(library: Library, tz_name: str | None) -> int:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    if tz_name:
        try:
            ZoneInfo(tz_name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ImportError_(f"Unknown time zone '{tz_name}'") from exc
    library.update_settings({"display_timezone": tz_name})
    with library.history.write() as conn:
        return refresh_local_fields(conn, library.timezone_name())
