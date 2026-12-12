"""Position sizing for ``TSMOM_VT_v0``.

Pure functions only. The lot calculation follows docs/MT5_INTEGRATION.md §3
and config/risk.yaml: risk is always rounded down, never up.

Tags in square brackets refer to docs/research/LIBRARY.md.
"""

from __future__ import annotations

import math

__all__ = ["risk_to_lots", "vol_target_scale"]


def _positive(name: str, value: float, *, allow_zero: bool = False) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f"{name} must be {'non-negative' if allow_zero else 'positive'}, got {value!r}")
    return value


def risk_to_lots(
    equity: float,
    risk_pct: float,
    entry: float,
    stop: float,
    tick_size: float,
    tick_value: float,
    volume_min: float,
    volume_step: float,
    volume_max: float,
) -> float:
    """Convert a per-trade risk budget into MT5 lots, always rounding down.

    ``risk_cash = equity * risk_pct / 100`` (``risk_pct`` is in percentage
    points, e.g. ``0.5`` = 0.5% as in config/risk.yaml);
    ``ticks = |entry - stop| / tick_size``;
    ``lots = risk_cash / (ticks * tick_value)``; then floor to ``volume_step``
    and cap at ``volume_max``. A result below ``volume_min`` returns ``0.0``:
    the trade is skipped rather than risking more than allowed [KELLY],
    [VOLMAN].
    """
    equity = _positive("equity", equity, allow_zero=True)
    risk_pct = _positive("risk_pct", risk_pct, allow_zero=True)
    entry = float(entry)
    stop = float(stop)
    tick_size = _positive("tick_size", tick_size)
    tick_value = _positive("tick_value", tick_value)
    volume_min = _positive("volume_min", volume_min)
    volume_step = _positive("volume_step", volume_step)
    volume_max = _positive("volume_max", volume_max)

    if volume_max < volume_min:
        raise ValueError("volume_max must be >= volume_min")
    if not (math.isfinite(entry) and math.isfinite(stop)):
        return 0.0
    if equity == 0 or risk_pct == 0:
        return 0.0

    stop_distance_ticks = abs(entry - stop) / tick_size
    if not math.isfinite(stop_distance_ticks) or stop_distance_ticks <= 0:
        return 0.0

    risk_cash = equity * risk_pct / 100.0
    raw_lots = risk_cash / (stop_distance_ticks * tick_value)
    if not math.isfinite(raw_lots) or raw_lots <= 0:
        return 0.0

    # 1e-12 absorbs binary float noise at step boundaries; it is many orders
    # of magnitude below any broker volume_min.
    steps = math.floor(raw_lots / volume_step + 1e-12)
    lots = steps * volume_step

    if lots > volume_max:
        lots = math.floor(volume_max / volume_step + 1e-12) * volume_step
    if lots < volume_min:
        return 0.0
    return float(round(lots, 10))


def vol_target_scale(realized_vol: float, target_vol: float, cap: float) -> float:
    """Scale exposure inversely to realized volatility, capped.

    ``scale = min(target_vol / realized_vol, cap)``; non-positive or
    non-finite realized volatility returns ``0`` (fail safe, no trade), and
    ``cap`` is the maximum scale (config/risk.yaml ``max_leverage``)
    [VOLMAN], [BAB].
    """
    target_vol = _positive("target_vol", target_vol)
    cap = _positive("cap", cap, allow_zero=True)
    realized_vol = float(realized_vol)
    if not math.isfinite(realized_vol) or realized_vol <= 0:
        return 0.0
    if cap == 0:
        return 0.0
    return float(min(target_vol / realized_vol, cap))
