"""Import Takeout archives into the library: fingerprint, copy original, store observations, rebuild."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from ..library import Library, now
from ..takeout.html import TakeoutFormatError
from ..takeout.reader import TakeoutArchive, read_archive
from ..takeout.records import normalize
from .events import rebuild_account

PARSER_VERSION = 1
OVERLAP_WARNING = 0.5


class ImportError_(Exception):
    """An archive could not be imported; the message is shown to the user."""


@dataclass
class ImportResult:
    status: str                      # "imported", "duplicate", "no_history"
    message: str
    import_id: int | None = None
    account_id: int | None = None
    account_label: str | None = None
    counts: dict | None = None
    rebuild: dict | None = None
    overlap: list | None = None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint(archive: TakeoutArchive) -> str:
    """Content fingerprint of the history files, independent of the container (zip or folder)."""
    digest = hashlib.sha256()
    for f in sorted(archive.files, key=lambda f: f.kind):
        payload = json.dumps(f.records, sort_keys=True, ensure_ascii=False).encode("utf-8")
        digest.update(f"{f.kind}:{hashlib.sha256(payload).hexdigest()};".encode())
    return digest.hexdigest()


def _store_source(library: Library, source: Path) -> tuple[str, str]:
    """Copy the original archive into sources/ (folders are zipped). Returns (sha256, file name)."""
    tmp_fd, tmp_name = tempfile.mkstemp(dir=library.sources_dir, suffix=".partial")
    os.close(tmp_fd)
    tmp = Path(tmp_name)
    try:
        if source.is_dir():
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
                for path in sorted(source.rglob("*")):
                    if path.is_file():
                        zf.write(path, path.relative_to(source).as_posix())
        else:
            shutil.copyfile(source, tmp)
        sha = _sha256_file(tmp)
        target = library.sources_dir / f"{sha}.zip"
        if target.exists():
            tmp.unlink()
        else:
            os.replace(tmp, target)
        return sha, target.name
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _account_overlap(conn, observations, exclude: int | None = None) -> list[dict]:
    """Share of this archive's watch events already present in each existing account."""
    keys = {(o.kind, o.item_key, o.time_s) for o in observations if o.kind == "watch"}
    if not keys:
        return []
    result = []
    for acc in conn.execute("SELECT id, label FROM accounts").fetchall():
        if acc["id"] == exclude:
            continue
        existing = {(r["kind"], r["item_key"], r["time_s"]) for r in conn.execute(
            "SELECT kind, item_key, time_s FROM events WHERE account_id = ? AND kind = 'watch'",
            (acc["id"],))}
        share = len(keys & existing) / len(keys)
        if share > 0:
            result.append({"account_id": acc["id"], "label": acc["label"], "share": round(share, 3)})
    return sorted(result, key=lambda r: -r["share"])


