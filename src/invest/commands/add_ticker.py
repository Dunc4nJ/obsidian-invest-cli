"""`invest add-ticker` — atomic ticker folder + hub MOC creation."""

import difflib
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
    # Optional list of subsectors. If provided, every value must be in the
    # parent sector MOC's `subsectors:` allowed list (validated at create time).
    # If omitted, the new hub renders under `### Uncategorized` until a
    # subsectors: field is added.
    subsectors: list[str] | None = None

    def __post_init__(self) -> None:
        # Defensive coercion for batch JSON: a single string `"Lasers"` is
        # accepted and promoted to `["Lasers"]`. This guards against the
        # silent-bug case where iterating a bare string would walk characters.
        # Anything else non-list non-None is a hard error.
        if self.subsectors is None or isinstance(self.subsectors, list):
            return
        if isinstance(self.subsectors, str):
            self.subsectors = [self.subsectors]
            return
        raise TypeError(
            f"subsectors must be a list[str] or a single string, "
            f"got {type(self.subsectors).__name__}: {self.subsectors!r}"
        )


def hub_stub(spec: TickerSpec) -> str:
    fm_description = (
        f"{spec.name} ({spec.ticker}) — {spec.description}"
        if spec.description
        else f"{spec.name} ({spec.ticker}) — hub"
    )
    fm: dict = {
        # Pass the date object (not .isoformat()) so YAML emits it as an
        # unquoted date literal, matching the rest of the vault.
        "created": date.today(),
        "description": fm_description,
        "type": "moc",
    }
    if spec.subsectors:
        # Materialize a fresh list so callers can't mutate the spec after rendering.
        fm["subsectors"] = list(spec.subsectors)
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
    sector_dir = vault_mod.sector_path(vault, spec.sector)  # raises if missing

    if spec.subsectors:
        moc_path = sector_dir / f"moc - {spec.sector}.md"
        allowed = sync_cmd.parse_subsectors_from_sector_moc(moc_path)
        if not allowed:
            raise ValueError(
                f"Cannot use --subsectors: sector '{spec.sector}' has no subsectors "
                f"declared in {moc_path.name}. Add a 'subsectors:' list to that "
                f"file's frontmatter first, or omit --subsectors (the hub will land "
                f"in ### Uncategorized until categorized)."
            )
        allowed_set = set(allowed)
        bad = [s for s in spec.subsectors if s not in allowed_set]
        if not bad:
            return
        # Build a message in the spirit of the sync error format, adapted for
        # add-ticker (the hub doesn't exist on disk yet).
        allowed_block = "\n".join(f"  - {a}" for a in allowed)
        suggestion_lines: list[str] = []
        for b in bad:
            m = difflib.get_close_matches(b, allowed, n=1, cutoff=0.6)
            if m:
                suggestion_lines.append(f"  '{b}' → did you mean '{m[0]}'?")
        suggestion_block = (
            "\n\nSuggestions:\n" + "\n".join(suggestion_lines)
            if suggestion_lines
            else ""
        )
        raise ValueError(
            f"Invalid subsector(s) for {spec.sector}: {bad}\n\n"
            f"Allowed subsectors for {spec.sector}:\n{allowed_block}"
            f"{suggestion_block}\n\n"
            f"Fix: pick from the allowed list, or extend it in {moc_path.name}."
        )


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

    # Reject duplicate folder targets within the same batch.
    # Two specs with the same (sector, folder_name) would race to create the
    # same directory and silently overwrite each other's hub MOCs.
    seen: dict[tuple[str, str], int] = {}
    for i, s in enumerate(specs):
        key = (s.sector, naming.folder_name(s.name, s.ticker))
        if key in seen:
            raise ValueError(
                f"Duplicate spec for {key[0]}/{key[1]}: "
                f"specs[{seen[key]}] and specs[{i}]"
            )
        seen[key] = i

    results = [create_one(s, vault, dry_run) for s in specs]

    # Only sync sectors where something was actually created or repaired.
    # If every spec was a no-op skip, leave existing MOCs untouched —
    # respects user/agent edits to those files.
    mutating_actions = {"created", "repaired", "would_create", "would_repair"}
    affected_sectors = sorted(
        {s.sector for s, r in zip(specs, results) if r["action"] in mutating_actions}
    )

    # In dry-run mode, ticker folders pending creation aren't on disk yet,
    # so sync_sector wouldn't include them in its computed company list.
    # Pass them as extra_companies per sector to surface a faithful preview.
    extra_companies_by_sector: dict[str, list[str]] = {}
    if dry_run:
        for s, r in zip(specs, results):
            if r["action"] in mutating_actions:
                extra_companies_by_sector.setdefault(s.sector, []).append(
                    naming.folder_name(s.name, s.ticker)
                )

    diffs: list[sync_cmd.Change] = []
    if affected_sectors:
        for sector in affected_sectors:
            diffs.extend(
                sync_cmd.sync_sector(
                    vault,
                    sector,
                    dry_run=dry_run,
                    extra_companies=extra_companies_by_sector.get(sector),
                )
            )
        diffs.extend(sync_cmd.sync_root(vault, dry_run=dry_run))

    if json_output:
        payload: dict = {
            "results": results,
            "synced_sectors": affected_sectors,
        }
        if dry_run and diffs:
            payload["diffs"] = [
                {"path": str(c.path.relative_to(vault)), "diff": c.diff(vault=vault)}
                for c in diffs
            ]
        print(json.dumps(payload, indent=2))
    else:
        for r in results:
            line = f"{r['action']:>14}: {r['path']}"
            if r.get("reason"):
                line += f"  ({r['reason']})"
            print(line)
        if affected_sectors:
            print(f"Synced sectors: {', '.join(affected_sectors)}")
        if dry_run and diffs:
            print()
            print(f"[DRY-RUN] {len(diffs)} file(s) would also change:")
            print()
            for c in diffs:
                print(c.diff(vault=vault))
    return 0
