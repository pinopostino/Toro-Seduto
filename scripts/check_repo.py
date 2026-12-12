"""CI entry point: `python scripts/check_repo.py` (no install needed). Same as `toro repo check`."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from toro.checks.repo import check_repo  # noqa: E402

errors, stats = check_repo(ROOT)
if errors:
    print("\n".join(errors))
    sys.exit(1)
print(f"OK: {stats['agents']} agents, {stats['tags']} library tags, all citations resolved.")
