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


def read_env_value(path: Path, name: str) -> str | None:
    """The value of ``name`` in a dotenv file (``NAME=value``, optional quotes and ``export``)."""
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, sep, value = line.partition("=")
        if not sep or key.strip() != name:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].strip()
        return value or None
    return None


def _api_key(args: argparse.Namespace) -> int:
    from . import apikey
    if args.key_command == "status":
        source = apikey.key_source()
        print(f"API key: {source}" if source else "API key: not set")
        return 0
    if args.key_command == "clear":
        apikey.clear_api_key()
        print("Stored key removed")
        return 0
    if args.from_env_file:
        value = read_env_value(Path(args.from_env_file), args.var)
        if not value:
            print(f"{args.var} was not found in {args.from_env_file}", file=sys.stderr)
            return 1
    else:
        import getpass
        value = getpass.getpass("YouTube Data API key (input hidden): ").strip()
        if not value:
            print("No key entered", file=sys.stderr)
            return 1
    apikey.set_api_key(value)
    print(f"Key stored in Windows Credential Manager ({len(value)} characters). "
          "Check it with: youtube-memoir api-key test")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="youtube-memoir", description="YouTube Memoir")
    parser.add_argument("--library", help="library folder (default: %%LOCALAPPDATA%%\\YouTube Memoir)")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the app on http://127.0.0.1")
    serve.add_argument("--port", type=int, default=DEFAULT_PORT)
    key = sub.add_parser("api-key", help="manage the YouTube Data API key (Windows Credential Manager)")
    key_sub = key.add_subparsers(dest="key_command", required=True)
    key_set = key_sub.add_parser("set", help="store a key: typed at a hidden prompt, or read from a .env file")
    key_set.add_argument("--from-env-file", metavar="PATH", help="read the key from this dotenv file")
    key_set.add_argument("--var", default="YOUTUBE_DATA_API_V3_KEY", help="variable name in the file")
    key_sub.add_parser("status", help="show where the key comes from (never the key itself)")
    key_sub.add_parser("test", help="make one API call (1 quota unit) to check the key")
    key_sub.add_parser("clear", help="remove the stored key")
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
        app = create_app(library)
        print(f"YouTube Memoir: http://127.0.0.1:{args.port}  (library: {library.root})")
        try:
            uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1, log_level="warning")
        finally:
            library.close()
        return 0
    if args.command == "api-key" and args.key_command != "test":
        return _api_key(args)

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
        if args.command == "api-key":                       # test: spends 1 unit in the library's ledger
            from . import apikey, net
            from .catalog.refresh import check_key
            from .catalog.youtube import YouTubeClient
            value = apikey.get_api_key()
            if not value:
                print("No key is set. Run: youtube-memoir api-key set", file=sys.stderr)
                return 1
            client = YouTubeClient(value, net.client())
            try:
                outcome = check_key(library, client)
            finally:
                client.close()
            print(outcome["message"])
            return 0 if outcome["ok"] else 1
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
