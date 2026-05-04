"""Tests for `invest sync`."""

from pathlib import Path

import pytest

from invest.commands.add_ticker import TickerSpec
from invest.commands.add_ticker import run as add_run
from invest.commands.sync import Change, run as sync_run
from invest.commands.sync import sync_hub, sync_root, sync_sector


def _add(temp_vault: Path, ticker: str, name: str, sector: str = "Photonics") -> None:
    add_run(
        [TickerSpec(ticker=ticker, name=name, sector=sector)],
        temp_vault,
        dry_run=False,
        json_output=False,
    )


def test_sync_hub_lists_notes_and_excludes_self(temp_vault: Path) -> None:
    _add(temp_vault, "LITE", "Lumentum")
    folder = temp_vault / "Investing" / "Photonics" / "Lumentum (LITE)"
    note = folder / "2026-Q2 earnings - 800G ramp ahead of guide.md"
    note.write_text(
        "---\ntype: earnings\n---\n# Earnings notes\n",
        encoding="utf-8",
    )
    sync_hub(folder, dry_run=False)
    hub_text = (folder / "Lumentum (LITE).md").read_text()
    assert "[[2026-Q2 earnings - 800G ramp ahead of guide]]" in hub_text
    # Hub does NOT list itself
    assert "[[Lumentum (LITE)]]" not in hub_text


def test_sync_hub_missing_hub_returns_empty(temp_vault: Path) -> None:
    folder = temp_vault / "Investing" / "Photonics" / "Lumentum (LITE)"
    folder.mkdir(parents=True)
    # No hub written
    assert sync_hub(folder, dry_run=False) == []


def test_sync_sector_companies_alphabetical(temp_vault: Path) -> None:
    _add(temp_vault, "LITE", "Lumentum")
    _add(temp_vault, "AVGO", "Broadcom")
    _add(temp_vault, "COHR", "Coherent")
    moc = (
        temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    ).read_text()
    # Alphabetical by folder name (Broadcom, Coherent, Lumentum)
    pos_b = moc.index("Broadcom (AVGO)")
    pos_c = moc.index("Coherent (COHR)")
    pos_l = moc.index("Lumentum (LITE)")
    assert pos_b < pos_c < pos_l


def test_sync_sector_research_lists_research_md(temp_vault: Path) -> None:
    research = temp_vault / "Investing" / "Photonics" / "Research"
    (research / "Goldman 2026 cheat sheet.md").write_text("# x\n")
    sync_sector(temp_vault, "Photonics", dry_run=False)
    moc = (
        temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    ).read_text()
    assert "[[Goldman 2026 cheat sheet]]" in moc


def test_sync_root_lists_sectors_and_frameworks(temp_vault: Path) -> None:
    fw = temp_vault / "Investing" / "Frameworks" / "SJ asymmetric framework.md"
    fw.write_text("# x\n")
    sync_root(temp_vault, dry_run=False)
    moc = (temp_vault / "Investing" / "moc - Investing.md").read_text()
    assert "[[SJ asymmetric framework]]" in moc
    for s in ["Photonics", "Drones", "Critical Minerals", "Compute"]:
        assert f"[[moc - {s}]]" in moc


def test_sync_preserves_intro_paragraph(temp_vault: Path) -> None:
    _add(temp_vault, "LITE", "Lumentum")
    moc = (
        temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    ).read_text()
    assert "Sector description for Photonics." in moc


def test_sync_preserves_custom_h2(temp_vault: Path) -> None:
    moc_path = temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    text = moc_path.read_text()
    text += "\n## My Watch List\n\nNVDA, AVGO when cheap.\n"
    moc_path.write_text(text)
    _add(temp_vault, "LITE", "Lumentum")
    out = moc_path.read_text()
    assert "## My Watch List" in out
    assert "NVDA, AVGO when cheap." in out
    assert "[[Lumentum (LITE)]]" in out


def test_sync_dry_run_writes_nothing(temp_vault: Path) -> None:
    _add(temp_vault, "LITE", "Lumentum")
    folder = temp_vault / "Investing" / "Photonics" / "Lumentum (LITE)"
    note = folder / "earnings.md"
    note.write_text("# x\n")
    hub_before = (folder / "Lumentum (LITE).md").read_text()
    sync_hub(folder, dry_run=True)
    hub_after = (folder / "Lumentum (LITE).md").read_text()
    assert hub_before == hub_after


def test_sync_filter_by_sector(temp_vault: Path) -> None:
    # Add a ticker in Compute too
    add_run(
        [TickerSpec("NVDA", "Nvidia", "Compute")],
        temp_vault,
        dry_run=False,
        json_output=False,
    )
    # Now manually add a research note in Drones (without using add-ticker)
    (
        temp_vault
        / "Investing"
        / "Drones"
        / "Research"
        / "drone test note.md"
    ).write_text("# x\n")
    # Sync only Photonics
    sync_run(temp_vault, sector_filter="Photonics", dry_run=False)
    drones_moc = (
        temp_vault / "Investing" / "Drones" / "moc - Drones.md"
    ).read_text()
    # Drones MOC should NOT have the new research listed (we filtered to Photonics)
    assert "[[drone test note]]" not in drones_moc


def test_sync_full_picks_up_everything(temp_vault: Path) -> None:
    (
        temp_vault
        / "Investing"
        / "Drones"
        / "Research"
        / "drone test note.md"
    ).write_text("# x\n")
    sync_run(temp_vault, sector_filter=None, dry_run=False)
    drones_moc = (
        temp_vault / "Investing" / "Drones" / "moc - Drones.md"
    ).read_text()
    assert "[[drone test note]]" in drones_moc


