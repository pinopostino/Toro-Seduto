"""Append-only decision journal: data/journal/YYYY-MM.jsonl (one line per decision)."""
import json
from datetime import datetime, timezone

from toro.paths import DATA

JOURNAL = DATA / "journal"


def write(entry: dict) -> dict:
    now = datetime.now(timezone.utc)
    entry = {"ts": now.isoformat(), **entry}
    JOURNAL.mkdir(parents=True, exist_ok=True)
    with (JOURNAL / f"{now:%Y-%m}.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, default=str) + "\n")
    return entry


def tail(n: int = 20) -> list[dict]:
    files = sorted(JOURNAL.glob("*.jsonl"))
    lines: list[str] = []
    for f in reversed(files):
        lines = f.read_text(encoding="utf-8").splitlines() + lines
        if len(lines) >= n:
            break
    return [json.loads(x) for x in lines[-n:]]
