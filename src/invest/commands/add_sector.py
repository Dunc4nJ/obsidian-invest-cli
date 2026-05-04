"""`invest add-sector` — atomic sector folder + MOC + Research/ creation."""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .. import naming, vault as vault_mod
from ..frontmatter import render
from . import sync as sync_cmd


@dataclass
class SectorSpec:
    name: str
    description: str | None = None


def sector_stub(spec: SectorSpec) -> str:
    fm_description = (
        spec.description
        if spec.description
        else f"Navigation hub for {spec.name}."
    )
    fm = {
        "created": date.today(),
        "description": fm_description,
        "type": "moc",
    }
    body_parts = [
        "",
        f"# {spec.name}",
        "",
    ]
    if spec.description:
        body_parts.extend([spec.description, ""])
    body_parts.extend(
        [
            "## Companies",
            "",
            "_(none yet)_",
            "",
            "## Research",
            "",
            "_(none yet)_",
            "",
        ]
    )
    return render(fm, "\n".join(body_parts))


def validate(spec: SectorSpec) -> None:
    if not naming.is_valid_sector_name(spec.name):
        raise ValueError(f"Invalid sector name: {spec.name!r}")


def _write_atomic(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def create_one(spec: SectorSpec, vault: Path, dry_run: bool) -> dict:
    inv = vault_mod.investing_root(vault)
    folder = inv / spec.name
    moc = folder / f"moc - {spec.name}.md"
    research = folder / "Research"
    rel_folder = str(folder.relative_to(vault))

    folder_exists = folder.is_dir()
    moc_exists = moc.is_file()
    research_exists = research.is_dir()

    if folder_exists and moc_exists and research_exists:
        return {
            "name": spec.name,
            "action": "skipped",
            "path": rel_folder,
            "reason": "folder exists",
        }

    if folder_exists:
        # Repair case: folder there but MOC and/or Research/ missing
        missing = []
        if not moc_exists:
            missing.append("MOC")
        if not research_exists:
            missing.append("Research/")
        reason = f"wrote missing: {', '.join(missing)}"
        if dry_run:
            return {
                "name": spec.name,
                "action": "would_repair",
                "path": rel_folder,
                "reason": reason.replace("wrote", "would write"),
            }
        if not research_exists:
            research.mkdir()
        if not moc_exists:
            _write_atomic(moc, sector_stub(spec))
        return {
            "name": spec.name,
            "action": "repaired",
            "path": rel_folder,
            "reason": reason,
        }

    if dry_run:
        return {
            "name": spec.name,
            "action": "would_create",
            "path": rel_folder,
        }
    folder.mkdir(parents=True)
    research.mkdir()
    _write_atomic(moc, sector_stub(spec))
    return {
        "name": spec.name,
        "action": "created",
        "path": rel_folder,
    }


def run(specs: list[SectorSpec], vault: Path, dry_run: bool, json_output: bool) -> int:
    # Validate all specs before any writes (fail fast)
    for s in specs:
        validate(s)

    # Reject duplicate sector names within the same batch
    seen: dict[str, int] = {}
    for i, s in enumerate(specs):
        if s.name in seen:
            raise ValueError(
                f"Duplicate sector spec for {s.name!r}: "
                f"specs[{seen[s.name]}] and specs[{i}]"
            )
        seen[s.name] = i

    results = [create_one(s, vault, dry_run) for s in specs]

    mutating_actions = {"created", "repaired", "would_create", "would_repair"}
    something_changed = any(r["action"] in mutating_actions for r in results)

    # In dry-run mode, the new sector folder doesn't exist on disk yet, so a
    # plain sync_root call would compute its diff against the pre-creation
    # state. Pass the pending names as `extra_sectors` so the preview shows
    # the post-creation state — what the user would actually get.
    extra_sectors = (
        [s.name for s, r in zip(specs, results) if r["action"] in mutating_actions]
        if dry_run
        else None
    )

    diffs: list[sync_cmd.Change] = []
    if something_changed:
        diffs = sync_cmd.sync_root(vault, dry_run=dry_run, extra_sectors=extra_sectors)

    if json_output:
        payload: dict = {
            "results": results,
            "synced_root": something_changed,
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
        if dry_run and diffs:
            print()
            print(f"[DRY-RUN] {len(diffs)} file(s) would also change:")
            print()
            for c in diffs:
                print(c.diff(vault=vault))
    return 0
