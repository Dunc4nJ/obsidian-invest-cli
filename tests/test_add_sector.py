"""Tests for `invest add-sector`."""

from pathlib import Path

import pytest

from invest.commands.add_sector import SectorSpec, run, sector_stub, validate
from invest.frontmatter import parse


def _spec(name: str = "Robotics", description: str | None = None) -> SectorSpec:
    return SectorSpec(name=name, description=description)


def test_sector_stub_has_required_frontmatter() -> None:
    text = sector_stub(_spec(description="Humanoid + industrial robotics."))
    fm, body = parse(text)
    assert fm["type"] == "moc"
    assert "created" in fm
    assert "Humanoid" in fm["description"]
    assert "# Robotics" in body
    assert "Humanoid + industrial robotics." in body
    assert "## Companies" in body
    assert "## Research" in body
    assert "_(none yet)_" in body


def test_sector_stub_without_description_uses_default() -> None:
    text = sector_stub(_spec())
    fm, body = parse(text)
    assert fm["description"] == "Navigation hub for Robotics."
    assert "# Robotics" in body
    assert "## Companies" in body
    assert "## Research" in body


def test_create_new_sector(temp_vault: Path) -> None:
    run([_spec(description="Humanoid + industrial robotics.")], temp_vault, dry_run=False, json_output=False)
    folder = temp_vault / "Investing" / "Robotics"
    moc = folder / "moc - Robotics.md"
    research = folder / "Research"
    assert folder.is_dir()
    assert moc.is_file()
    assert research.is_dir()
    fm, _ = parse(moc.read_text())
    assert fm["type"] == "moc"


def test_create_sector_idempotent_skip_when_complete(temp_vault: Path) -> None:
    # Photonics is pre-existing in the temp_vault fixture (folder + MOC + Research/)
    moc = temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    before = moc.read_text()
    run([_spec(name="Photonics")], temp_vault, dry_run=False, json_output=False)
    assert moc.read_text() == before


def test_create_sector_repair_missing_moc(temp_vault: Path) -> None:
    folder = temp_vault / "Investing" / "Robotics"
    folder.mkdir()
    (folder / "Research").mkdir()
    # No MOC
    run([_spec(name="Robotics")], temp_vault, dry_run=False, json_output=False)
    moc = folder / "moc - Robotics.md"
    assert moc.is_file()
    fm, _ = parse(moc.read_text())
    assert fm["type"] == "moc"


def test_create_sector_repair_missing_research_dir(temp_vault: Path) -> None:
    folder = temp_vault / "Investing" / "Robotics"
    folder.mkdir()
    (folder / "moc - Robotics.md").write_text(
        "---\ntype: moc\n---\n\n# Robotics\n\n## Companies\n\n_(none)_\n",
        encoding="utf-8",
    )
    # No Research/
    run([_spec(name="Robotics")], temp_vault, dry_run=False, json_output=False)
    assert (folder / "Research").is_dir()


@pytest.mark.parametrize("bad_name", ["", "Bad:Sector", "a/b", "Frameworks", "Research"])
def test_invalid_sector_name_rejected(bad_name: str) -> None:
    with pytest.raises(ValueError):
        validate(_spec(name=bad_name))


def test_dry_run_writes_nothing(temp_vault: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run([_spec(name="Robotics")], temp_vault, dry_run=True, json_output=False)
    folder = temp_vault / "Investing" / "Robotics"
    assert not folder.exists()
    out = capsys.readouterr().out
    assert "would_create" in out


def test_batch_creates_multiple_sectors(temp_vault: Path) -> None:
    run(
        [_spec("Robotics"), _spec("Biotech"), _spec("Defense")],
        temp_vault,
        dry_run=False,
        json_output=False,
    )
    inv = temp_vault / "Investing"
    assert (inv / "Robotics" / "moc - Robotics.md").is_file()
    assert (inv / "Biotech" / "moc - Biotech.md").is_file()
    assert (inv / "Defense" / "moc - Defense.md").is_file()


def test_add_sector_updates_root_moc_sectors_list(temp_vault: Path) -> None:
    run([_spec("Robotics")], temp_vault, dry_run=False, json_output=False)
    root = (temp_vault / "Investing" / "moc - Investing.md").read_text()
    assert "[[moc - Robotics]]" in root
    # Existing sectors still listed
    for s in ["Photonics", "Drones", "Critical Minerals", "Compute"]:
        assert f"[[moc - {s}]]" in root


def test_add_sector_does_not_touch_other_sector_mocs(temp_vault: Path) -> None:
    photonics_moc = temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    before = photonics_moc.read_text()
    before_mtime = photonics_moc.stat().st_mtime_ns
    run([_spec("Robotics")], temp_vault, dry_run=False, json_output=False)
    assert photonics_moc.read_text() == before
    assert photonics_moc.stat().st_mtime_ns == before_mtime


def test_add_sector_fail_fast_on_invalid_spec_no_partial_writes(temp_vault: Path) -> None:
    specs = [
        _spec("Robotics"),  # valid
        _spec("Frameworks"),  # invalid: reserved name
    ]
    with pytest.raises(ValueError):
        run(specs, temp_vault, dry_run=False, json_output=False)
    assert not (temp_vault / "Investing" / "Robotics").exists()


def test_add_sector_batch_rejects_duplicate_names(temp_vault: Path) -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        run(
            [_spec("Robotics"), _spec("Robotics")],
            temp_vault,
            dry_run=False,
            json_output=False,
        )
    assert not (temp_vault / "Investing" / "Robotics").exists()


def test_no_tmp_files_left_behind(temp_vault: Path) -> None:
    run([_spec("Robotics")], temp_vault, dry_run=False, json_output=False)
    assert list(temp_vault.rglob("*.tmp")) == []


def test_dry_run_shows_root_moc_diff(temp_vault: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run([_spec("Robotics")], temp_vault, dry_run=True, json_output=False)
    out = capsys.readouterr().out
    # New entry would appear in root MOC under ## Sectors
    assert "would also change" in out
    assert "moc - Investing.md" in out
    assert "+- [[moc - Robotics]]" in out
