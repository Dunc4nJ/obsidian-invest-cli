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


def test_invalid_ticker_char_rejected(temp_vault: Path) -> None:
    """Filesystem-invalid chars in ticker should fail validation."""
    with pytest.raises(ValueError, match="Invalid ticker"):
        validate(_spec(ticker="BAD:CHAR"), temp_vault)
    with pytest.raises(ValueError, match="Invalid ticker"):
        validate(_spec(ticker="LIT*E"), temp_vault)


def test_invalid_name_char_rejected(temp_vault: Path) -> None:
    """Filesystem-invalid chars in name should fail validation."""
    with pytest.raises(ValueError, match="Invalid name"):
        validate(_spec(name="Bad:Name"), temp_vault)


def test_batch_rejects_duplicate_specs_no_partial_writes(temp_vault: Path) -> None:
    """Two specs with the same (sector, folder name) should raise before writes."""
    specs = [
        _spec("LITE", "Lumentum"),
        _spec("COHR", "Coherent"),
        _spec("LITE", "Lumentum"),  # duplicate of specs[0]
    ]
    with pytest.raises(ValueError, match="Duplicate"):
        run(specs, temp_vault, dry_run=False, json_output=False)
    photonics = temp_vault / "Investing" / "Photonics"
    # Neither spec written — fail-fast before create_one loop
    assert not (photonics / "Lumentum (LITE)").exists()
    assert not (photonics / "Coherent (COHR)").exists()


def test_batch_rejects_duplicate_folder_name_diff_ticker(temp_vault: Path) -> None:
    """Same name, diff ticker still produces same folder name → collision."""
    specs = [
        _spec("LITE", "Lumentum"),
        _spec("LITE2", "Lumentum"),  # same name, diff ticker → "Lumentum (LITE2)"
    ]
    # Different folder names — should NOT raise
    run(specs, temp_vault, dry_run=False, json_output=False)
    photonics = temp_vault / "Investing" / "Photonics"
    assert (photonics / "Lumentum (LITE)").exists()
    assert (photonics / "Lumentum (LITE2)").exists()


# --- Sub-sector handling ---------------------------------------------------


def _declare_photonics_subsectors(temp_vault: Path, subsectors: list[str]) -> None:
    """Rewrite Photonics MOC to declare a `subsectors:` allowed list."""
    moc_path = temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    sub_lines = "\n".join(f"  - {s}" for s in subsectors)
    moc_path.write_text(
        f"---\ntype: moc\nsubsectors:\n{sub_lines}\n---\n\n"
        "# Photonics\n\n"
        "Sector description for Photonics.\n\n"
        "## Companies\n\n_(none yet)_\n\n"
        "## Research\n\n_(none yet)_\n",
        encoding="utf-8",
    )


def test_add_ticker_with_subsectors_writes_field(temp_vault: Path) -> None:
    _declare_photonics_subsectors(temp_vault, ["Lasers", "Foundries"])
    spec = TickerSpec(
        ticker="LITE",
        name="Lumentum",
        sector="Photonics",
        subsectors=["Lasers"],
    )
    run([spec], temp_vault, dry_run=False, json_output=False)
    hub = (
        temp_vault
        / "Investing"
        / "Photonics"
        / "Lumentum (LITE)"
        / "Lumentum (LITE).md"
    )
    fm, _ = parse(hub.read_text())
    assert fm.get("subsectors") == ["Lasers"]


def test_add_ticker_validates_subsectors_against_sector_moc(
    temp_vault: Path,
) -> None:
    _declare_photonics_subsectors(temp_vault, ["Lasers", "Foundries"])
    spec = TickerSpec(
        ticker="LITE",
        name="Lumentum",
        sector="Photonics",
        subsectors=["Lazers"],  # typo
    )
    with pytest.raises(ValueError) as exc:
        validate(spec, temp_vault)
    msg = str(exc.value)
    assert "Lazers" in msg
    # Allowed list surfaces in the message
    assert "Lasers" in msg
    assert "Foundries" in msg
    # Fuzzy suggestion present
    assert "did you mean" in msg.lower()


def test_ticker_spec_coerces_string_subsectors_to_list() -> None:
    """Batch JSON might pass `subsectors: "Lasers"` (single string instead of
    list). __post_init__ should coerce to a single-element list rather than
    silently iterating the string by characters during validation."""
    spec = TickerSpec(
        ticker="LITE",
        name="Lumentum",
        sector="Photonics",
        subsectors="Lasers",  # type: ignore[arg-type]
    )
    assert spec.subsectors == ["Lasers"]


def test_ticker_spec_rejects_non_list_non_string_subsectors() -> None:
    """Anything that's not a list or string should raise at construction."""
    with pytest.raises(TypeError, match="subsectors must be"):
        TickerSpec(
            ticker="LITE",
            name="Lumentum",
            sector="Photonics",
            subsectors={"Lasers": True},  # type: ignore[arg-type]
        )


def test_add_ticker_subsectors_optional(temp_vault: Path) -> None:
    """Missing subsectors arg → no field on hub; sync renders under
    ### Uncategorized when sector has subsectors declared."""
    _declare_photonics_subsectors(temp_vault, ["Lasers"])
    spec = TickerSpec(
        ticker="AVGO",
        name="Broadcom",
        sector="Photonics",
        # subsectors omitted
    )
    run([spec], temp_vault, dry_run=False, json_output=False)
    hub = (
        temp_vault
        / "Investing"
        / "Photonics"
        / "Broadcom (AVGO)"
        / "Broadcom (AVGO).md"
    )
    fm, _ = parse(hub.read_text())
    assert "subsectors" not in fm
    moc = (
        temp_vault / "Investing" / "Photonics" / "moc - Photonics.md"
    ).read_text()
    assert "### Uncategorized" in moc
    assert "[[Broadcom (AVGO)]]" in moc
