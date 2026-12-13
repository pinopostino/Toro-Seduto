"""Code-only DATA_QA gate: reject bad bars before the desk can trade on them.

Prompt reference: ``agents/quant/data_qa.md`` —
"garbage in → no trade. You are the cheapest veto on the desk", with the checks
"gaps outside normal market closures, duplicate bars, last-bar jump vs ATR,
broker price vs 2nd source" and "Weekend/holiday gaps in session calendar are normal".

Pure and deterministic: takes a DataFrame and returns a list of failed-check labels.
The input is never mutated and nothing is read from disk or the network.
"""

from __future__ import annotations

import re
from datetime import timedelta

import numpy as np
import pandas as pd

_REQUIRED_COLUMNS = ("open", "high", "low", "close", "spread")
_NEW_YORK = "America/New_York"


def _bar_duration(timeframe: str) -> timedelta:
    """Parse H4/D1/M15-style timeframes (unit first, or count first)."""
    match = re.fullmatch(r"\s*([MHWD])\s*(\d+)\s*|\s*(\d+)\s*([MHWD])\s*",
                         str(timeframe), re.IGNORECASE)
    if not match:
        raise ValueError(f"unsupported timeframe: {timeframe!r}")
    unit = (match.group(1) or match.group(4)).upper()
    count = int(match.group(2) or match.group(3))
    return {
        "M": timedelta(minutes=count),
        "H": timedelta(hours=count),
        "D": timedelta(days=count),
        "W": timedelta(weeks=count),
    }[unit]


def _to_utc(ts: pd.Timestamp) -> pd.Timestamp:
    """Normalize a possibly-naive timestamp to a tz-aware UTC Timestamp."""
    out = pd.Timestamp(ts)
    if out.tzinfo is None:
        return out.tz_localize("UTC")
    return out.tz_convert("UTC")


def _weekend_overlap(start: pd.Timestamp, end: pd.Timestamp) -> timedelta:
    """Time in [start, end) inside the forex weekend: Friday 17:00 -> Sunday 17:00 New York time."""
    if end <= start:
        return timedelta(0)
    total = timedelta(0)
    wall = start.tz_convert(_NEW_YORK).tz_localize(None)
    monday = (wall - timedelta(days=wall.weekday())).normalize() - timedelta(days=7)
    last = end.tz_convert(_NEW_YORK).tz_localize(None) + timedelta(days=7)
    while monday <= last:
        friday_close = (monday + timedelta(days=4, hours=17)).tz_localize(_NEW_YORK).tz_convert("UTC")
        sunday_open = (monday + timedelta(days=6, hours=17)).tz_localize(_NEW_YORK).tz_convert("UTC")
        lo, hi = max(start, friday_close), min(end, sunday_open)
        if hi > lo:
            total += hi - lo
        monday += timedelta(days=7)
    return total


def _has_weekend(market: str) -> bool:
    """Crypto trades through the weekend; fx/index (and any session market) do not."""
    return str(market).strip().lower() != "crypto"


def _elapsed(start: pd.Timestamp, end: pd.Timestamp, market: str) -> timedelta:
    span = end - start
    if _has_weekend(market):
        span -= _weekend_overlap(start, end)
    return span


def check_bars(
    df: pd.DataFrame,
    timeframe: str,
    now_utc: pd.Timestamp,
    market: str = "fx",
    reference_close: float | None = None,
    typical_spread: float | None = None,
) -> list[str]:
    """Return failed-check labels in prompt order; an empty list means the bars pass.

    Labels: ``not sorted``, ``duplicate bars``, ``stale``, ``gap``,
    ``ohlc inconsistent``, ``jump``, ``price deviation``.
    """
    duration = _bar_duration(timeframe)
    failed: list[str] = []

    if df is None or len(df) == 0:
        return ["stale"]

    missing = [col for col in _REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")

    idx = pd.DatetimeIndex(df.index)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    now = _to_utc(now_utc)

    if not idx.is_monotonic_increasing:
        failed.append("not sorted")
    if idx.has_duplicates:
        failed.append("duplicate bars")

    # Work on a sorted copy for the value-based checks; the caller's frame is untouched.
    order = np.argsort(idx.to_numpy(), kind="stable")
    work_idx = idx[order]
    opens = df["open"].to_numpy(dtype=float)[order]
    highs = df["high"].to_numpy(dtype=float)[order]
    lows = df["low"].to_numpy(dtype=float)[order]
    closes = df["close"].to_numpy(dtype=float)[order]
    n = len(work_idx)

    # 1. Stale: the last *closed* bar ended more than two durations ago.
    closed = np.flatnonzero(work_idx + duration <= now)
    if len(closed) == 0:
        failed.append("stale")
    elif _elapsed(work_idx[closed[-1]] + duration, now, market) > 2 * duration:
        failed.append("stale")

    # 2. Gap: more than one bar of market time between two consecutive opens.
    # Weekend time is subtracted for fx/index, so Fri->Mon is not a gap.
    for i in range(1, n):
        if _elapsed(work_idx[i - 1], work_idx[i], market) > duration:
            failed.append("gap")
            break

    # 3. OHLC consistency (and positive, finite prices).
    for o, h, lo, c in zip(opens, highs, lows, closes):
        if (
            not (np.isfinite(o) and np.isfinite(h) and np.isfinite(lo) and np.isfinite(c))
            or min(o, h, lo, c) <= 0
            or lo > min(o, c)
            or h < max(o, c)
        ):
            failed.append("ohlc inconsistent")
            break

    # 4. Jump: last close vs previous close against a simple ATR(14) of the
    # preceding bars (true range uses the previous bar's close).
    if n >= 3:
        true_ranges = [
            max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
            for i in range(1, n - 1)
        ]
        atr14 = float(np.mean(true_ranges[-14:]))
        jump = abs(closes[-1] - closes[-2])
        if np.isfinite(atr14) and (jump > 6 * atr14 if atr14 > 0 else jump > 0):
            failed.append("jump")

    # 5. Deviation from a second source, expressed in typical spreads.
    if reference_close is not None and typical_spread is not None:
        if abs(closes[-1] - float(reference_close)) > 3 * float(typical_spread):
            failed.append("price deviation")

    return failed
