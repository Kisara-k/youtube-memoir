"""Command line: serve the app, import archives, rebuild, back up and export images."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .library import Library, LibraryLockedError

DEFAULT_PORT = 8765


def _library(args: argparse.Namespace) -> Library:
    try:
        return Library(Path(args.library) if args.library else None)
    except LibraryLockedError as exc:
        print(f"{exc}. Stop the running app first, or use its Import page.", file=sys.stderr)
        raise SystemExit(2) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="youtube-memoir", description="YouTube Memoir")
    parser.add_argument("--library", help="library folder (default: %%LOCALAPPDATA%%\\YouTube Memoir)")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the app on http://127.0.0.1")
    serve.add_argument("--port", type=int, default=DEFAULT_PORT)
    serve.add_argument("--no-scheduler", action="store_true", help="do not start automatic refreshes")
    imp = sub.add_parser("import", help="import Takeout archives (zip files or folders)")
    imp.add_argument("paths", nargs="+")
    imp.add_argument("--label", help="account name for these archives")
    sub.add_parser("rebuild", help="rebuild all events from stored observations")
    bk = sub.add_parser("backup", help="snapshot the databases into the library's backups folder")
    bk.add_argument("--thumbnails", action="store_true", help="include thumbnails.sqlite")
    ex = sub.add_parser("export-images", help="write archived images as files")
    ex.add_argument("destination")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    if args.command == "serve":
        import uvicorn

        from .web.app import create_app
        library = _library(args)
        app = create_app(library, start_jobs=not args.no_scheduler)
        print(f"YouTube Memoir: http://127.0.0.1:{args.port}  (library: {library.root})")
        try:
            uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1, log_level="warning")
        finally:
            library.close()
        return 0

    library = _library(args)
    try:
        if args.command == "import":
            from .history.importer import ImportError_, import_archive
            failed = 0
            for p in args.paths:
                try:
                    r = import_archive(library, Path(p), label=args.label)
                    print(r.message)
                    if r.rebuild:
                        print("  " + json.dumps(r.rebuild))
                    if r.overlap:
                        print("  overlap with existing accounts: " + json.dumps(r.overlap))
                except ImportError_ as exc:
                    failed += 1
                    print(f"FAILED {exc}", file=sys.stderr)
            return 1 if failed else 0
        if args.command == "rebuild":
            from .history.importer import rebuild_all
            print(json.dumps(rebuild_all(library), indent=2))
        elif args.command == "backup":
            from .backup import backup
            print(json.dumps(backup(library, args.thumbnails), indent=2))
        elif args.command == "export-images":
            from .backup import export_images
            print(f"{export_images(library, Path(args.destination))} files written")
        return 0
    finally:
        library.close()
