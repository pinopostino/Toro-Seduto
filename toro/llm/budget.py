"""Daily spend ledger (data/llm_usage.jsonl) and price table."""
import json
from datetime import datetime, timezone
from pathlib import Path

from toro.paths import DATA

LEDGER = DATA / "llm_usage.jsonl"

# USD per 1M tokens: (input, output, cache_read). Cache writes are billed at 1.25x input.
PRICES = {
    "claude-fable-5-2": (8.00, 40.00, 0.20),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
UNKNOWN_PAID = (10.00, 50.00, 1.00)  # conservative for unlisted paid models


def cost_usd(model: str, provider: str, inp: int, out: int, cache_read: int = 0, cache_write: int = 0,
             price_override: tuple[float, float] | None = None) -> float:
    if provider == "ollama":
        return 0.0
    if price_override:
        p_in, p_out = price_override
        p_cr = p_in * 0.1
    else:
        p_in, p_out, p_cr = PRICES.get(model, UNKNOWN_PAID)
    return (inp * p_in + out * p_out + cache_read * p_cr + cache_write * p_in * 1.25) / 1_000_000


def record(entry: dict, ledger: Path | None = None) -> None:
    ledger = ledger or LEDGER
    ledger.parent.mkdir(parents=True, exist_ok=True)
    entry = {"ts": datetime.now(timezone.utc).isoformat(), **entry}
    with ledger.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def spent_today(ledger: Path | None = None) -> float:
    ledger = ledger or LEDGER
    if not ledger.exists():
        return 0.0
    today = datetime.now(timezone.utc).date().isoformat()
    total = 0.0
    for line in ledger.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if str(e.get("ts", "")).startswith(today):
            total += float(e.get("cost_usd", 0.0))
    return total
