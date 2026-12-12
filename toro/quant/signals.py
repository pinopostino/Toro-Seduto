"""TSMOM volatility-target signal generation for ``TSMOM_VT_v0``.

Pure functions only: the caller passes H4 and D1 OHLC frames; the module
returns signals computed at bar close without I/O. The D1 row used on an H4
bar is always the last *closed* daily bar, never the current day.

Tags in square brackets refer to docs/research/LIBRARY.md.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

from toro.quant.indicators import atr, donchian_high, donchian_low, sma, tsmom_vote

__all__ = ["DEFAULT_PARAMS", "tsmom_vt_signals"]


DEFAULT_PARAMS: dict[str, Any] = {
    "lookbacks_days": (20, 60, 120),
    "bars_per_day": 6.0,
    "donchian_days": 20.0,
    "sma_days": 200,
    "atr_period": 14,
    "initial_stop_atr": 2.5,
    "trailing_atr": 3.0,
    "time_stop_bars": 120,
    "short_size": 0.5,
}


def _prepare_frame(frame: pd.DataFrame, name: str) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError(f"{name} must be a pandas DataFrame")
    out = frame.copy()
    out.columns = [str(column).lower() for column in out.columns]
    if "time" in out.columns and not isinstance(out.index, pd.DatetimeIndex):
        out = out.set_index("time")

    missing = {"high", "low", "close"} - set(out.columns)
    if missing:
        raise ValueError(f"{name} is missing columns: {sorted(missing)}")
    if not isinstance(out.index, pd.DatetimeIndex):
        raise ValueError(f"{name} must have a DatetimeIndex")
    if not out.index.is_monotonic_increasing:
        raise ValueError(f"{name} must be sorted by time")
    if out.index.has_duplicates:
        raise ValueError(f"{name} has duplicate timestamps")

    for column in ("high", "low", "close"):
        out[column] = out[column].astype(float)
    return out


def _resolve_params(params: Mapping[str, Any] | None) -> dict[str, Any]:
    raw: Mapping[str, Any] = {} if params is None else params
    signal_cfg = raw.get("signal")
    exits_cfg = raw.get("exits")
    signal_cfg = signal_cfg if isinstance(signal_cfg, Mapping) else {}
    exits_cfg = exits_cfg if isinstance(exits_cfg, Mapping) else {}

    def pick(key: str, default: Any, *sections: Mapping[str, Any]) -> Any:
        if key in raw:
            return raw[key]
        for section in sections:
            if key in section:
                return section[key]
        return default

    resolved = {
        "lookbacks_days": tuple(pick("lookbacks_days", DEFAULT_PARAMS["lookbacks_days"], signal_cfg)),
        "bars_per_day": float(pick("bars_per_day", DEFAULT_PARAMS["bars_per_day"], signal_cfg)),
        "donchian_days": float(pick("donchian_days", DEFAULT_PARAMS["donchian_days"], signal_cfg)),
        "sma_days": int(pick("sma_days", DEFAULT_PARAMS["sma_days"], signal_cfg)),
        "atr_period": int(pick("atr_period", DEFAULT_PARAMS["atr_period"], exits_cfg)),
        "initial_stop_atr": float(pick("initial_stop_atr", DEFAULT_PARAMS["initial_stop_atr"], exits_cfg)),
        "trailing_atr": float(pick("trailing_atr", DEFAULT_PARAMS["trailing_atr"], exits_cfg)),
        "time_stop_bars": int(pick("time_stop_bars", DEFAULT_PARAMS["time_stop_bars"], exits_cfg)),
        "short_size": float(pick("short_size", DEFAULT_PARAMS["short_size"])),
    }

    if not resolved["lookbacks_days"]:
        raise ValueError("lookbacks_days must not be empty")
    if any(int(days) <= 0 for days in resolved["lookbacks_days"]):
        raise ValueError("lookbacks_days must be positive")
    if resolved["bars_per_day"] <= 0:
        raise ValueError("bars_per_day must be positive")
    if resolved["donchian_days"] <= 0:
        raise ValueError("donchian_days must be positive")
    if resolved["sma_days"] < 1 or resolved["atr_period"] < 1:
        raise ValueError("sma_days and atr_period must be positive")
    if resolved["initial_stop_atr"] <= 0 or resolved["trailing_atr"] <= 0:
        raise ValueError("ATR stop multiples must be positive")
    if resolved["time_stop_bars"] < 1:
        raise ValueError("time_stop_bars must be positive")
    if not 0 < resolved["short_size"] <= 1:
        raise ValueError("short_size must be in (0, 1]")
    return resolved


def _last_closed_positions(
    h4_index: pd.DatetimeIndex,
    d1_index: pd.DatetimeIndex,
    h4_bar: pd.Timedelta = pd.Timedelta(hours=4),
    d1_bar: pd.Timedelta = pd.Timedelta(days=1),
) -> np.ndarray:
    """For each H4 bar, index of the last D1 bar that closed strictly before the H4 bar closed.

    Timestamps are bar OPEN times (MT5 convention). Comparing close times instead of calendar
    dates keeps this correct when bars are converted to UTC: a broker day that opens at
    22:00 UTC on Sunday is still open during Monday's H4 bars and must not be used by them.
    """
    h4_close = (h4_index + h4_bar).asi8
    d1_close = (d1_index + d1_bar).asi8
    return np.searchsorted(d1_close, h4_close, side="left") - 1


def _take_last_closed(series: pd.Series, positions: np.ndarray) -> np.ndarray:
    values = series.to_numpy(dtype=float)
    out = np.full(len(positions), np.nan, dtype=float)
    valid = positions >= 0
    out[valid] = values[positions[valid]]
    return out


def tsmom_vt_signals(
    df_h4: pd.DataFrame,
    df_d1: pd.DataFrame,
    params: Mapping[str, Any] | None = None,
) -> pd.DataFrame:
    """Generate close-confirmed signals for ``TSMOM_VT_v0``.

    Rules (config/strategy.yaml, docs/MT5_INTEGRATION.md §3):

    - momentum vote: equal-weight sign of 20/60/120-day returns on H4 bars
      (``bars_per_day=6`` by default) [TSMOM], [CENTURY];
    - regime filter: long only when the last closed D1 close is above SMA200
      D1, short only when below (shorts are sized at ``short_size``, default
      0.5x) [CENTURY];
    - entry: close beyond the previous 20-day Donchian channel, confirmed on
      the H4 close [TSMOM], [TA-FOUND];
    - initial stop: ``2.5 * ATR(14, D1)``; trailing stop: chandelier
      ``extreme -/+ 3 * ATR(14, D1)``, monotonic (never loosens) [STOPLOSS];
    - exits: initial stop, trailing stop, ``time_stop_bars`` H4 bars, or a
      sign flip of the momentum vote [MOMENTUM-CRASHES].

    Returns a DataFrame indexed like ``df_h4`` with columns:

    - ``side``: target side at bar close, -1/0/+1;
    - ``entry``: entry price on the bar a trade opens, NaN otherwise;
    - ``stop``: initial stop price (the active stop is ``max(stop,
      trailing_stop)`` for longs and ``min(...)`` for shorts);
    - ``trailing_stop``: chandelier stop;
    - ``exit_reason``: ``stop``, ``trailing_stop``, ``time_stop``,
      ``signal_flip`` or None;
    - ``size_multiplier``: 1.0 for longs, ``short_size`` for shorts, 0 flat.

    Stops and trailing exits are checked on the following bars using the
    current high/low; an entry bar is never stopped by its own range.
    """
    p = _resolve_params(params)
    h4 = _prepare_frame(df_h4, "df_h4")
    d1 = _prepare_frame(df_d1, "df_d1")

    close = h4["close"]
    high = h4["high"]
    low = h4["low"]
    bars_per_day = p["bars_per_day"]
    donchian_bars = max(1, int(round(p["donchian_days"] * bars_per_day)))

    vote = tsmom_vote(close, lookbacks=p["lookbacks_days"], bars_per_day=bars_per_day)
    channel_high = donchian_high(high, donchian_bars).shift(1)
    channel_low = donchian_low(low, donchian_bars).shift(1)

    d1_close = d1["close"]
    d1_sma = sma(d1_close, p["sma_days"])
    d1_atr = atr(d1["high"], d1["low"], d1_close, p["atr_period"])
    d1_positions = _last_closed_positions(h4.index, d1.index)
    regime_close = _take_last_closed(d1_close, d1_positions)
    regime_sma = _take_last_closed(d1_sma, d1_positions)
    regime_atr = _take_last_closed(d1_atr, d1_positions)

    n = len(h4)
    side = np.zeros(n, dtype=int)
    entry = np.full(n, np.nan, dtype=float)
    stop = np.full(n, np.nan, dtype=float)
    trailing_stop = np.full(n, np.nan, dtype=float)
    exit_reason = np.empty(n, dtype=object)
    exit_reason[:] = None
    size_multiplier = np.zeros(n, dtype=float)

    position = 0
    entry_bar = -1
    entry_price = np.nan
    initial_stop = np.nan
    trailing_level = np.nan
    extreme = np.nan

    for i in range(n):
        # Stops active during bar i come from the previous close. Never test
        # the entry bar against its own range (the fill happens at its close).
        if position != 0 and i > entry_bar:
            if position > 0:
                if (
                    not np.isnan(trailing_level)
                    and low.iloc[i] <= trailing_level
                    and (np.isnan(initial_stop) or trailing_level > initial_stop)
                ):
                    side[i] = 0
                    stop[i] = trailing_level
                    trailing_stop[i] = trailing_level
                    exit_reason[i] = "trailing_stop"
                    position = 0
                    continue
                if not np.isnan(initial_stop) and low.iloc[i] <= initial_stop:
                    side[i] = 0
                    stop[i] = initial_stop
                    trailing_stop[i] = trailing_level
                    exit_reason[i] = "stop"
                    position = 0
                    continue
            else:
                if (
                    not np.isnan(trailing_level)
                    and high.iloc[i] >= trailing_level
                    and (np.isnan(initial_stop) or trailing_level < initial_stop)
                ):
                    side[i] = 0
                    stop[i] = trailing_level
                    trailing_stop[i] = trailing_level
                    exit_reason[i] = "trailing_stop"
                    position = 0
                    continue
                if not np.isnan(initial_stop) and high.iloc[i] >= initial_stop:
                    side[i] = 0
                    stop[i] = initial_stop
                    trailing_stop[i] = trailing_level
                    exit_reason[i] = "stop"
                    position = 0
                    continue

        if position > 0:
            extreme = max(extreme, high.iloc[i])
            if not np.isnan(regime_atr[i]):
                candidate = extreme - p["trailing_atr"] * regime_atr[i]
                trailing_level = candidate if np.isnan(trailing_level) else max(trailing_level, candidate)
            if i - entry_bar >= p["time_stop_bars"]:
                side[i] = 0
                stop[i] = initial_stop
                trailing_stop[i] = trailing_level
                exit_reason[i] = "time_stop"
                position = 0
                continue
            if vote.iloc[i] < 0:
                side[i] = 0
                stop[i] = initial_stop
                trailing_stop[i] = trailing_level
                exit_reason[i] = "signal_flip"
                position = 0
                continue
            side[i] = 1
            stop[i] = initial_stop
            trailing_stop[i] = trailing_level
            size_multiplier[i] = 1.0
            continue

        if position < 0:
            extreme = min(extreme, low.iloc[i])
            if not np.isnan(regime_atr[i]):
                candidate = extreme + p["trailing_atr"] * regime_atr[i]
                trailing_level = candidate if np.isnan(trailing_level) else min(trailing_level, candidate)
            if i - entry_bar >= p["time_stop_bars"]:
                side[i] = 0
                stop[i] = initial_stop
                trailing_stop[i] = trailing_level
                exit_reason[i] = "time_stop"
                position = 0
                continue
            if vote.iloc[i] > 0:
                side[i] = 0
                stop[i] = initial_stop
                trailing_stop[i] = trailing_level
                exit_reason[i] = "signal_flip"
                position = 0
                continue
            side[i] = -1
            stop[i] = initial_stop
            trailing_stop[i] = trailing_level
            size_multiplier[i] = p["short_size"]
            continue

        # Flat: only a close-confirmed breakout with regime and vote aligned.
        if (
            np.isnan(regime_atr[i])
            or np.isnan(regime_sma[i])
            or np.isnan(vote.iloc[i])
            or np.isnan(channel_high.iloc[i])
            or np.isnan(channel_low.iloc[i])
            or regime_atr[i] <= 0
        ):
            continue

        long_setup = (
            vote.iloc[i] > 0
            and regime_close[i] > regime_sma[i]
            and close.iloc[i] > channel_high.iloc[i]
        )
        short_setup = (
            vote.iloc[i] < 0
            and regime_close[i] < regime_sma[i]
            and close.iloc[i] < channel_low.iloc[i]
        )

        if long_setup:
            position = 1
            entry_bar = i
            entry_price = close.iloc[i]
            initial_stop = entry_price - p["initial_stop_atr"] * regime_atr[i]
            extreme = high.iloc[i]
            trailing_level = extreme - p["trailing_atr"] * regime_atr[i]
            side[i] = 1
            entry[i] = entry_price
            stop[i] = initial_stop
            trailing_stop[i] = trailing_level
            size_multiplier[i] = 1.0
        elif short_setup:
            position = -1
            entry_bar = i
            entry_price = close.iloc[i]
            initial_stop = entry_price + p["initial_stop_atr"] * regime_atr[i]
            extreme = low.iloc[i]
            trailing_level = extreme + p["trailing_atr"] * regime_atr[i]
            side[i] = -1
            entry[i] = entry_price
            stop[i] = initial_stop
            trailing_stop[i] = trailing_level
            size_multiplier[i] = p["short_size"]

    result = pd.DataFrame(
        {
            "side": side,
            "entry": entry,
            "stop": stop,
            "trailing_stop": trailing_stop,
            "size_multiplier": size_multiplier,
        },
        index=h4.index,
    )
    # Keep ``None`` (not NaN) for "no exit" in the object column.
    result["exit_reason"] = pd.Series(exit_reason, index=h4.index, dtype=object)
    return result[
        ["side", "entry", "stop", "trailing_stop", "exit_reason", "size_multiplier"]
    ]
