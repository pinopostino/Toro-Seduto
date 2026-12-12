"""Robustness checks for the validation gates ([PBO], [PSEUDO-MATH]).

Pure functions only: bootstrap confidence intervals, Monte-Carlo drawdowns and
parameter-plateau checks. No file or network access.
"""

from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np
import pandas as pd

from toro.validation.stats import sharpe

__all__ = ["bootstrap_sharpe_ci", "monte_carlo_drawdown", "plateau_ok"]


def bootstrap_sharpe_ci(
    returns: Sequence[float] | np.ndarray,
    periods_per_year: float,
    n_boot: int = 2000,
    block: int = 20,
    alpha: float = 0.05,
    seed: int = 0,
) -> tuple[float, float]:
    """Moving-block bootstrap confidence interval for the annualised Sharpe.

    Contiguous blocks of ``block`` observations are drawn with replacement
    until the series reaches its original length; the annualised Sharpe is
    recomputed on every sample and the ``alpha/2`` and ``1 - alpha/2``
    percentiles are returned. Block resampling preserves local serial
    dependence that an i.i.d. bootstrap would destroy.

    Fewer than two observations or no finite bootstrap samples return
    ``(nan, nan)``.
    """
    arr = np.asarray(returns, dtype=float).ravel()
    arr = arr[np.isfinite(arr)]
    if arr.size < 2:
        return (float("nan"), float("nan"))
    try:
        periods = float(periods_per_year)
    except (TypeError, ValueError) as exc:
        raise ValueError("periods_per_year must be finite and > 0") from exc
    if not math.isfinite(periods) or periods <= 0:
        raise ValueError("periods_per_year must be finite and > 0")
    if not isinstance(n_boot, (int, np.integer)) or n_boot < 1:
        raise ValueError("n_boot must be an integer >= 1")
    if not isinstance(block, (int, np.integer)) or block < 1:
        raise ValueError("block must be an integer >= 1")
    if not 0.0 < float(alpha) < 1.0:
        raise ValueError("alpha must be in (0, 1)")

    n = arr.size
    block = min(int(block), n)
    blocks_needed = math.ceil(n / block)
    rng = np.random.default_rng(int(seed))

    values: list[float] = []
    for _ in range(int(n_boot)):
        starts = rng.integers(0, n - block + 1, size=blocks_needed)
        sample = np.concatenate([arr[start : start + block] for start in starts])[:n]
        value = sharpe(sample, periods)
        if math.isfinite(value):
            values.append(value)

    if len(values) < 2:
        return (float("nan"), float("nan"))
    low, high = np.percentile(values, [100.0 * float(alpha) / 2.0, 100.0 * (1.0 - float(alpha) / 2.0)])
    return (float(low), float(high))


def monte_carlo_drawdown(
    trade_pnls: Sequence[float] | np.ndarray,
    initial_equity: float,
    n_sims: int = 5000,
    seed: int = 0,
) -> dict[str, float]:
    """Percentiles of the maximum drawdown under random trade ordering.

    The realised P&Ls are permuted without replacement ``n_sims`` times,
    an equity path is rebuilt from ``initial_equity`` and the maximum
    drawdown is recorded. Results are **percentage points** of equity
    (e.g. ``12.5`` means a 12.5% drawdown), so they can be compared directly
    with ``kill_switch.max_drawdown_pct`` in config/risk.yaml.
    """
    pnls = np.asarray(trade_pnls, dtype=float).ravel()
    if not np.isfinite(pnls).all():
        raise ValueError("trade_pnls must contain only finite values")
    try:
        initial = float(initial_equity)
    except (TypeError, ValueError) as exc:
        raise ValueError("initial_equity must be finite and > 0") from exc
    if not math.isfinite(initial) or initial <= 0:
        raise ValueError("initial_equity must be finite and > 0")
    if not isinstance(n_sims, (int, np.integer)) or n_sims < 1:
        raise ValueError("n_sims must be an integer >= 1")
    if pnls.size == 0:
        return {"p50": 0.0, "p95": 0.0, "p99": 0.0}

    rng = np.random.default_rng(int(seed))
    drawdowns = np.empty(int(n_sims), dtype=float)
    for i in range(int(n_sims)):
        ordered = rng.permutation(pnls)
        equity = initial + np.cumsum(ordered)
        peak = np.maximum.accumulate(equity)
        drawdowns[i] = float(np.max((peak - equity) / peak)) * 100.0

    p50, p95, p99 = np.percentile(drawdowns, [50.0, 95.0, 99.0])
    return {"p50": float(p50), "p95": float(p95), "p99": float(p99)}


def _native(value: Any) -> Any:
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    return value


def plateau_ok(
    grid: pd.DataFrame,
    param_cols: list[str],
    metric: str = "sharpe",
    tol: float = 0.2,
    min_ratio: float = 0.7,
) -> dict[str, Any]:
    """Check that the best parameter set sits on a plateau, not a spike.

    The best row is the one with the highest ``metric``. A neighbour is any
    other row whose *every* parameter is within ``tol`` relative distance of
    the best value (``|x - best| <= tol * |best|``). The plateau is acceptable
    when at least one neighbour exists and every neighbour keeps at least
    ``min_ratio`` of the best metric. Rows with missing parameters or metric
    are ignored.

    Returns ``{"ok", "best", "worst_neighbor_ratio", "n_neighbors"}``; with no
    neighbour ``ok`` is ``False`` (a single point proves no plateau).
    """
    if not isinstance(grid, pd.DataFrame):
        raise TypeError("grid must be a pandas DataFrame")
    if grid.empty:
        raise ValueError("grid must not be empty")
    if not param_cols:
        raise ValueError("param_cols must not be empty")
    missing = [column for column in [*param_cols, metric] if column not in grid.columns]
    if missing:
        raise ValueError(f"grid is missing columns: {missing}")
    if not math.isfinite(float(tol)) or tol < 0:
        raise ValueError("tol must be finite and >= 0")
    if not math.isfinite(float(min_ratio)):
        raise ValueError("min_ratio must be finite")

    try:
        param_values = grid[param_cols].to_numpy(dtype=float)
        metric_values = grid[metric].to_numpy(dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("parameter and metric columns must be numeric") from exc

    valid = np.isfinite(param_values).all(axis=1) & np.isfinite(metric_values)
    if not valid.any():
        raise ValueError("grid has no row with finite parameters and metric")
    param_values = param_values[valid]
    metric_values = metric_values[valid]
    valid_positions = np.flatnonzero(valid)

    best = int(np.argmax(metric_values))
    best_params = param_values[best]
    best_metric = float(metric_values[best])

    close = np.isclose(param_values, best_params, rtol=float(tol), atol=0.0)
    neighbour_mask = close.all(axis=1)
    neighbour_mask[best] = False

    neighbour_metrics = metric_values[neighbour_mask]
    n_neighbors = int(neighbour_metrics.size)
    if n_neighbors == 0:
        worst_ratio = 0.0
        ok = False
    else:
        worst_metric = float(np.min(neighbour_metrics))
        if best_metric == 0.0:
            worst_ratio = 1.0 if worst_metric >= 0.0 else 0.0
        else:
            worst_ratio = worst_metric / best_metric
        ok = bool(np.all(neighbour_metrics >= float(min_ratio) * best_metric))

    best_row = grid.iloc[int(valid_positions[best])]
    return {
        "ok": ok,
        "best": {str(key): _native(value) for key, value in best_row.items()},
        "worst_neighbor_ratio": float(worst_ratio),
        "n_neighbors": n_neighbors,
    }
