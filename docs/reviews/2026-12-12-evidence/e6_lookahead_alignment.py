"""E6 - independent check of the D1 alignment fixed in commit 8408077.

Synthetic H4 bars on a broker clock at UTC+2, stored in UTC (config/broker.yaml:15): the broker's daily bar
opens at 22:00 UTC. For every H4 bar: is the D1 row it uses already closed when the H4 bar closes?
"""
import sys

sys.dont_write_bytecode = True
import numpy as np
import pandas as pd

from _common import AGG
from toro.quant.signals import _last_closed_positions, tsmom_vt_signals

rng = np.random.default_rng(1)
server_index = pd.date_range("2022-01-03", periods=600 * 6, freq="4h")
close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.006, len(server_index))))
open_ = np.r_[close[0], close[:-1]]
h4 = pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * 1.002, "low": np.minimum(open_, close) * 0.998,
                   "close": close}, index=server_index)
d1 = h4.resample("1D").agg(AGG)
h4.index = h4.index - pd.Timedelta(hours=2)        # stored in UTC
d1.index = d1.index - pd.Timedelta(hours=2)


def pre_fix(h4_index, d1_index):                   # toro/quant/signals.py at 4c09be2, lines 112-114
    return np.searchsorted(d1_index.normalize().asi8, h4_index.normalize().asi8, side="left") - 1


for label, fn in (("before the fix (4c09be2)", pre_fix), ("after the fix  (HEAD)   ", _last_closed_positions)):
    pos = fn(h4.index, d1.index)
    ok = pos >= 0
    leak = (d1.index[pos[ok]] + pd.Timedelta(days=1)) > (h4.index[ok] + pd.Timedelta(hours=4))
    print(f"{label}: H4 bars using a daily bar that is still open: {int(leak.sum())} of {int(ok.sum())}")

# behavioural check on HEAD: edit a daily bar that is still open at an H4 close; earlier signals must not move
base = tsmom_vt_signals(h4, d1)
k = 2000
still_open = (d1.index + pd.Timedelta(days=1)) > h4.index[k] + pd.Timedelta(hours=4)
edited = d1.copy()
edited.loc[still_open, ["open", "high", "low", "close"]] *= 0.5
print("signals up to that H4 bar unchanged after editing the still-open daily bars:",
      base.iloc[: k + 1].equals(tsmom_vt_signals(h4, edited).iloc[: k + 1]))
