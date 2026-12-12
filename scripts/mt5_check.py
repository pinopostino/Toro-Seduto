"""Same as `toro mt5 check`. Kept for users who did not run the installer."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from toro.mt5.check import main  # noqa: E402

main()
