"""`invest` CLI entry point."""

import argparse
import json
import sys
from pathlib import Path

from .commands import add_sector, add_ticker, sync as sync_cmd
from .vault import find_vault


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="invest",
        description="Manage the Investing/ folder structure in an Obsidian vault.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    add = sub.add_parser(
        "add-ticker",
        help="Create a ticker folder + hub MOC + update sector MOC.",
    )
    add.add_argument("ticker", nargs="?", help="Stock ticker symbol")
    add.add_argument("--name", help="Canonical short company name")
    add.add_argument("--sector", help="Sector folder name (must already exist)")
    add.add_argument("--description", help="Optional 1-2 sentence context for the hub")
    add.add_argument(
        "--subsectors",
        help=(
            "Comma-separated subsectors (e.g., 'Lasers,Optical components & engines'). "
            "Each value must be in the parent sector MOC's `subsectors:` allowed list. "
            "Optional; if omitted the hub renders under ### Uncategorized."
        ),
    )
    add.add_argument(
        "--batch",
        action="store_true",
        help="Read JSON array of specs from stdin",
    )
    add.add_argument("--vault", type=Path, help="Override vault auto-detection")
    add.add_argument("--dry-run", action="store_true", help="Print planned actions, write nothing")
    add.add_argument("--json", action="store_true", help="Emit machine-readable result on stdout")

    sec = sub.add_parser(
        "add-sector",
        help="Create a sector folder + sector MOC + Research/ subfolder.",
    )
    sec.add_argument("name", nargs="?", help="Sector folder name (e.g., Energy)")
    sec.add_argument("--description", help="Optional 1-2 sentence context for the sector MOC")
    sec.add_argument(
        "--batch",
        action="store_true",
        help="Read JSON array of specs from stdin",
    )
    sec.add_argument("--vault", type=Path, help="Override vault auto-detection")
    sec.add_argument("--dry-run", action="store_true", help="Print planned actions, write nothing")
    sec.add_argument("--json", action="store_true", help="Emit machine-readable result on stdout")

    syn = sub.add_parser(
        "sync",
        help="Regenerate managed sections of MOC files from folder reality.",
    )
    syn.add_argument("--sector", help="Limit sync to a single sector")
    syn.add_argument("--vault", type=Path, help="Override vault auto-detection")
    syn.add_argument("--dry-run", action="store_true", help="Print planned changes, write nothing")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    vault = args.vault.resolve() if args.vault else find_vault()

    if args.cmd == "add-ticker":
        if args.batch:
            payload = json.load(sys.stdin)
            if not isinstance(payload, list):
                parser.error("--batch expects a JSON array on stdin")
            specs = [add_ticker.TickerSpec(**s) for s in payload]
        else:
            if not (args.ticker and args.name and args.sector):
                parser.error("ticker, --name, --sector required without --batch")
            subsectors = (
                [s.strip() for s in args.subsectors.split(",") if s.strip()]
                if args.subsectors
                else None
            )
            specs = [
                add_ticker.TickerSpec(
                    args.ticker,
                    args.name,
                    args.sector,
                    args.description,
                    subsectors=subsectors,
                )
            ]
        return add_ticker.run(specs, vault, args.dry_run, args.json)

    if args.cmd == "add-sector":
        if args.batch:
            payload = json.load(sys.stdin)
            if not isinstance(payload, list):
                parser.error("--batch expects a JSON array on stdin")
            sector_specs = [add_sector.SectorSpec(**s) for s in payload]
        else:
            if not args.name:
                parser.error("name required without --batch")
            sector_specs = [add_sector.SectorSpec(args.name, args.description)]
        return add_sector.run(sector_specs, vault, args.dry_run, args.json)

    if args.cmd == "sync":
        return sync_cmd.run(vault, args.sector, args.dry_run)

    parser.error(f"unknown command: {args.cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
