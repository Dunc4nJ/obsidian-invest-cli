"""`invest sync` — regenerate managed sections of MOC files from folder reality."""

import difflib
from dataclasses import dataclass
from pathlib import Path

from .. import vault as vault_mod
from ..frontmatter import parse, render
from ..moc import replace_grouped_section, replace_managed_sections


@dataclass
class Change:
    """A pending or applied edit to a single managed file."""

    path: Path
    before: str
    after: str

    def diff(self, n_context: int = 3, *, vault: Path | None = None) -> str:
        """Unified diff suitable for printing in dry-run output."""
        label = str(self.path.relative_to(vault)) if vault else str(self.path)
        return "".join(
            difflib.unified_diff(
                self.before.splitlines(keepends=True),
                self.after.splitlines(keepends=True),
                fromfile=label,
                tofile=label,
                n=n_context,
            )
        )


@dataclass
class SubsectorValidationError:
    """Raised when a hub MOC declares a subsector not in its sector's allowed list."""

    hub_path: Path  # absolute path to the hub MOC file
    sector: str
    bad_value: str
    allowed: list[str]
    suggestion: str | None  # closest match via difflib, or None


def _list_md_stems(folder: Path, exclude: set[str] | None = None) -> list[str]:
    """Return sorted list of .md filenames (without extension) in folder."""
    exclude = exclude or set()
    return sorted(
        p.stem
        for p in folder.glob("*.md")
        if p.is_file() and p.stem not in exclude and not p.name.startswith(".")
    )


