"""Folder/file/wiki-link naming conventions."""


def folder_name(name: str, ticker: str) -> str:
    """E.g., 'Lumentum (LITE)'."""
    return f"{name} ({ticker})"


def hub_filename(name: str, ticker: str) -> str:
    """E.g., 'Lumentum (LITE).md'."""
    return f"{folder_name(name, ticker)}.md"


def hub_link(name: str, ticker: str) -> str:
    """Wiki-link target for a ticker hub. Same as folder name."""
    return folder_name(name, ticker)


def is_valid_ticker(ticker: str) -> bool:
    return bool(ticker) and "/" not in ticker and ticker == ticker.strip()


def is_valid_name(name: str) -> bool:
    return bool(name) and "/" not in name and name == name.strip()
