"""Look-ahead regression: daily bars indexed in UTC (broker day opens the evening before)."""
import numpy as np
import pandas as pd

from toro.quant.signals import _last_closed_positions, tsmom_vt_signals


def _frames(d1_open_hour_utc: int):
    days = 400
    d1_index = pd.date_range("2023-01-01", periods=days, freq="D") + pd.Timedelta(hours=d1_open_hour_utc)
    d1_close = 300 + 0.1 * np.arange(days)
    d1 = pd.DataFrame({"open": d1_close, "high": d1_close + 0.5, "low": d1_close - 0.5, "close": d1_close},
                      index=d1_index)
    h4_index = pd.date_range("2023-08-10", periods=1050, freq="4h")
    h4_close = 200 + 0.02 * np.arange(1050)
    h4 = pd.DataFrame({"open": h4_close, "high": h4_close + 0.5, "low": h4_close - 0.5, "close": h4_close},
                      index=h4_index)
    return h4, d1


def test_broker_day_opening_previous_evening_is_not_used_until_closed():
    # D1 bar opens 2023-03-05 22:00 UTC (broker Monday) and closes 2023-03-06 22:00 UTC.
    d1_index = pd.DatetimeIndex(["2023-03-04 22:00", "2023-03-05 22:00"])
    h4_index = pd.DatetimeIndex(["2023-03-06 08:00", "2023-03-06 20:00", "2023-03-07 00:00"])
    pos = _last_closed_positions(h4_index, d1_index)
    # 08:00 bar closes 12:00: the broker day closing at 22:00 is still open -> previous day.
    # 20:00 bar closes 24:00, after that day closed at 22:00 -> it may use it; same for 00:00.
    assert list(pos) == [0, 1, 1]


def test_future_daily_values_do_not_leak_with_utc_index():
    h4, d1 = _frames(d1_open_hour_utc=22)
    base = tsmom_vt_signals(h4, d1)
    cutoff = h4.index[900]
    modified = d1.copy()
    still_open = (modified.index + pd.Timedelta(days=1)) >= cutoff + pd.Timedelta(hours=4)
    modified.loc[still_open, ["open", "high", "low", "close"]] *= 10.0
    changed = tsmom_vt_signals(h4, modified)
    pd.testing.assert_frame_equal(base.loc[:cutoff], changed.loc[:cutoff])
