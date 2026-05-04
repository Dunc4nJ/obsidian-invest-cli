"""Vault discovery: walk up from cwd looking for Investing/CLAUDE.md."""

import os
from pathlib import Path

VAULT_MARKER = Path("Investing") / "CLAUDE.md"


def find_vault(start: Path | None = None) -> Path:
    """Walk up from `start` (or cwd) looking for Investing/CLAUDE.md.
    Falls back to env var INVEST_VAULT.
    Raises FileNotFoundError if not found.
    """
    base = (start or Path.cwd()).resolve()
    for parent in [base, *base.parents]:
        if (parent / VAULT_MARKER).is_file():
            return parent
    env = os.environ.get("INVEST_VAULT")
    if env:
        env_path = Path(env).resolve()
        if (env_path / VAULT_MARKER).is_file():
            return env_path
    raise FileNotFoundError(
        f"Could not find {VAULT_MARKER} walking up from {base}. "
        f"Use --vault or set INVEST_VAULT env var."
    )


def investing_root(vault: Path) -> Path:
    """Return <vault>/Investing/. Raise if missing."""
    p = vault / "Investing"
    if not p.is_dir():
        raise FileNotFoundError(f"{p} is not a directory")
    return p


def sector_path(vault: Path, sector: str) -> Path:
    """Return <vault>/Investing/<sector>/. Raise with helpful error if missing."""
    p = investing_root(vault) / sector
    if not p.is_dir():
        existing = sorted(
            d.name
            for d in investing_root(vault).iterdir()
            if d.is_dir() and d.name != "Frameworks" and not d.name.startswith(".")
        )
        raise FileNotFoundError(
            f"Sector '{sector}' does not exist. "
            f"Existing sectors: {', '.join(existing)}. "
            f"Create with `invest add-sector '{sector}'` after discussing with the user."
        )
    return p
