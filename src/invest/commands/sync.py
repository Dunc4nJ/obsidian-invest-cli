"""`invest sync` — regenerate managed sections of MOC files from folder reality."""

import difflib
from dataclasses import dataclass
from pathlib import Path

from .. import vault as vault_mod
from ..frontmatter import parse, render
from ..moc import replace_managed_sections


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


def _update_file(
    path: Path, updates: dict[str, list[str]], dry_run: bool
) -> Change | None:
    """Read file, apply managed-section updates, write back if changed.

    Returns a Change record describing the diff, or None if the rendered
    output is identical to the file on disk.

    Compares the full rendered output (not just body) so that frontmatter
    normalization (e.g., un-wrapping over-wide YAML lines from a prior buggy
    sync) is also picked up.
    """
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    fm, body = parse(text)
    new_body = replace_managed_sections(body, updates)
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
    """
    sector_dir = vault_mod.sector_path(vault, sector)
    moc_path = sector_dir / f"moc - {sector}.md"

    company_links: list[str] = []
    ticker_dirs: list[Path] = []
    for d in sorted(sector_dir.iterdir()):
        if not d.is_dir() or d.name == "Research" or d.name.startswith("."):
            continue
        if (d / f"{d.name}.md").is_file():
            company_links.append(d.name)
            ticker_dirs.append(d)

    if extra_companies:
        for name in extra_companies:
            if name not in company_links:
                company_links.append(name)
        company_links.sort()

    research_dir = sector_dir / "Research"
    research = _list_md_stems(research_dir) if research_dir.is_dir() else []

    changes: list[Change] = []
    sector_change = _update_file(
        moc_path,
        {"Companies": company_links, "Research": research},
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
    changes: list[Change] = []
    if sector_filter:
        changes.extend(sync_sector(vault, sector_filter, dry_run))
    else:
        for d in sorted(inv.iterdir()):
            if d.is_dir() and d.name != "Frameworks" and not d.name.startswith("."):
                if (d / f"moc - {d.name}.md").is_file():
                    changes.extend(sync_sector(vault, d.name, dry_run))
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
