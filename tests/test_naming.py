"""Tests for naming validators."""

import pytest

from invest.naming import (
    INVALID_CHARS,
    RESERVED_SECTOR_NAMES,
    folder_name,
    hub_filename,
    is_valid_name,
    is_valid_sector_name,
    is_valid_ticker,
)


def test_folder_name_format() -> None:
    assert folder_name("Lumentum", "LITE") == "Lumentum (LITE)"


def test_hub_filename_format() -> None:
    assert hub_filename("Lumentum", "LITE") == "Lumentum (LITE).md"


@pytest.mark.parametrize("ticker", ["LITE", "5802.T", "SIVE.ST", "BRK.B", "ENA.V"])
def test_is_valid_ticker_accepts_normal(ticker: str) -> None:
    assert is_valid_ticker(ticker)


@pytest.mark.parametrize("ticker", ["", "  ", " LITE", "LITE ", "LIT/E"])
def test_is_valid_ticker_rejects_empty_or_slash_or_padding(ticker: str) -> None:
    assert not is_valid_ticker(ticker)


@pytest.mark.parametrize("bad", sorted(INVALID_CHARS))
def test_is_valid_ticker_rejects_invalid_chars(bad: str) -> None:
    assert not is_valid_ticker(f"BAD{bad}CHAR")


@pytest.mark.parametrize(
    "name",
    [
        "Lumentum",
        "Sumitomo Electric (5802.T)",
        "S&J Investments",
        "O'Reilly",
        "Berkshire Hathaway",
        "Coca-Cola",
    ],
)
def test_is_valid_name_accepts_normal(name: str) -> None:
    assert is_valid_name(name)


@pytest.mark.parametrize("bad", sorted(INVALID_CHARS))
def test_is_valid_name_rejects_invalid_chars(bad: str) -> None:
    assert not is_valid_name(f"Bad{bad}Name")


def test_is_valid_name_rejects_empty_and_slash() -> None:
    assert not is_valid_name("")
    assert not is_valid_name("a/b")
    assert not is_valid_name(" Lumentum")
    assert not is_valid_name("Lumentum ")


@pytest.mark.parametrize(
    "name", ["Energy", "Critical Minerals", "AI Infrastructure", "Robotics"]
)
def test_is_valid_sector_name_accepts_normal(name: str) -> None:
    assert is_valid_sector_name(name)


@pytest.mark.parametrize("name", sorted(RESERVED_SECTOR_NAMES))
def test_is_valid_sector_name_rejects_reserved(name: str) -> None:
    assert not is_valid_sector_name(name)


def test_is_valid_sector_name_rejects_invalid_chars() -> None:
    assert not is_valid_sector_name("Bad:Sector")
    assert not is_valid_sector_name("a/b")
    assert not is_valid_sector_name("")
