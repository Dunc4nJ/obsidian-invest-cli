"""Pytest fixtures shared across the suite."""

from pathlib import Path

import pytest


SECTORS = ["Photonics", "Drones", "Critical Minerals", "Compute"]


@pytest.fixture
def temp_vault(tmp_path: Path) -> Path:
    """Build a minimal but realistic vault scaffold under tmp_path."""
    inv = tmp_path / "Investing"
    inv.mkdir()
    (inv / "CLAUDE.md").write_text("# rules\n", encoding="utf-8")
    (inv / "moc - Investing.md").write_text(
        "---\ntype: moc\n---\n\n"
        "# Investing\n\n"
        "Intro paragraph the user wrote.\n\n"
        "## Frameworks\n\n_(none yet)_\n\n"
        "## Sectors\n\n_(none yet)_\n",
        encoding="utf-8",
    )
    (inv / "Frameworks").mkdir()
    for s in SECTORS:
        sd = inv / s
        sd.mkdir()
        (sd / "Research").mkdir()
        (sd / f"moc - {s}.md").write_text(
            f"---\ntype: moc\n---\n\n"
            f"# {s}\n\n"
            f"Sector description for {s}.\n\n"
            "## Companies\n\n_(none yet)_\n\n"
            "## Research\n\n_(none yet)_\n",
            encoding="utf-8",
        )
    return tmp_path
