"""E11 - toro/guards/data_qa.py on a forex H4 calendar built with the repository's own time conversion.

Bars are generated in broker server time (Monday-Friday, 00/04/.../20) and converted to UTC with
toro.mt5.timeconv.server_to_utc(mode="ny_close"), the default of config/broker.yaml. Prices are a random walk:
only the timestamps matter here. Shows: (a) the weekend of the autumn clock change is reported as a gap, so the
window the runner loads (toro.run.H4_BARS) always fails; (b) holidays fail too; (c) with the default
market="fx" a dead crypto feed is not stale during the weekend.
IPOTESI to confirm on Windows: the bars of the real broker follow this calendar. Test: run check_bars on the
parquet written by `toro mt5 history`.
"""
import sys

sys.dont_write_bytecode = True
import numpy as np
import pandas as pd

import _common  # noqa: F401
from toro.guards import check_bars
from toro.guards.data_qa import _elapsed
from toro.mt5.timeconv import server_to_utc
from toro.run import H4_BARS

NOW = pd.Timestamp("2026-12-11 10:00", tz="UTC")          # a Friday morning, market open
HOLIDAYS = ("2024-12-25", "2025-01-01", "2025-12-25", "2026-01-01")


def fx_h4(start, end, holidays=()):
    server = pd.date_range(start, end.tz_localize(None) + pd.Timedelta(days=1), freq="4h")
    server = server[(server.dayofweek <= 4) & ~np.isin(server.strftime("%Y-%m-%d"), list(holidays))]
    idx = server_to_utc(server, "ny_close").tz_localize("UTC")
    idx = idx[idx < end]
    close = 1.10 + np.cumsum(np.random.default_rng(1).normal(0, 0.0008, len(idx)))
    open_ = np.r_[close[0], close[:-1]]
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) + 0.0004,
                         "low": np.minimum(open_, close) - 0.0004, "close": close, "spread": 8}, index=idx)


plain = fx_h4("2024-06-01", NOW)
print(f"Forex H4, no holidays, last {H4_BARS} bars (the runner's window, {(plain.index[-1] - plain.index[-H4_BARS]).days} "
      f"calendar days): failed checks = {check_bars(plain.iloc[-H4_BARS:], 'H4', NOW, market='fx')}")
print("Pairs of consecutive bars reported as a gap:")
for i in range(1, len(plain)):
    market_time = _elapsed(plain.index[i - 1], plain.index[i], "fx")
    if market_time > pd.Timedelta(hours=4):
        print(f"  {plain.index[i - 1]} -> {plain.index[i]}  market time counted: {market_time}")

closed = fx_h4("2024-06-01", NOW, HOLIDAYS)
print("Same calendar with 25 December and 1 January closed, by window length:")
for n in (30, 120, 600, 1500, H4_BARS):
    print(f"  last {n:4d} bars -> {check_bars(closed.iloc[-n:], 'H4', NOW, market='fx')}")
january = pd.Timestamp("2026-01-09 10:00", tz="UTC")
print(f"  on 9 January 2026, last 120 bars -> {check_bars(closed[closed.index < january].iloc[-120:], 'H4', january, market='fx')}")

idx = pd.date_range("2026-11-01", "2026-12-12 00:00", freq="4h", tz="UTC")       # last bar closes Saturday 04:00
close = 90_000 + np.cumsum(np.random.default_rng(2).normal(0, 300, len(idx)))
btc = pd.DataFrame({"open": close, "high": close + 200, "low": close - 200, "close": close, "spread": 10}, index=idx)
sunday = pd.Timestamp("2026-12-13 20:00", tz="UTC")
print("Crypto feed silent for 40 hours over the weekend:")
print(f"  market='crypto' -> {check_bars(btc, 'H4', sunday, market='crypto')}")
print(f"  default market  -> {check_bars(btc, 'H4', sunday)}")
