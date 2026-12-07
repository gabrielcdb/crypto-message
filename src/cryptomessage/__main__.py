"""Command-line entry point: ``cryptomessage`` / ``python -m cryptomessage``."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__
from .config import ConfigError, load_firebase_config
from .keystore import KeyStore, default_data_dir
from .storage import FirebaseStorage, MemoryStorage, Storage


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cryptomessage", description="End-to-end encrypted desktop chat."
    )
    parser.add_argument(
        "--backend",
        choices=("firebase", "memory"),
        default="firebase",
        help="relay to use; 'memory' keeps everything in this process (offline demo)",
    )
    parser.add_argument("--config", type=Path, help="path to a config.ini file")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="where private keys are stored (default: $CRYPTOMESSAGE_HOME or ~/.cryptomessage)",
    )
    parser.add_argument("--poll-interval", type=float, default=1.0, help="seconds between syncs")
    parser.add_argument(
        "--frames", type=int, default=None, help="quit after N frames (smoke tests)"
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def make_storage(args: argparse.Namespace, data_dir: Path) -> Storage:
    if args.backend == "memory":
        return MemoryStorage()
    config = load_firebase_config(args.config, data_dir)
    return FirebaseStorage(config.url, config.auth_token)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    data_dir = args.data_dir or default_data_dir()
    try:
        storage = make_storage(args, data_dir)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    from .ui.app import App  # imported late: pygame prints a banner on import

    App(storage, KeyStore(data_dir), args.poll_interval).run(args.frames)
    return 0


if __name__ == "__main__":
    sys.exit(main())
