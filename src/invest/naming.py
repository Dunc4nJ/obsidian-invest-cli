"""Folder/file/wiki-link naming conventions."""

# Cross-platform unsafe characters in file/folder names.
# Linux only forbids "/" and NUL, but Obsidian sync (iCloud, OneDrive) and
# Windows hosts forbid more — reject the whole set so vaults stay portable.
INVALID_CHARS = frozenset('<>:"|?*\\\x00')

# Sector folder names that collide with the vault's reserved subfolders.
RESERVED_SECTOR_NAMES = frozenset({"Frameworks", "Research"})


def folder_name(name: str, ticker: str) -> str:
    """E.g., 'Lumentum (LITE)'."""
    return f"{name} ({ticker})"


def hub_filename(name: str, ticker: str) -> str:
    """E.g., 'Lumentum (LITE).md'."""
    return f"{folder_name(name, ticker)}.md"


def hub_link(name: str, ticker: str) -> str:
    """Wiki-link target for a ticker hub. Same as folder name."""
    return folder_name(name, ticker)


def _has_invalid_char(s: str) -> bool:
    return any(c in INVALID_CHARS for c in s)


def is_valid_ticker(ticker: str) -> bool:
    if not ticker or ticker != ticker.strip():
        return False
    if "/" in ticker or _has_invalid_char(ticker):
        return False
    return True


def is_valid_name(name: str) -> bool:
    if not name or name != name.strip():
        return False
    if "/" in name or _has_invalid_char(name):
        return False
    return True


def is_valid_sector_name(name: str) -> bool:
    if not is_valid_name(name):
        return False
    return name not in RESERVED_SECTOR_NAMES
