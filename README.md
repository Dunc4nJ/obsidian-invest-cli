# obsidian-invest-cli

CLI for managing the `Investing/` folder structure in an Obsidian vault. Automates the deterministic mechanics described by the vault's `Investing/CLAUDE.md` placement rules: sector folder creation, ticker folder creation, hub MOCs, and sector MOC sync.

## Install

```bash
uv tool install -e /data/projects/obsidian-invest-cli/
```

## Usage

```bash
# Auto-detects vault by walking up from cwd looking for Investing/CLAUDE.md
# Falls back to INVEST_VAULT env var

# Create one sector folder + sector MOC + Research/ subfolder
invest add-sector Energy --description "Power generation, behind-the-meter, fuel cells."

# Create one ticker folder + hub MOC + update sector MOC
invest add-ticker LITE --name "Lumentum" --sector Photonics \
  --description "US-listed; lasers + optical transceivers."

# Batch-create from JSON on stdin
echo '[
  {"ticker":"LITE","name":"Lumentum","sector":"Photonics"},
  {"ticker":"COHR","name":"Coherent","sector":"Photonics"}
]' | invest add-ticker --batch

echo '[
  {"name":"Robotics","description":"Humanoid + industrial robotics."},
  {"name":"Biotech"}
]' | invest add-sector --batch

# Regenerate all MOCs from folder reality (drift killer)
invest sync
invest sync --sector Photonics
invest sync --dry-run         # prints unified diff of every file that would change
```

All write commands accept `--dry-run` (preview without writing) and `--json` (machine-readable result; `add-*` only). All commands are idempotent — repeat invocations either skip or repair.

## Design

Truly deterministic mechanics only. Web search, sector disambiguation, and judging what is/isn't a real ticker stay with the agent — the CLI accepts enriched specs and executes file ops atomically.

Sync regenerates only managed sections (`## Notes`, `## Companies`, `## Research`, `## Sectors`, `## Frameworks`); manual prose elsewhere is preserved.

See the vault's `Investing/CLAUDE.md` for the full set of rules this CLI implements.

## Test

```bash
cd /data/projects/obsidian-invest-cli
uv run pytest -v
```
