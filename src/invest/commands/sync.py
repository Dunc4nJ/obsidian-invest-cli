"""`invest sync` — regenerate managed sections of MOC files from folder reality."""

from pathlib import Path

from .. import vault as vault_mod
from ..frontmatter import parse, render
from ..moc import replace_managed_sections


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


def _update_file(path: Path, updates: dict[str, list[str]], dry_run: bool) -> bool:
    """Read file, apply managed-section updates, write back if changed.

    Returns True if file changed (or would change in dry-run).

    Compares the full rendered output (not just body) so that frontmatter
    normalization (e.g., un-wrapping over-wide YAML lines from a prior buggy
    sync) is also picked up.
    """
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8")
    fm, body = parse(text)
    new_body = replace_managed_sections(body, updates)
    new_text = render(fm, new_body)
    if new_text == text:
        return False
    if not dry_run:
        _write_atomic(path, new_text)
    return True


def sync_hub(ticker_folder: Path, dry_run: bool) -> bool:
    """Update <ticker folder>/<Hub Name>.md ## Notes section.

    Hub file is named the same as the folder (e.g., 'Lumentum (LITE).md').
    """
    hub_name = ticker_folder.name
    hub_path = ticker_folder / f"{hub_name}.md"
    if not hub_path.is_file():
        return False
    notes = _list_md_stems(ticker_folder, exclude={hub_name})
    return _update_file(hub_path, {"Notes": notes}, dry_run)


def sync_sector(vault: Path, sector: str, dry_run: bool) -> bool:
    """Update Investing/<sector>/moc - <sector>.md ## Companies + ## Research.

    Also syncs every ticker hub inside the sector.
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

    research_dir = sector_dir / "Research"
    research = _list_md_stems(research_dir) if research_dir.is_dir() else []

    changed = _update_file(
        moc_path,
        {"Companies": company_links, "Research": research},
        dry_run,
    )
    for d in ticker_dirs:
        if sync_hub(d, dry_run):
            changed = True
    return changed


def sync_root(vault: Path, dry_run: bool) -> bool:
    """Update Investing/moc - Investing.md ## Frameworks + ## Sectors."""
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

    return _update_file(
        moc_path,
        {"Frameworks": frameworks, "Sectors": sectors},
        dry_run,
    )


def run(vault: Path, sector_filter: str | None, dry_run: bool) -> int:
    inv = vault_mod.investing_root(vault)
    if sector_filter:
        sync_sector(vault, sector_filter, dry_run)
    else:
        for d in sorted(inv.iterdir()):
            if d.is_dir() and d.name != "Frameworks" and not d.name.startswith("."):
                if (d / f"moc - {d.name}.md").is_file():
                    sync_sector(vault, d.name, dry_run)
    sync_root(vault, dry_run)
    prefix = "[DRY-RUN] " if dry_run else ""
    print(f"{prefix}Sync complete.")
    return 0
