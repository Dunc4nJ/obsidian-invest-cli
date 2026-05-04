"""`invest add-ticker` — atomic ticker folder + hub MOC creation."""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .. import naming, vault as vault_mod
from ..frontmatter import render
from . import sync as sync_cmd


@dataclass
class TickerSpec:
    ticker: str
    name: str
    sector: str
    description: str | None = None


def hub_stub(spec: TickerSpec) -> str:
    fm_description = (
        f"{spec.name} ({spec.ticker}) — {spec.description}"
        if spec.description
        else f"{spec.name} ({spec.ticker}) — hub"
    )
    fm = {
        # Pass the date object (not .isoformat()) so YAML emits it as an
        # unquoted date literal, matching the rest of the vault.
        "created": date.today(),
        "description": fm_description,
        "type": "moc",
    }
    body_parts = [
        "",
        f"# {spec.name} ({spec.ticker})",
        "",
    ]
    if spec.description:
        body_parts.extend([spec.description, ""])
    body_parts.extend(
        [
            "## Notes",
            "",
            "_(populated as notes are added)_",
            "",
        ]
    )
    return render(fm, "\n".join(body_parts))


def validate(spec: TickerSpec, vault: Path) -> None:
    if not naming.is_valid_ticker(spec.ticker):
        raise ValueError(f"Invalid ticker: {spec.ticker!r}")
    if not naming.is_valid_name(spec.name):
        raise ValueError(f"Invalid name: {spec.name!r}")
    vault_mod.sector_path(vault, spec.sector)  # raises if missing


def _write_atomic(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def create_one(spec: TickerSpec, vault: Path, dry_run: bool) -> dict:
    sector_dir = vault_mod.sector_path(vault, spec.sector)
    folder = sector_dir / naming.folder_name(spec.name, spec.ticker)
    hub = folder / naming.hub_filename(spec.name, spec.ticker)
    rel_folder = str(folder.relative_to(vault))

    if folder.exists():
        # Repair case: folder exists but hub missing
        if not hub.is_file():
            if dry_run:
                return {
                    "ticker": spec.ticker,
                    "action": "would_repair",
                    "path": rel_folder,
                    "reason": "folder exists, hub missing",
                }
            _write_atomic(hub, hub_stub(spec))
            return {
                "ticker": spec.ticker,
                "action": "repaired",
                "path": rel_folder,
                "reason": "wrote missing hub",
            }
        return {
            "ticker": spec.ticker,
            "action": "skipped",
            "path": rel_folder,
            "reason": "folder exists",
        }

    if dry_run:
        return {
            "ticker": spec.ticker,
            "action": "would_create",
            "path": rel_folder,
        }
    folder.mkdir(parents=True)
    _write_atomic(hub, hub_stub(spec))
    return {
        "ticker": spec.ticker,
        "action": "created",
        "path": rel_folder,
    }


def run(specs: list[TickerSpec], vault: Path, dry_run: bool, json_output: bool) -> int:
    # Validate all specs before any writes (fail fast)
    for s in specs:
        validate(s, vault)

    results = [create_one(s, vault, dry_run) for s in specs]

    # Only sync sectors where something was actually created or repaired.
    # If every spec was a no-op skip, leave existing MOCs untouched —
    # respects user/agent edits to those files.
    mutating_actions = {"created", "repaired", "would_create", "would_repair"}
    affected_sectors = sorted(
        {s.sector for s, r in zip(specs, results) if r["action"] in mutating_actions}
    )

    if affected_sectors:
        for sector in affected_sectors:
            sync_cmd.sync_sector(vault, sector, dry_run=dry_run)
        sync_cmd.sync_root(vault, dry_run=dry_run)

    if json_output:
        print(
            json.dumps(
                {"results": results, "synced_sectors": affected_sectors},
                indent=2,
            )
        )
    else:
        for r in results:
            line = f"{r['action']:>14}: {r['path']}"
            if r.get("reason"):
                line += f"  ({r['reason']})"
            print(line)
        if affected_sectors:
            print(f"Synced sectors: {', '.join(affected_sectors)}")
    return 0
