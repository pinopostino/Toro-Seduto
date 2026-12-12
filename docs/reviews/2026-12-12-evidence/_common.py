"""Shared helpers for the review evidence scripts. Nothing here writes inside the repository."""
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.gettempdir()) / "toro-review-2026-12-12"   # data + scratch trial log live here
WORK.mkdir(parents=True, exist_ok=True)
AGG = {"open": "first", "high": "max", "low": "min", "close": "last"}
# Plausible crypto CFD contract (1 lot = 1 coin, USD account). NOT a real broker's spec: replace with `toro mt5 check`.
CFD_SPEC = dict(point=0.01, tick_size=0.01, tick_value=0.01, volume_min=0.01, volume_step=0.01, volume_max=100,
                contract_size=1, swap_long=0.0, swap_short=0.0, swap_triple_day=3, commission_per_lot=0.0)


def load(symbol: str):
    """H4 frame (UTC bar-open index) and the D1 frame resampled from it. Run fetch_binance_h4.py first."""
    import pandas as pd

    path = WORK / f"{symbol}_4h.csv"
    if not path.exists():
        sys.exit(f"{path} missing: run fetch_binance_h4.py first")
    h4 = pd.read_csv(path, index_col=0, parse_dates=True)
    return h4, h4.resample("1D").agg(AGG).dropna()