def _write_atomic(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def parse_subsectors_from_sector_moc(moc_path: Path) -> list[str] | None:
    """Read the `subsectors:` list from a sector MOC's frontmatter.

    Returns None if absent or empty (sync renders flat for that sector).
    Returns the list (preserving declared order) if present.
    """
    if not moc_path.is_file():
        return None
    text = moc_path.read_text(encoding="utf-8")
    fm, _ = parse(text)
    raw = fm.get("subsectors")
    if not raw or not isinstance(raw, list):
        return None
    return [str(x) for x in raw]


def read_hub_subsectors(hub_path: Path) -> list[str]:
    """Read the `subsectors:` list from a ticker hub's frontmatter.

    Returns [] if absent — the hub will land in `### Uncategorized` if its
    parent sector has subsector grouping enabled.
    """
    if not hub_path.is_file():
        return []
    text = hub_path.read_text(encoding="utf-8")
    fm, _ = parse(text)
    raw = fm.get("subsectors", [])
    if not raw or not isinstance(raw, list):
        return []
    return [str(x) for x in raw]


def validate_subsectors(
    vault: Path, sector: str
) -> list[SubsectorValidationError]:
    """Walk every hub in `sector`, collect errors for unknown subsector values.

    Returns [] if the sector has no `subsectors:` declared (validation skipped)
    or if every hub's subsectors are in the allowed list.
    """
    sector_dir = vault_mod.sector_path(vault, sector)
    moc_path = sector_dir / f"moc - {sector}.md"
    allowed = parse_subsectors_from_sector_moc(moc_path)
    if not allowed:
        return []
    allowed_set = set(allowed)

    errors: list[SubsectorValidationError] = []
    for d in sorted(sector_dir.iterdir()):
        if not d.is_dir() or d.name == "Research" or d.name.startswith("."):
            continue
        hub_path = d / f"{d.name}.md"
        if not hub_path.is_file():
            continue
        for sub in read_hub_subsectors(hub_path):
            if sub not in allowed_set:
                matches = difflib.get_close_matches(sub, allowed, n=1, cutoff=0.6)
                errors.append(
                    SubsectorValidationError(
                        hub_path=hub_path,
                        sector=sector,
                        bad_value=sub,
                        allowed=allowed,
                        suggestion=matches[0] if matches else None,
                    )
                )
    return errors


def format_validation_error(
    err: SubsectorValidationError, vault: Path
) -> str:
    """Multi-line, copy-pasteable error message per the CLAUDE.md spec."""
    rel_hub = err.hub_path.relative_to(vault)
    moc_path = err.hub_path.parent.parent / f"moc - {err.sector}.md"
    rel_moc = moc_path.relative_to(vault)

    lines = [
        f"Error: {rel_hub} uses",
        f"  subsector '{err.bad_value}' which is not in {err.sector}'s allowed list.",
        "",
        f"Allowed subsectors for {err.sector}:",
    ]
    for a in err.allowed:
        lines.append(f"  - {a}")
    lines.append("")
    if err.suggestion:
        lines.append(f"Did you mean '{err.suggestion}'?")
        lines.append("")
    lines.extend(
        [
            "Fix options:",
            "  1. Edit the hub:",
            f"     vim '{rel_hub}'",
            f"  2. Add '{err.bad_value}' to the allowed list:",
            f"     vim '{rel_moc}'  (extend subsectors:)",
        ]
    )
    return "\n".join(lines)


# A managed section value is either:
#   - list[str]                            → flat alphabetical bullets
#   - list[tuple[str, list[str]]]          → grouped H3 sub-sections (one tuple per group)
SectionValue = list[str] | list[tuple[str, list[str]]]


def _is_grouped_value(value: SectionValue) -> bool:
    """A value with a tuple as its first element is grouped; otherwise flat.

    An empty list is treated as flat (we have no other signal). For empty
    grouped sections, callers should pass an empty groups list anyway.
    """
    return bool(value) and isinstance(value[0], tuple)


def _update_file(
    path: Path,
    updates: dict[str, SectionValue],
    dry_run: bool,
) -> Change | None:
    """Read file, apply managed-section updates, write back if changed.

    Each update value is type-discriminated:
      - list[str]                       → flat section (replace_managed_sections)
      - list[tuple[str, list[str]]]     → grouped section (replace_grouped_section)

    Returns a Change record describing the diff, or None if the rendered
    output is identical to the file on disk.
    """
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    fm, body = parse(text)
    new_body = body
    for heading, value in updates.items():
        if _is_grouped_value(value):
            new_body = replace_grouped_section(new_body, heading, value)  # type: ignore[arg-type]
        else:
            new_body = replace_managed_sections(new_body, {heading: value})  # type: ignore[arg-type]
    new_text = render(fm, new_body)
    if new_text == text:
        return None
    if not dry_run:
        _write_atomic(path, new_text)
    return Change(path=path, before=text, after=new_text)


def sync_hub(ticker_folder: Path, dry_run: bool) -> list[Change]:
    """Update <ticker folder>/<Hub Name>.md ## Notes section.

    Hub file is named the same as the folder (e.g., 'Lumentum (LITE).md').
    Returns the list of Change records (0 or 1 element).
    """
    hub_name = ticker_folder.name
    hub_path = ticker_folder / f"{hub_name}.md"
    if not hub_path.is_file():
        return []
    notes = _list_md_stems(ticker_folder, exclude={hub_name})
    change = _update_file(hub_path, {"Notes": notes}, dry_run)
    return [change] if change else []


def sync_sector(
    vault: Path,
    sector: str,
    dry_run: bool,
    extra_companies: list[str] | None = None,
) -> list[Change]:
    """Update Investing/<sector>/moc - <sector>.md ## Companies + ## Research.

    Also syncs every ticker hub inside the sector. Returns the union of
    Change records from the sector MOC and each hub.

    `extra_companies` are folder names that are pending creation but not yet
    on disk — used by `add_ticker` in dry-run mode to preview the post-write
    state rather than the pre-write disk state. They're merged into the
    on-disk company list and re-sorted.

    If the sector MOC declares `subsectors:` in its frontmatter, `## Companies`
    renders as grouped H3 sub-sections (one per declared subsector + an
    `### Uncategorized` bottom bucket if any hub lacks `subsectors:`). Otherwise
    it renders as a flat alphabetical list (backwards-compatible behavior).
    """
    sector_dir = vault_mod.sector_path(vault, sector)
    moc_path = sector_dir / f"moc - {sector}.md"

    # Walk on-disk ticker folders and capture each hub's subsectors (if any).
    company_links: list[str] = []
    ticker_dirs: list[Path] = []
    company_subs: dict[str, list[str]] = {}
    for d in sorted(sector_dir.iterdir()):
        if not d.is_dir() or d.name == "Research" or d.name.startswith("."):
            continue
        hub_path = d / f"{d.name}.md"
        if hub_path.is_file():
            company_links.append(d.name)
            ticker_dirs.append(d)
            company_subs[d.name] = read_hub_subsectors(hub_path)

    if extra_companies:
        for name in extra_companies:
            if name not in company_links:
                company_links.append(name)
                # Pending hubs aren't on disk yet — treat as Uncategorized
                # for the dry-run preview. The actual create will set their
                # subsectors via the hub stub.
                company_subs[name] = []
        company_links.sort()

    # Decide rendering mode based on sector MOC frontmatter.
    allowed_subsectors = parse_subsectors_from_sector_moc(moc_path)
    companies_value: SectionValue
    if allowed_subsectors:
        groups: list[tuple[str, list[str]]] = []
        for sub in allowed_subsectors:
            members = sorted(
                name for name in company_links if sub in company_subs.get(name, [])
            )
            groups.append((sub, members))
        uncategorized = sorted(
            name for name in company_links if not company_subs.get(name)
        )
        if uncategorized:
            groups.append(("Uncategorized", uncategorized))
        companies_value = groups
    else:
        companies_value = company_links

    research_dir = sector_dir / "Research"
    research = _list_md_stems(research_dir) if research_dir.is_dir() else []

    changes: list[Change] = []
    sector_change = _update_file(
        moc_path,
        {"Companies": companies_value, "Research": research},
        dry_run,
    )
    if sector_change:
        changes.append(sector_change)
    for d in ticker_dirs:
        changes.extend(sync_hub(d, dry_run))
    return changes


def sync_root(
    vault: Path,
    dry_run: bool,
    extra_sectors: list[str] | None = None,
) -> list[Change]:
    """Update Investing/moc - Investing.md ## Frameworks + ## Sectors.

    `extra_sectors` are sector names pending creation but not yet on disk —
    used by `add_sector` in dry-run mode to preview post-write state. Each
    name is converted to its MOC stem (`moc - <name>`) before merging.
    """
    inv = vault_mod.investing_root(vault)
    moc_path = inv / "moc - Investing.md"

    frameworks_dir = inv / "Frameworks"
    frameworks = _list_md_stems(frameworks_dir) if frameworks_dir.is_dir() else []

    sectors: list[str] = []
    for d in sorted(inv.iterdir()):
        if d.is_dir() and d.name != "Frameworks" and not d.name.startswith("."):
            sec_moc = d / f"moc - {d.name}.md"
            if sec_moc.is_file():
                sectors.append(sec_moc.stem)  # "moc - Photonics"

    if extra_sectors:
        for name in extra_sectors:
            stem = f"moc - {name}"
            if stem not in sectors:
                sectors.append(stem)
        sectors.sort()

    change = _update_file(
        moc_path,
        {"Frameworks": frameworks, "Sectors": sectors},
        dry_run,
    )
    return [change] if change else []


def _format_dry_run_report(changes: list[Change], vault: Path) -> str:
    if not changes:
        return "[DRY-RUN] No changes."
    lines = [f"[DRY-RUN] {len(changes)} file(s) would change:", ""]
    for c in changes:
        lines.append(c.diff(vault=vault))
    lines.append(f"[DRY-RUN] Sync complete ({len(changes)} change(s) pending).")
    return "\n".join(lines)


def run(vault: Path, sector_filter: str | None, dry_run: bool) -> int:
    inv = vault_mod.investing_root(vault)

    # Discover sectors to process.
    if sector_filter:
        sectors_to_sync = [sector_filter]
    else:
        sectors_to_sync = []
        for d in sorted(inv.iterdir()):
            if d.is_dir() and d.name != "Frameworks" and not d.name.startswith("."):
                if (d / f"moc - {d.name}.md").is_file():
                    sectors_to_sync.append(d.name)

    # Validate subsectors across ALL sectors before doing any sync work.
    # Collect every error, then either abort with the full report or proceed.
    all_errors: list[SubsectorValidationError] = []
    for sector in sectors_to_sync:
        all_errors.extend(validate_subsectors(vault, sector))

    if all_errors:
        for err in all_errors:
            print(format_validation_error(err, vault))
            print()
        n = len(all_errors)
        plural = "s" if n != 1 else ""
        print(f"{n} error{plural} found. Sync aborted; no MOC files modified.")
        return 1

    # No validation errors — proceed with the actual sync.
    changes: list[Change] = []
    for sector in sectors_to_sync:
        changes.extend(sync_sector(vault, sector, dry_run))
    changes.extend(sync_root(vault, dry_run))

    if dry_run:
        print(_format_dry_run_report(changes, vault))
    else:
        n = len(changes)
        if n == 0:
            print("Sync complete (no changes).")
        else:
            print(f"Sync complete ({n} change(s) written).")
    return 0
