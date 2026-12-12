"""Deterministic technical indicators for the quant engine.

Pure functions: pandas/numpy in, pandas Series out. No I/O, no global state,
and no look-ahead: the value at bar ``t`` only uses bars up to ``t``.

Tags in square brackets refer to docs/research/LIBRARY.md.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

__all__ = [
    "atr",
    "donchian_high",
    "donchian_low",
    "efficiency_ratio",
    "realized_vol",
    "sma",
    "tsmom_vote",
]


def _as_series(values: pd.Series | Sequence[float] | np.ndarray, name: str) -> pd.Series:
    """Return a float Series copy without mutating the caller's object."""
    series = values if isinstance(values, pd.Series) else pd.Series(values)
    return series.astype(float).rename(name)


def _check_window(window: int) -> int:
    if not isinstance(window, (int, np.integer)) or window < 1:
        raise ValueError(f"window must be a positive integer, got {window!r}")
    return int(window)


def sma(values: pd.Series | Sequence[float] | np.ndarray, window: int) -> pd.Series:
    """Simple moving average: ``SMA_t = mean(x[t-w+1 .. t])``.

    The first ``window - 1`` values are NaN. Used by the regime filter
    ``close > sma_200d`` for longs [CENTURY].
    """
    window = _check_window(window)
    series = _as_series(values, "sma")
    return series.rolling(window=window, min_periods=window).mean()


def atr(
    high: pd.Series | Sequence[float] | np.ndarray,
    low: pd.Series | Sequence[float] | np.ndarray,
    close: pd.Series | Sequence[float] | np.ndarray,
    window: int = 14,
) -> pd.Series:
    """Wilder's Average True Range.

    ``TR_t = max(H_t - L_t, |H_t - C_(t-1)|, |L_t - C_(t-1)|)``.
    The first ATR is the mean of ``TR_1 .. TR_w``; afterwards
    ``ATR_t = ((w - 1) * ATR_(t-1) + TR_t) / w``.

    The first ``window`` values are NaN (bar 0 has no previous close).
    Stops use ``2.5 * ATR(14, D1)`` [STOPLOSS].
    """
    window = _check_window(window)
    high_s = _as_series(high, "high")
    low_s = _as_series(low, "low")
    close_s = _as_series(close, "close")
    if not (len(high_s) == len(low_s) == len(close_s)):
        raise ValueError("high, low and close must have the same length")

    prev_close = close_s.shift(1)
    true_range = pd.concat(
        [
            high_s - low_s,
            (high_s - prev_close).abs(),
            (low_s - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    # Bar 0 has no previous close: exclude it from the Wilder seed.
    tr = true_range.to_numpy(dtype=float, copy=True)
    if len(tr):
        tr[0] = np.nan

    out = np.full(len(tr), np.nan, dtype=float)
    if len(tr) > window:
        out[window] = np.nanmean(tr[1 : window + 1])
        for i in range(window + 1, len(tr)):
            out[i] = ((window - 1) * out[i - 1] + tr[i]) / window
    return pd.Series(out, index=close_s.index, name="atr")


def donchian_high(values: pd.Series | Sequence[float] | np.ndarray, window: int) -> pd.Series:
    """Donchian upper channel: ``HH_t = max(x[t-w+1 .. t])``.

    Includes the current bar; for a breakout confirmed on the close compare
    ``close`` with this channel shifted by one bar. The first ``window - 1``
    values are NaN [CENTURY], [TA-FOUND].
    """
    window = _check_window(window)
    series = _as_series(values, "donchian_high")
    return series.rolling(window=window, min_periods=window).max()


def donchian_low(values: pd.Series | Sequence[float] | np.ndarray, window: int) -> pd.Series:
    """Donchian lower channel: ``LL_t = min(x[t-w+1 .. t])``.

    Includes the current bar; for a breakdown confirmed on the close compare
    ``close`` with this channel shifted by one bar. The first ``window - 1``
    values are NaN [CENTURY], [TA-FOUND].
    """
    window = _check_window(window)
    series = _as_series(values, "donchian_low")
    return series.rolling(window=window, min_periods=window).min()


def realized_vol(
    close: pd.Series | Sequence[float] | np.ndarray,
    window: int = 20,
    periods_per_year: float = 252.0,
) -> pd.Series:
    """Annualized realized volatility of log returns.

    ``sigma_t = sqrt(periods_per_year) * std(ln(P_t / P_(t-1)), window, ddof=1)``.
    The first ``window`` values are NaN. Pass ``periods_per_year`` for the
    bar size (252 for D1, 252 * 6 for H4). Used by volatility targeting
    [VOLMAN], [BTC-HAR-JUMPS].
    """
    window = _check_window(window)
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")
    series = _as_series(close, "close")
    log_returns = np.log(series).diff()
    vol = log_returns.rolling(window=window, min_periods=window).std(ddof=1)
    return (vol * np.sqrt(periods_per_year)).rename("realized_vol")


def efficiency_ratio(
    close: pd.Series | Sequence[float] | np.ndarray,
    window: int = 20,
) -> pd.Series:
    """Kaufman efficiency ratio (trend quality).

    ``ER_t = |P_t - P_(t-w)| / sum(|P_i - P_(i-1)|, i=t-w+1 .. t)``.
    It lies in [0, 1] (1 = perfectly straight move). The first ``window``
    values are NaN; a zero denominator yields NaN [TSMOM], [TA-FOUND].
    """
    window = _check_window(window)
    series = _as_series(close, "close")
    direction = series.diff(window).abs()
    path = series.diff().abs().rolling(window=window, min_periods=window).sum()
    ratio = direction / path
    ratio = ratio.where(path != 0)
    return ratio.rename("efficiency_ratio")


def tsmom_vote(
    close: pd.Series | Sequence[float] | np.ndarray,
    lookbacks: Sequence[int] = (20, 60, 120),
    *,
    bars_per_day: float = 1.0,
) -> pd.Series:
    """Equal-weight time-series momentum vote in ``[-1, 1]``.

    For each lookback ``L`` the vote is ``sign(P_t / P_(t-L) - 1)``; the
    result is the mean of those signs, following ``lookbacks_days: [20, 60,
    120]`` in config/strategy.yaml. ``lookbacks`` are expressed in days;
    ``bars_per_day`` converts them to bars (H4 => 6). All lookbacks must be
    available, so the first ``max(lookbacks) * bars_per_day`` values are NaN
    and no partial warm-up vote is emitted [TSMOM], [CENTURY].
    """
    if not lookbacks:
        raise ValueError("lookbacks must not be empty")
    if bars_per_day <= 0:
        raise ValueError("bars_per_day must be positive")

    series = _as_series(close, "close")
    votes: list[pd.Series] = []
    for days in lookbacks:
        if days <= 0:
            raise ValueError(f"lookbacks must be positive, got {days!r}")
        bars = max(1, int(round(days * bars_per_day)))
        votes.append(np.sign(series / series.shift(bars) - 1.0))

    vote_frame = pd.concat(votes, axis=1)
    vote = vote_frame.mean(axis=1)
    vote = vote.where(vote_frame.notna().all(axis=1))
    return vote.rename("tsmom_vote")
