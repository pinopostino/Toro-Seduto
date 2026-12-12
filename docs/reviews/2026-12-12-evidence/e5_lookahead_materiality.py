"""E5 - how much the D1 look-ahead fixed in commit 8408077 inflated results (so the fix is worth a regression test
on real-shaped data). Scenario: broker server at UTC+2, bars stored in UTC as config/broker.yaml:15 prescribes.
The pre-fix alignment (calendar date) is re-created here and patched in; the repository code is not modified.
"""
import sys

sys.dont_write_bytecode = True
import numpy as np
import pandas as pd
import yaml

from _common import AGG, CFD_SPEC, ROOT, WORK, load
from toro.backtest import run_backtest
from toro.quant import signals as sig_mod

risk = yaml.safe_load((ROOT / "config/risk.yaml").read_text(encoding="utf-8"))
fixed = sig_mod._last_closed_positions


def pre_fix(h4_index, d1_index, *args, **kwargs):          # toro/quant/signals.py at 4c09be2, lines 112-114
    return np.searchsorted(d1_index.normalize().asi8, h4_index.normalize().asi8, side="left") - 1


for sym in ("BTCUSDT", "ETHUSDT"):
    h4, _ = load(sym)
    server = h4.copy()
    server.index = server.index + pd.Timedelta(hours=2)    # the broker's clock
    d1 = server.resample("1D").agg(AGG).dropna()           # the broker's daily bars
    h4_utc, d1_utc = h4.copy(), d1.copy()
    d1_utc.index = d1_utc.index - pd.Timedelta(hours=2)    # same bars, stored in UTC: day opens 22:00 UTC
    h4_utc["spread"] = (h4_utc["close"] * 5e-4 / CFD_SPEC["point"]).round()
    for label, fn in (("alignment after the fix ", fixed), ("alignment before the fix", pre_fix)):
        sig_mod._last_closed_positions = fn
        m = run_backtest(h4_utc, d1_utc, CFD_SPEC, risk, symbol_name=sym, initial_equity=100_000,
                         trial_log_path=WORK / "trial_log_review.jsonl").metrics
        print(f"{sym} {label}: trades {m['n_trades']:3d} | hit rate {m['hit_rate']:.0%} | avg R {m['average_r']:+.3f} "
              f"| Sharpe {m['sharpe'] * np.sqrt(2190 / 1512):+.2f}")
    sig_mod._last_closed_positions = fixed
