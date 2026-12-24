"""Keep MCP and the standalone skill's portable, dependency-free assets identical."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/always_okay_mcp"
SKILL = ROOT / "plugins/always-okay/skills/always-okay"
PAIRS = [(SRC / "lint.py", SKILL / "scripts/check_draft.py")] + [
    (SRC / "data" / name, SKILL / "references" / name)
    for name in ("language.md", "limits.md", "delivery.md", "checklists.md")
]


if __name__ == "__main__":
    for source, dest in PAIRS:
        if "--check" in sys.argv:
            if not dest.exists() or dest.read_bytes() != source.read_bytes():
                sys.exit(f"Stale {dest.name}. Run python tools/sync_assets.py")
        else:
            dest.write_bytes(source.read_bytes())
