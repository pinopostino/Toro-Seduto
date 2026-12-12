"""Project paths and .env loading (stdlib only)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent   # editable install: package lives in the repo
CONFIG = ROOT / "config"
DATA = ROOT / "data"
REPORTS = ROOT / "reports"
KG_DB = DATA / "toro.duckdb"


def load_env(path: Path = ROOT / ".env") -> dict:
    """Load KEY=VALUE lines from .env into os.environ (existing variables win)."""
    loaded = {}
    if not path.exists():
        return loaded
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split(" #", 1)[0].strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)
            loaded[key.strip()] = value
    return loaded