def _resolve_account(conn, archive: TakeoutArchive, label: str | None,
                     account_id: int | None) -> tuple[int, str]:
    if account_id is not None:
        row = conn.execute("SELECT id, label FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if row is None:
            raise ImportError_(f"Account {account_id} does not exist")
        return row["id"], row["label"]
    if archive.channel_id:
        row = conn.execute("SELECT id, label FROM accounts WHERE channel_id = ?",
                           (archive.channel_id,)).fetchone()
        if row:
            return row["id"], row["label"]
    wanted = (label or archive.suggested_label).strip() or "Account"
    row = conn.execute("SELECT id, label, channel_id FROM accounts WHERE label = ?", (wanted,)).fetchone()
    if row:
        if archive.channel_id and row["channel_id"] and row["channel_id"] != archive.channel_id:
            raise ImportError_(
                f"Account '{wanted}' belongs to a different channel; choose another label")
        if archive.channel_id and not row["channel_id"]:
            conn.execute("UPDATE accounts SET channel_id = ?, channel_title = ? WHERE id = ?",
                         (archive.channel_id, archive.channel_title, row["id"]))
        return row["id"], row["label"]
    cur = conn.execute(
        "INSERT INTO accounts(label, channel_id, channel_title, created_at) VALUES(?,?,?,?)",
        (wanted, archive.channel_id, archive.channel_title, now()))
    return cur.lastrowid, wanted


def inspect_archive(library: Library, source: Path, display_name: str | None = None) -> dict:
    """Describe an archive before importing: counts, suggested account, duplicate and overlap."""
    settings = library.settings()
    try:
        archive = read_archive(source, settings["extra_tz_offsets"], display_name)
    except TakeoutFormatError as exc:
        raise ImportError_(f"{display_name or source.name}: {exc}") from exc
    info = {"name": archive.name, "suggested_label": archive.suggested_label,
            "channel_id": archive.channel_id, "channel_title": archive.channel_title,
            "has_history": archive.has_history,
            "files": [{"kind": f.kind, "format": f.fmt, "records": len(f.records)}
                      for f in archive.files],
            "duplicate_of": None, "matched_account": None, "overlap": []}
    if not archive.has_history:
        return info
    reader = library.history.read()
    dup = reader.execute("SELECT id FROM imports WHERE fingerprint = ?",
                         (fingerprint(archive),)).fetchone()
    info["duplicate_of"] = dup["id"] if dup else None
    if archive.channel_id:
        row = reader.execute("SELECT id, label FROM accounts WHERE channel_id = ?",
                             (archive.channel_id,)).fetchone()
        info["matched_account"] = dict(row) if row else None
    if not info["matched_account"]:
        obs = []
        for f in archive.files:
            for record in f.records:
                try:
                    obs.append(normalize(record))
                except (ValueError, KeyError, TypeError):
                    continue
        info["overlap"] = _account_overlap(reader, obs)
    return info


def import_archive(library: Library, source: Path, *, label: str | None = None,
                   account_id: int | None = None, display_name: str | None = None) -> ImportResult:
    """Import one archive. Reading and conversion happen before the write transaction."""
    settings = library.settings()
    try:
        archive = read_archive(source, settings["extra_tz_offsets"], display_name)
    except TakeoutFormatError as exc:
        raise ImportError_(f"{display_name or source.name}: {exc}") from exc
    if not archive.has_history:
        return ImportResult("no_history", f"{archive.name}: no watch or search history found")

    observations = []
    files_meta = []
    for f in archive.files:
        for number, record in enumerate(f.records, 1):
            try:
                observations.append((f.kind, number, normalize(record), record))
            except (ValueError, KeyError, TypeError) as exc:
                raise ImportError_(f"{archive.name}: {f.path}: record {number}: {exc}") from exc
        files_meta.append({"kind": f.kind, "format": f.fmt, "path": f.path, "records": len(f.records)})
    fp = fingerprint(archive)

    reader = library.history.read()
    existing = reader.execute("SELECT i.id, a.label FROM imports i JOIN accounts a ON a.id = i.account_id "
                              "WHERE fingerprint = ?", (fp,)).fetchone()
    if existing:
        return ImportResult("duplicate",
                            f"{archive.name}: already imported (import {existing['id']}, account "
                            f"'{existing['label']}'); nothing changed", import_id=existing["id"])
    overlap = None
    if account_id is None and not archive.channel_id:
        overlap = _account_overlap(reader, [o for _, _, o, _ in observations])

    sha, source_file = _store_source(library, source)
    export_time = archive.export_time or max(o.time_s for _, _, o, _ in observations)
    counts = Counter(f"{o.kind}{'_ad' if o.is_ad else ''}" for _, _, o, _ in observations)
    with library.history.write() as conn:
        acc_id, acc_label = _resolve_account(conn, archive, label, account_id)
        summary = {"files": files_meta, "counts": dict(counts), "channel_title": archive.channel_title}
        cur = conn.execute(
            """INSERT INTO imports(account_id, fingerprint, source_name, source_sha256, source_file,
                   export_time, imported_at, channel_id, summary) VALUES(?,?,?,?,?,?,?,?,?)""",
            (acc_id, fp, archive.name, sha, source_file, export_time, now(), archive.channel_id,
             json.dumps(summary)))
        import_id = cur.lastrowid
        run_id = _write_run(conn, import_id, files_meta, observations)
        conn.execute("UPDATE imports SET active_run_id = ? WHERE id = ?", (run_id, import_id))
        rebuild = rebuild_account(conn, acc_id, library.timezone_name(),
                                  settings["near_auto_seconds"], settings["near_review_seconds"])
    message = f"{archive.name}: imported {len(observations):,} records into '{acc_label}'"
    return ImportResult("imported", message, import_id, acc_id, acc_label, dict(counts), rebuild,
                        overlap)


def _write_run(conn, import_id: int, files_meta: list, observations: list) -> int:
    cur = conn.execute("INSERT INTO parse_runs(import_id, parser_version, created_at, files) "
                       "VALUES(?,?,?,?)", (import_id, PARSER_VERSION, now(), json.dumps(files_meta)))
    run_id = cur.lastrowid
    conn.executemany(
        """INSERT INTO observations(run_id, source, seq, kind, item_key, time_s, time_ms, video_id, title, url,
               channel_id, channel_name, platform, is_ad, raw) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        [(run_id, source, number, o.kind, o.item_key, o.time_s, o.time_ms, o.video_id, o.title, o.url,
          o.channel_id, o.channel_name, o.platform, int(o.is_ad),
          json.dumps(record, ensure_ascii=False, separators=(",", ":")))
         for source, number, o, record in observations])
    span: dict[str, list[int]] = {}
    for _, _, o, _ in observations:
        s = span.setdefault(o.kind, [o.time_s, o.time_s, 0])
        s[0], s[1], s[2] = min(s[0], o.time_s), max(s[1], o.time_s), s[2] + 1
    conn.executemany("INSERT INTO coverage(run_id, kind, min_s, max_s, records) VALUES(?,?,?,?,?)",
                     [(run_id, k, v[0], v[1], v[2]) for k, v in span.items()])
    return run_id


def reparse_import(library: Library, import_id: int) -> dict:
    """Re-read an import from its stored original with the current parser (supersedes, keeps old)."""
    reader = library.history.read()
    imp = reader.execute("SELECT * FROM imports WHERE id = ?", (import_id,)).fetchone()
    if imp is None:
        raise ImportError_(f"Import {import_id} does not exist")
    settings = library.settings()
    archive = read_archive(library.sources_dir / imp["source_file"], settings["extra_tz_offsets"],
                           imp["source_name"])
    observations, files_meta = [], []
    for f in archive.files:
        for number, record in enumerate(f.records, 1):
            observations.append((f.kind, number, normalize(record), record))
        files_meta.append({"kind": f.kind, "format": f.fmt, "path": f.path, "records": len(f.records)})
    with library.history.write() as conn:
        run_id = _write_run(conn, import_id, files_meta, observations)
        conn.execute("UPDATE imports SET active_run_id = ? WHERE id = ?", (run_id, import_id))
        return rebuild_account(conn, imp["account_id"], library.timezone_name(),
                               settings["near_auto_seconds"], settings["near_review_seconds"])


def rebuild_all(library: Library) -> dict:
    settings = library.settings()
    results = {}
    with library.history.write() as conn:
        for acc in conn.execute("SELECT id, label FROM accounts").fetchall():
            results[acc["label"]] = rebuild_account(
                conn, acc["id"], library.timezone_name(), settings["near_auto_seconds"],
                settings["near_review_seconds"])
    return results
