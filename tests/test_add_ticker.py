"""Tests for `invest add-ticker`."""

from pathlib import Path

import pytest

from invest.commands.add_ticker import TickerSpec, hub_stub, run, validate
from invest.frontmatter import parse


def _spec(ticker: str = "LITE", name: str = "Lumentum", sector: str = "Photonics",
          description: str | None = None) -> TickerSpec:
    return TickerSpec(ticker=ticker, name=name, sector=sector, description=description)


def test_hub_stub_has_required_frontmatter() -> None:
    text = hub_stub(_spec(description="lasers + transceivers"))
    fm, body = parse(text)
    assert fm["type"] == "moc"
    assert "created" in fm
    assert "Lumentum (LITE)" in fm["description"]
    assert "lasers + transceivers" in fm["description"]
    assert "# Lumentum (LITE)" in body
    assert "lasers + transceivers" in body
    assert "## Notes" in body
    assert "_(populated as notes are added)_" in body


def test_hub_stub_without_description() -> None:
    text = hub_stub(_spec())
    fm, body = parse(text)
    assert fm["description"] == "Lumentum (LITE) — hub"
    assert "## Notes" in body


def test_create_new_ticker(temp_vault: Path) -> None:
    run([_spec(description="lasers")], temp_vault, dry_run=False, json_output=False)
    folder = temp_vault / "Investing" / "Photonics" / "Lumentum (LITE)"
    hub = folder / "Lumentum (LITE).md"
    assert folder.is_dir()
    assert hub.is_file()
    fm, _ = parse(hub.read_text())
    assert fm["type"] == "moc"


def test_idempotent_skip_when_folder_exists(temp_vault: Path) -> None:
    folder = temp_vault / "Investing" / "Photonics" / "Lumentum (LITE)"
    folder.mkdir(parents=True)
    hub = folder / "Lumentum (LITE).md"
    hub.write_text("--- existing content ---\n# Hand-edited\n")
    run([_spec()], temp_vault, dry_run=False, json_output=False)
    # Hub content should NOT be overwritten
    assert hub.read_text() == "--- existing content ---\n# Hand-edited\n"


def test_repair_when_folder_exists_but_hub_missing(temp_vault: Path) -> None:
    folder = temp_vault / "Investing" / "Photonics" / "Lumentum (LITE)"
    folder.mkdir(parents=True)
    # No hub file
    run([_spec(description="lasers")], temp_vault, dry_run=False, json_output=False)
    hub = folder / "Lumentum (LITE).md"
    assert hub.is_file()


def test_invalid_sector_raises(temp_vault: Path) -> None:
    with pytest.raises(FileNotFoundError) as exc:
        validate(_spec(sector="Robotics"), temp_vault)
    assert "Robotics" in str(exc.value)


def test_invalid_ticker_raises(temp_vault: Path) -> None:
    with pytest.raises(ValueError):
        validate(_spec(ticker=""), temp_vault)
    with pytest.raises(ValueError):
        validate(_spec(ticker="LIT/E"), temp_vault)


def test_invalid_name_raises(temp_vault: Path) -> None:
    with pytest.raises(ValueError):
        validate(_spec(name=""), temp_vault)


def test_batch_creates_multiple(temp_vault: Path) -> None:
    specs = [
        _spec("LITE", "Lumentum"),
        _spec("COHR", "Coherent"),
        _spec("AVGO", "Broadcom"),
    ]
    run(specs, temp_vault, dry_run=False, json_output=False)
    photonics = temp_vault / "Investing" / "Photonics"
    assert (photonics / "Lumentum (LITE)").is_dir()
    assert (photonics / "Coherent (COHR)").is_dir()
    assert (photonics / "Broadcom (AVGO)").is_dir()


def test_batch_updates_sector_moc_companies(temp_vault: Path) -> None:
    specs = [_spec("LITE", "Lumentum"), _spec("COHR", "Coherent")]
    run(specs, temp_vault, dry_run=False, json_output=False)
    moc = (temp_vault / "Investing" / "Photonics" / "moc - Photonics.md").read_text()
    assert "[[Coherent (COHR)]]" in moc
    assert "[[Lumentum (LITE)]]" in moc
    # Sector intro preserved
    assert "Sector description for Photonics." in moc
    # Alphabetical order: Coherent before Lumentum
    assert moc.index("Coherent (COHR)") < moc.index("Lumentum (LITE)")


def test_dry_run_writes_nothing(temp_vault: Path) -> None:
    run([_spec()], temp_vault, dry_run=True, json_output=False)
    folder = temp_vault / "Investing" / "Photonics" / "Lumentum (LITE)"
    assert not folder.exists()


def test_no_tmp_files_left_behind(temp_vault: Path) -> None:
    run([_spec()], temp_vault, dry_run=False, json_output=False)
    leftovers = list(temp_vault.rglob("*.tmp"))
    assert leftovers == []


def test_fail_fast_on_invalid_spec_no_partial_writes(temp_vault: Path) -> None:
    """If any spec is invalid, no folders should be created at all."""
    specs = [
        _spec("LITE", "Lumentum"),  # valid
        _spec("BAD", "Bad", sector="Robotics"),  # invalid sector
    ]
    with pytest.raises(FileNotFoundError):
        run(specs, temp_vault, dry_run=False, json_output=False)
    photonics = temp_vault / "Investing" / "Photonics"
    assert not (photonics / "Lumentum (LITE)").exists()
