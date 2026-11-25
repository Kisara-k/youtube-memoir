"""Backups (VACUUM INTO snapshots) and image export."""

from __future__ import annotations

import time
from pathlib import Path

from .library import Library


def backup(library: Library, include_thumbnails: bool = False) -> dict:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = library.backups_dir / stamp
    target.mkdir(parents=True, exist_ok=False)
    files = []
    pairs = [(library.history, "history.sqlite"), (library.catalog, "catalog.sqlite")]
    if include_thumbnails:
        pairs.append((library.thumbnails, "thumbnails.sqlite"))
    for db, name in pairs:
        out = target / name
        db.read().execute("VACUUM main INTO ?", (str(out),))
        files.append({"file": name, "bytes": out.stat().st_size})
    return {"folder": str(target), "files": files}


def export_images(library: Library, destination: Path, owner_type: str | None = None) -> int:
    """Write every stored image version to files named by the image_files view."""
    sql = "SELECT path, data FROM image_files"
    params: list = []
    if owner_type:
        sql += " WHERE owner_type = ?"
        params.append(owner_type)
    count = 0
    for row in library.thumbnails.read().execute(sql, params):
        out = destination / row["path"]
        out.parent.mkdir(parents=True, exist_ok=True)
        if not out.exists():
            out.write_bytes(row["data"])
            count += 1
    return count
