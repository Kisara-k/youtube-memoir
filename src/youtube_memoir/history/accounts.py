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


CHANGED_SINCE = "This has changed since, so it was not undone"


def rename_account(library: Library, account_id: int, label: str, was: str | None = None) -> None:
    """With ``was`` (an undo), refuse when the account has another name by now."""
    label = label.strip()
    if not label:
        raise ImportError_("Account name cannot be empty")
    with library.history.write() as conn:
        if was is not None:
            row = conn.execute("SELECT label FROM accounts WHERE id = ?", (account_id,)).fetchone()
            if row is None or row["label"] not in (was, label):
                raise ImportError_(CHANGED_SINCE)
        clash = conn.execute("SELECT id FROM accounts WHERE label = ? AND id != ?",
                             (label, account_id)).fetchone()
        if clash:
            raise ImportError_(f"Another account is already named '{label}'")
        conn.execute("UPDATE accounts SET label = ? WHERE id = ?", (label, account_id))


def move_import(library: Library, import_id: int, account_id: int, was: int | None = None) -> None:
    """Assign an import to another account and rebuild both accounts. With ``was`` (an undo), refuse
    when the import is in neither of the two accounts by now."""
    with library.history.write() as conn:
        row = conn.execute("SELECT account_id FROM imports WHERE id = ?", (import_id,)).fetchone()
        if row is None:
            raise ImportError_(f"Import {import_id} does not exist")
        if was is not None and row["account_id"] not in (was, account_id):
            raise ImportError_(CHANGED_SINCE)
        if not conn.execute("SELECT 1 FROM accounts WHERE id = ?", (account_id,)).fetchone():
            raise ImportError_(f"Account {account_id} does not exist")
        conn.execute("UPDATE imports SET account_id = ? WHERE id = ?", (account_id, import_id))
        _rebuild(library, conn, {row["account_id"], account_id})


def decide_pair(library: Library, account_id: int, kind: str, item_key: str, time_a: int,
                time_b: int, decision: str | None, was: str | None = None) -> None:
    """Store (or with None, withdraw) a merge decision for a near-duplicate pair, then rebuild.
    With ``was`` (an undo), refuse when the decision is another one by now."""
    time_a, time_b = sorted((time_a, time_b))
    with library.history.write() as conn:
        if was is not None:
            row = conn.execute("""SELECT decision FROM merge_decisions WHERE account_id = ? AND kind = ? AND
                                  item_key = ? AND time_a = ? AND time_b = ?""",
                               (account_id, kind, item_key, time_a, time_b)).fetchone()
            if row is not None and row["decision"] not in (was, decision):
                raise ImportError_(CHANGED_SINCE)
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
