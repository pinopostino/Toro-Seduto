"""Tests for toro.quant.signals (TSMOM_VT_v0 state machine)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from toro.quant.signals import tsmom_vt_signals

ENTRY_BAR = 800
H4_BARS = 1050
D1_DAYS = 400
H4_START_DAY = 220


def _d1_frame(*, base: float = 300.0, slope: float = 0.1) -> pd.DataFrame:
    index = pd.date_range("2023-01-01", periods=D1_DAYS, freq="D")
    close = base + slope * np.arange(D1_DAYS)
    return pd.DataFrame(
        {
            "open": close,
            "high": close + 0.5,
            "low": close - 0.5,
            "close": close,
        },
        index=index,
    )


def _h4_frame(d1: pd.DataFrame, *, base: float = 200.0, slope: float = 0.02) -> pd.DataFrame:
    index = pd.date_range(d1.index[H4_START_DAY], periods=H4_BARS, freq="4h")
    close = base + slope * np.arange(H4_BARS)
    return pd.DataFrame(
        {
            "open": close,
            "high": close + 0.5,
            "low": close - 0.5,
            "close": close,
        },
        index=index,
    )


def _step(frame: pd.DataFrame, start: int, amount: float) -> None:
    """Permanent price step from ``start`` onward (synthetic breakout)."""
    end = len(frame)
    for column in ("open", "high", "low", "close"):
        frame.iloc[start:end, frame.columns.get_loc(column)] += amount


def _set_bar(frame: pd.DataFrame, i: int, *, close: float, high: float, low: float) -> None:
    frame.iloc[i, frame.columns.get_loc("close")] = close
    frame.iloc[i, frame.columns.get_loc("high")] = high
    frame.iloc[i, frame.columns.get_loc("low")] = low


def _long_setup() -> tuple[pd.DataFrame, pd.DataFrame]:
    d1 = _d1_frame(base=300.0, slope=0.1)
    h4 = _h4_frame(d1, base=200.0, slope=0.02)
    _step(h4, ENTRY_BAR, 2.0)
    return h4, d1


def _short_setup() -> tuple[pd.DataFrame, pd.DataFrame]:
    d1 = _d1_frame(base=300.0, slope=-0.1)
    h4 = _h4_frame(d1, base=200.0, slope=-0.02)
    _step(h4, ENTRY_BAR, -2.0)
    return h4, d1


def test_long_entry_columns_and_initial_stop() -> None:
    h4, d1 = _long_setup()
    signals = tsmom_vt_signals(h4, d1)

    assert list(signals.columns) == [
        "side",
        "entry",
        "stop",
        "trailing_stop",
        "exit_reason",
        "size_multiplier",
    ]
    assert (signals["side"].iloc[:ENTRY_BAR] == 0).all()

    entry_price = float(h4["close"].iloc[ENTRY_BAR])
    assert signals["side"].iloc[ENTRY_BAR] == 1
    assert signals["entry"].iloc[ENTRY_BAR] == pytest.approx(entry_price)
    # D1 true range is exactly 1.0, so ATR(14, D1) = 1.0.
    assert signals["stop"].iloc[ENTRY_BAR] == pytest.approx(entry_price - 2.5)
    assert signals["size_multiplier"].iloc[ENTRY_BAR] == pytest.approx(1.0)
    assert signals["exit_reason"].iloc[ENTRY_BAR] is None


def test_short_entry_is_sized_at_half() -> None:
    h4, d1 = _short_setup()
    signals = tsmom_vt_signals(h4, d1)

    entry_price = float(h4["close"].iloc[ENTRY_BAR])
    assert signals["side"].iloc[ENTRY_BAR] == -1
    assert signals["entry"].iloc[ENTRY_BAR] == pytest.approx(entry_price)
    assert signals["stop"].iloc[ENTRY_BAR] == pytest.approx(entry_price + 2.5)
    assert signals["size_multiplier"].iloc[ENTRY_BAR] == pytest.approx(0.5)


def test_regime_filter_blocks_long_when_d1_is_bearish() -> None:
    h4, _ = _long_setup()
    bearish_d1 = _d1_frame(base=300.0, slope=-0.1)

    signals = tsmom_vt_signals(h4, bearish_d1)

    assert (signals["side"] == 0).all()
    assert signals["entry"].isna().all()


def test_exit_on_initial_stop() -> None:
    h4, d1 = _long_setup()
    base = tsmom_vt_signals(h4, d1)
    entry = float(base["entry"].iloc[ENTRY_BAR])

    _set_bar(h4, ENTRY_BAR + 1, close=entry, high=entry + 0.5, low=entry - 3.0)
    signals = tsmom_vt_signals(h4, d1)

    assert signals["side"].iloc[ENTRY_BAR] == 1
    assert signals["side"].iloc[ENTRY_BAR + 1] == 0
    assert signals["exit_reason"].iloc[ENTRY_BAR + 1] == "stop"
    assert signals["stop"].iloc[ENTRY_BAR + 1] == pytest.approx(entry - 2.5)


def test_exit_on_chandelier_trailing_stop() -> None:
    h4, d1 = _long_setup()
    base = tsmom_vt_signals(h4, d1)
    entry = float(base["entry"].iloc[ENTRY_BAR])

    # Rise enough that the 3*ATR chandelier becomes tighter than the 2.5*ATR
    # initial stop: extreme 220.5 -> trail 217.5 vs initial 215.5.
    _set_bar(h4, ENTRY_BAR + 1, close=entry + 2.0, high=entry + 2.5, low=entry + 1.5)
    _set_bar(h4, ENTRY_BAR + 2, close=entry + 1.8, high=entry + 2.2, low=entry - 1.0)
    signals = tsmom_vt_signals(h4, d1)

    assert signals["exit_reason"].iloc[ENTRY_BAR + 1] is None
    assert signals["side"].iloc[ENTRY_BAR + 1] == 1
    assert signals["trailing_stop"].iloc[ENTRY_BAR + 1] == pytest.approx(entry - 0.5)
    assert signals["side"].iloc[ENTRY_BAR + 2] == 0
    assert signals["exit_reason"].iloc[ENTRY_BAR + 2] == "trailing_stop"


def test_exit_on_time_stop() -> None:
    h4, d1 = _long_setup()
    signals = tsmom_vt_signals(h4, d1)

    assert signals["side"].iloc[ENTRY_BAR] == 1
    assert signals["side"].iloc[ENTRY_BAR + 119] == 1
    assert signals["exit_reason"].iloc[ENTRY_BAR + 120] == "time_stop"
    assert signals["side"].iloc[ENTRY_BAR + 120] == 0


def test_exit_on_vote_sign_flip() -> None:
    h4, d1 = _long_setup()
    params = {"initial_stop_atr": 1e6, "trailing_atr": 1e6}
    base = tsmom_vt_signals(h4, d1, params)
    entry = float(base["entry"].iloc[ENTRY_BAR])

    # A large drop flips all 20/60/120-day returns negative without touching
    # the (intentionally enormous) stops.
    _set_bar(h4, ENTRY_BAR + 1, close=entry * 0.5, high=entry * 0.5 + 0.5, low=entry * 0.5 - 0.5)
    signals = tsmom_vt_signals(h4, d1, params)

    assert signals["exit_reason"].iloc[ENTRY_BAR + 1] == "signal_flip"
    assert signals["side"].iloc[ENTRY_BAR + 1] == 0


def test_no_lookahead_future_h4_bars_do_not_change_past() -> None:
    h4, d1 = _long_setup()
    signals = tsmom_vt_signals(h4, d1)
    cutoff = ENTRY_BAR + 10

    modified = h4.copy()
    modified.iloc[cutoff + 1 :, :] *= 3.0
    modified_signals = tsmom_vt_signals(modified, d1)

    pd.testing.assert_frame_equal(signals.iloc[: cutoff + 1], modified_signals.iloc[: cutoff + 1])


def test_no_lookahead_uses_last_closed_d1_bar() -> None:
    h4, d1 = _long_setup()
    signals = tsmom_vt_signals(h4, d1)
    cutoff_bar = ENTRY_BAR + 10
    cutoff_date = h4.index[cutoff_bar].normalize()

    modified = d1.copy()
    mask = modified.index.normalize() >= cutoff_date
    modified.loc[mask, ["open", "high", "low", "close"]] *= 10.0
    modified_signals = tsmom_vt_signals(h4, modified)

    # Every H4 bar on cutoff_date must still use the previous daily bar.
    compare = signals.index.normalize() <= cutoff_date
    pd.testing.assert_frame_equal(signals.loc[compare], modified_signals.loc[compare])


def test_nested_config_params_are_accepted() -> None:
    h4, d1 = _long_setup()
    flat = tsmom_vt_signals(h4, d1)
    nested = tsmom_vt_signals(
        h4,
        d1,
        {
            "signal": {"lookbacks_days": [20, 60, 120], "bars_per_day": 6},
            "exits": {"time_stop_bars": 120, "initial_stop_atr": 2.5, "trailing_atr": 3.0},
        },
    )
    pd.testing.assert_frame_equal(flat, nested)
