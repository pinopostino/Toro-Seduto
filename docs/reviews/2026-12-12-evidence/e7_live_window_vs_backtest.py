"""E7 - does the live runner see the same signals as the backtester?

`toro run` recomputes the strategy at every bar on a sliding window of the last 2,400 H4 and 400 D1 bars
(toro/run.py:30, 106-108) and acts on the LAST row. The backtester computes the strategy once on the whole
history (toro/backtest/engine.py:402). The strategy simulates its own position from the first bar it is given,
so the two can disagree. This script replays the runner's view bar by bar on real BTC/ETH candles and compares.
"""
import sys

sys.dont_write_bytecode = True
import numpy as np
import pandas as pd

from _common import load
from toro.quant.signals import tsmom_vt_signals
from toro.run import D1_BARS, H4_BARS

PARAMS = {"signal": {"lookbacks_days": [20, 60, 120], "bars_per_day": 6}}       # toro/run.py:48-50
N = 3000                                                                        # last 500 days of 2024
for sym in ("BTCUSDT", "ETHUSDT"):
    h4, d1 = load(sym)
    full = tsmom_vt_signals(h4, d1, PARAMS)
    d1_close = d1.index + pd.Timedelta(days=1)
    live_side, live_entry, live_stop = [], [], []
    idx = range(len(h4) - N, len(h4))
    for t in idx:
        w4 = h4.iloc[t - H4_BARS + 1: t + 1]
        closed = d1[d1_close <= h4.index[t] + pd.Timedelta(hours=4)].iloc[-D1_BARS:]   # what client.rates returns
        last = tsmom_vt_signals(w4, closed, PARAMS).iloc[-1]
        live_side.append(int(last["side"]))
        live_entry.append(not np.isnan(last["entry"]))
        live_stop.append(last["stop"])
    ref = full.iloc[list(idx)]
    live_side, live_entry = np.array(live_side), np.array(live_entry)
    ref_entry = ref["entry"].notna().to_numpy()
    side_diff = live_side != ref["side"].to_numpy()
    both_in = (live_side != 0) & ~side_diff
    stop_diff = both_in & ~np.isclose(np.array(live_stop), ref["stop"].to_numpy(), equal_nan=True)
    print(f"{sym}: {N} consecutive bars replayed")
    print(f"   entries seen by the backtester {int(ref_entry.sum())}, by the live window {int(live_entry.sum())}, "
          f"in common {int((ref_entry & live_entry).sum())}")
    print(f"   bars where the two disagree on the side: {int(side_diff.sum())} ({side_diff.mean():.1%}); "
          f"same side but different stop level: {int(stop_diff.sum())} ({stop_diff.sum() / max(both_in.sum(), 1):.1%} of bars in position)")