def test_sync_idempotent(temp_vault: Path) -> None:
    _add(temp_vault, "LITE", "Lumentum")
    once = (
        temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    ).read_text()
    sync_run(temp_vault, sector_filter=None, dry_run=False)
    twice = (
        temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    ).read_text()
    assert once == twice


def test_sync_repair_after_manual_note_drop(temp_vault: Path) -> None:
    """Drop a note into a ticker folder without going through add-ticker.
    Sync should pick it up in the hub Notes."""
    _add(temp_vault, "LITE", "Lumentum")
    folder = temp_vault / "Investing" / "Photonics" / "Lumentum (LITE)"
    (folder / "manually-dropped-note.md").write_text("# x\n")
    sync_run(temp_vault, sector_filter=None, dry_run=False)
    hub = (folder / "Lumentum (LITE).md").read_text()
    assert "[[manually-dropped-note]]" in hub


def test_sync_handles_missing_hub_gracefully(temp_vault: Path) -> None:
    """A ticker folder without a hub MOC should be silently skipped (not crash).
    It also should not appear in sector ## Companies."""
    folder = temp_vault / "Investing" / "Photonics" / "Orphan (ORPH)"
    folder.mkdir(parents=True)
    (folder / "some note.md").write_text("# x\n")
    # Should not raise
    sync_run(temp_vault, sector_filter="Photonics", dry_run=False)
    moc = (
        temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    ).read_text()
    assert "[[Orphan (ORPH)]]" not in moc


# --- Dry-run output tests --------------------------------------------------


def test_dry_run_reports_no_changes_for_clean_vault(
    temp_vault: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fixture vault is in-sync at start; dry-run should report no changes."""
    sync_run(temp_vault, sector_filter=None, dry_run=True)
    out = capsys.readouterr().out
    assert "[DRY-RUN] No changes." in out


def test_dry_run_lists_changed_paths(
    temp_vault: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Drop a research note and verify dry-run output names the file + the new entry."""
    (
        temp_vault / "Investing" / "Photonics" / "Research" / "Goldman 2026 cheat sheet.md"
    ).write_text("# x\n")
    capsys.readouterr()  # discard fixture-time output
    sync_run(temp_vault, sector_filter="Photonics", dry_run=True)
    out = capsys.readouterr().out
    assert "would change" in out
    assert "moc - Photonics.md" in out
    assert "+- [[Goldman 2026 cheat sheet]]" in out


def test_dry_run_diff_format_has_unified_diff_headers(
    temp_vault: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Dry-run output should include unified-diff style --- / +++ headers."""
    (
        temp_vault / "Investing" / "Photonics" / "Research" / "note.md"
    ).write_text("# x\n")
    capsys.readouterr()
    sync_run(temp_vault, sector_filter="Photonics", dry_run=True)
    out = capsys.readouterr().out
    assert "--- " in out
    assert "+++ " in out
    assert "@@ " in out


def test_dry_run_clean_after_real_sync(
    temp_vault: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """After a real sync, a subsequent dry-run should report no changes
    (regression guard for content-aware comparison in _update_file)."""
    _add(temp_vault, "LITE", "Lumentum")
    capsys.readouterr()
    sync_run(temp_vault, sector_filter=None, dry_run=True)
    out = capsys.readouterr().out
    assert "[DRY-RUN] No changes." in out


def test_dry_run_makes_no_writes_but_reports(
    temp_vault: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Dry-run must not mutate disk even when changes exist."""
    research = temp_vault / "Investing" / "Photonics" / "Research"
    (research / "new note.md").write_text("# x\n")
    moc_path = temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    before_text = moc_path.read_text()
    before_mtime = moc_path.stat().st_mtime_ns
    capsys.readouterr()
    sync_run(temp_vault, sector_filter="Photonics", dry_run=True)
    out = capsys.readouterr().out
    assert "would change" in out
    assert moc_path.read_text() == before_text
    assert moc_path.stat().st_mtime_ns == before_mtime


def test_change_record_diff_method() -> None:
    c = Change(
        path=Path("/vault/Investing/moc - Investing.md"),
        before="A\nB\nC\n",
        after="A\nB2\nC\n",
    )
    diff = c.diff()
    assert "-B" in diff
    assert "+B2" in diff
    assert "moc - Investing.md" in diff


def test_change_record_diff_relative_to_vault() -> None:
    """diff(vault=...) should produce a vault-relative path label."""
    c = Change(
        path=Path("/vault/Investing/moc - Investing.md"),
        before="A\n",
        after="B\n",
    )
    diff = c.diff(vault=Path("/vault"))
    assert "Investing/moc - Investing.md" in diff
    assert "/vault/Investing" not in diff


def test_non_dry_run_reports_change_count(
    temp_vault: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Real sync should print 'change(s) written' summary."""
    (
        temp_vault / "Investing" / "Photonics" / "Research" / "note.md"
    ).write_text("# x\n")
    capsys.readouterr()
    sync_run(temp_vault, sector_filter="Photonics", dry_run=False)
    out = capsys.readouterr().out
    assert "change(s) written" in out


def test_non_dry_run_clean_vault_reports_no_changes(
    temp_vault: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sync_run(temp_vault, sector_filter=None, dry_run=False)
    out = capsys.readouterr().out
    assert "no changes" in out
