"""CLI entrypoint for MedDeID-VN."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from pydantic import ValidationError

from meddeid_vn import __version__
from meddeid_vn.config import load_profile


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meddeid-vn",
        description="Multi-layer, fail-closed DICOM de-identification CLI (2D modalities).",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Print package version and exit.",
    )
    subparsers = parser.add_subparsers(dest="command")
    check_parser = subparsers.add_parser(
        "check-profile",
        help="Validate a YAML whitelist de-identification profile.",
    )
    check_parser.add_argument("profile_path", help="Path to YAML profile file.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(f"meddeid-vn {__version__}")
        return 0

    if args.command == "check-profile":
        try:
            profile = load_profile(args.profile_path)
        except (OSError, ValueError, ValidationError) as exc:
            print(f"ERROR: invalid profile ({exc})")
            return 1
        print(f"OK: {profile.profile_id}@{profile.version} ({profile.mode})")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
