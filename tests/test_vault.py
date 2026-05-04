"""Tests for vault auto-detection."""

import os
from pathlib import Path

import pytest

from invest.vault import find_vault, investing_root, sector_path


def test_find_vault_from_inside(temp_vault: Path) -> None:
    deep = temp_vault / "Investing" / "Photonics" / "Research"
    assert find_vault(deep) == temp_vault


def test_find_vault_from_root(temp_vault: Path) -> None:
    assert find_vault(temp_vault) == temp_vault


def test_find_vault_outside_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INVEST_VAULT", raising=False)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    with pytest.raises(FileNotFoundError):
        find_vault(elsewhere)


def test_find_vault_env_var(temp_vault: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INVEST_VAULT", str(temp_vault))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    assert find_vault(elsewhere) == temp_vault


def test_investing_root(temp_vault: Path) -> None:
    assert investing_root(temp_vault) == temp_vault / "Investing"


def test_sector_path_existing(temp_vault: Path) -> None:
    assert sector_path(temp_vault, "Photonics") == temp_vault / "Investing" / "Photonics"


def test_sector_path_missing_raises_with_helpful_error(temp_vault: Path) -> None:
    with pytest.raises(FileNotFoundError) as exc:
        sector_path(temp_vault, "Robotics")
    msg = str(exc.value)
    assert "Robotics" in msg
    assert "Existing sectors" in msg
    assert "Photonics" in msg  # one of the existing
