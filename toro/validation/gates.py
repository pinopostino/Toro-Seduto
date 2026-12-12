"""V1-V12 validation gates for promoting an edge to paper ([DSR], [PBO], [HLZ]).

Each gate returns ``{"status", "value", "threshold", "reason"}`` with status
``pass``, ``fail`` or ``not_computable``. A missing input never becomes a
``pass``: it becomes ``not_computable`` with a reason explaining what is
needed. The mapping to knowledge/RULES.md §V is:

- V1  trial log non-empty and backtest at least as long as MinBTL;
- V2  Deflated Sharpe Ratio >= 0.95;
- V3  PBO (CSCV) <= 0.10;
- V4  t-stat of returns >= 3;
- V5  walk-forward / CPCV (reported elsewhere);
- V6  survive 2x costs (needs a second backtest);
- V7  at least 100 out-of-sample trades;
- V8  parameter plateau: neighbours keep >= 70% of the best metric;
- V9  stress windows (reported elsewhere);
- V10 Monte-Carlo p95 drawdown < 0.7 x kill-switch drawdown;
- V11 beats buy-and-hold and naive TSMOM (reported elsewhere);
- V12 wash-trading-prone venues excluded (reported elsewhere).
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd

from toro.validation.pbo import probability_of_backtest_overfitting
from toro.validation.robustness import monte_carlo_drawdown, plateau_ok
from toro.validation.stats import (
    deflated_sharpe_ratio,
    min_backtest_length_years,
    sharpe,
    t_stat,
)
from toro.validation.trials import trial_stats

__all__ = ["gate_report"]


def _gate(
    status: str,
    value: Any = None,
    threshold: Any = None,
    reason: str = "",
) -> dict[str, Any]:
    return {"status": status, "value": value, "threshold": threshold, "reason": reason}


def _not_computable(reason: str) -> dict[str, Any]:
    return _gate("not_computable", None, None, reason)


def _clean_returns(returns: Sequence[float] | np.ndarray | None) -> np.ndarray | None:
    if returns is None:
        return None
    arr = np.asarray(returns, dtype=float).ravel()
    if arr.size < 2 or not np.isfinite(arr).all():
        return None
    return arr


def _clean_periods(periods_per_year: float | None) -> float | None:
    if periods_per_year is None:
        return None
    try:
        value = float(periods_per_year)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return value


def _equity_series(equity: Any) -> pd.Series | None:
    if equity is None:
        return None
    if isinstance(equity, pd.DataFrame):
        if "equity" not in equity.columns or len(equity) == 0:
            return None
        series = equity["equity"].astype(float)
    elif isinstance(equity, pd.Series):
        series = equity.astype(float)
    else:
        return None
    if len(series) == 0 or not np.isfinite(series.to_numpy()).all():
        return None
    return series


def _initial_equity(equity: Any) -> float | None:
    series = _equity_series(equity)
    if series is None:
        return None
    value = float(series.iloc[0])
    return value if math.isfinite(value) and value > 0 else None


def _elapsed_years(equity: Any, n_returns: int, periods_per_year: float) -> float:
    series = _equity_series(equity)
    if series is not None and len(series) >= 2 and isinstance(series.index, pd.DatetimeIndex):
        seconds = (series.index[-1] - series.index[0]).total_seconds()
        if seconds > 0:
            return float(seconds / (365.25 * 24.0 * 3600.0))
    return float(n_returns / periods_per_year)


def _v1(returns: np.ndarray | None, equity: Any, trials_df: Any, periods: float | None) -> dict[str, Any]:
    if returns is None or periods is None or trials_df is None:
        return _not_computable("servono rendimenti, periods_per_year e trial log")
    n_trials = int(len(trials_df))
    if n_trials < 1:
        return _gate(
            "fail",
            n_trials,
            1,
            "trial log vuoto: ogni configurazione provata deve essere registrata",
        )

    observed = sharpe(returns, periods)
    if not math.isfinite(observed) or observed <= 0:
        return _not_computable("Sharpe osservato non calcolabile o non positivo")

    years = _elapsed_years(equity, returns.size, periods)
    min_btl = min_backtest_length_years(n_trials, observed)
    status = "pass" if years >= min_btl else "fail"
    return _gate(
        status,
        float(years),
        float(min_btl),
        f"n_trials={n_trials}, Sharpe={observed:.3f}, MinBTL={min_btl:.2f} anni",
    )


def _v2(returns: np.ndarray | None, trials_df: Any) -> dict[str, Any]:
    if returns is None or trials_df is None or len(trials_df) < 1:
        return _not_computable("servono rendimenti e almeno una riga nel trial log")
    stats = trial_stats(trials_df)
    dsr = deflated_sharpe_ratio(
        returns,
        n_trials=int(stats["n_trials"]),
        var_sharpe_per_period=float(stats["var_sharpe_per_period"]),
    )
    if not math.isfinite(dsr):
        return _not_computable("DSR non calcolabile (Sharpe o varianza non definite)")
    return _gate(
        "pass" if dsr >= 0.95 else "fail",
        float(dsr),
        0.95,
        f"n_trials={stats['n_trials']}, var_sharpe={stats['var_sharpe_per_period']:.4f}",
    )


def _v3(perf_matrix: pd.DataFrame | None) -> dict[str, Any]:
    if perf_matrix is None:
        return _not_computable("serve la matrice di performance IS/OOS (perf_matrix)")
    if not isinstance(perf_matrix, pd.DataFrame) or perf_matrix.empty:
        return _not_computable("perf_matrix deve essere un DataFrame non vuoto")
    try:
        result = probability_of_backtest_overfitting(perf_matrix)
    except (TypeError, ValueError) as exc:
        return _not_computable(f"PBO non calcolabile: {exc}")
    pbo = float(result["pbo"])
    return _gate(
        "pass" if pbo <= 0.10 else "fail",
        pbo,
        0.10,
        f"{result['n_combinations']} combinazioni CSCV",
    )


def _v4(returns: np.ndarray | None) -> dict[str, Any]:
    if returns is None:
        return _not_computable("servono i rendimenti per il t-stat")
    value = t_stat(returns)
    if not math.isfinite(value):
        return _not_computable("t-stat non calcolabile (varianza nulla)")
    return _gate(
        "pass" if value >= 3.0 else "fail",
        float(value),
        3.0,
        "nuovo segnale: t-stat >= 3 [HLZ]",
    )


def _v7(n_oos_trades: int | None) -> dict[str, Any]:
    if n_oos_trades is None:
        return _not_computable("serve il numero di trade out-of-sample")
    try:
        value = int(n_oos_trades)
    except (TypeError, ValueError):
        return _not_computable("n_oos_trades non è un intero")
    return _gate(
        "pass" if value >= 100 else "fail",
        value,
        100,
        "almeno 100 trade out-of-sample",
    )


def _v8(
    plateau_grid: pd.DataFrame | None,
    param_cols: list[str] | None,
) -> dict[str, Any]:
    if plateau_grid is None or param_cols is None:
        return _not_computable("servono plateau_grid e param_cols")
    try:
        result = plateau_ok(plateau_grid, list(param_cols))
    except (TypeError, ValueError) as exc:
        return _not_computable(f"plateau non calcolabile: {exc}")
    return _gate(
        "pass" if result["ok"] else "fail",
        float(result["worst_neighbor_ratio"]),
        0.7,
        f"{result['n_neighbors']} vicini entro ±20%, best={result['best']}",
    )


def _v10(
    trades: Sequence[Mapping[str, Any]] | None,
    equity: Any,
    kill_switch_dd_pct: float | None,
) -> dict[str, Any]:
    if trades is None or len(trades) == 0:
        return _not_computable("servono i trade per il Monte-Carlo drawdown")
    if kill_switch_dd_pct is None:
        return _not_computable("serve kill_switch.max_drawdown_pct")
    try:
        dd_limit = float(kill_switch_dd_pct)
    except (TypeError, ValueError):
        return _not_computable("kill_switch_dd_pct non è numerico")
    if not math.isfinite(dd_limit) or dd_limit <= 0:
        return _not_computable("kill_switch_dd_pct deve essere positivo")

    initial = _initial_equity(equity)
    if initial is None:
        return _not_computable("serve la curva di equity per l'equity iniziale")
    try:
        pnls = [float(trade["net_pnl"]) for trade in trades]
    except (KeyError, TypeError, ValueError):
        return _not_computable("i trade devono contenere net_pnl numerico")
    if not np.isfinite(pnls).all():
        return _not_computable("net_pnl contiene valori non finiti")

    result = monte_carlo_drawdown(pnls, initial)
    p95 = float(result["p95"])
    threshold = 0.7 * dd_limit
    return _gate(
        "pass" if p95 < threshold else "fail",
        p95,
        threshold,
        f"p95={p95:.2f}% vs 0.7 x {dd_limit:.1f}%",
    )


def gate_report(
    *,
    returns: Sequence[float] | np.ndarray | None,
    trades: Sequence[Mapping[str, Any]] | None,
    equity: Any,
    trials_df: pd.DataFrame | None,
    kill_switch_dd_pct: float | None,
    periods_per_year: float | None,
    plateau_grid: pd.DataFrame | None = None,
    param_cols: list[str] | None = None,
    perf_matrix: pd.DataFrame | None = None,
    n_oos_trades: int | None = None,
) -> dict[str, dict[str, Any]]:
    """Evaluate the V1-V12 gates and return one result per gate.

    Inputs that are not supplied produce ``not_computable``; the function
    never guesses a value and never upgrades a missing input to ``pass``.
    V5, V6, V9, V11 and V12 require evidence that does not live in the
    backtest output (walk-forward report, doubled-cost rerun, stress windows,
    benchmark comparison, venue audit), so they are always marked
    ``not_computable`` here with a pointer to where to verify them.
    """
    clean_returns = _clean_returns(returns)
    periods = _clean_periods(periods_per_year)

    return {
        "V1": _v1(clean_returns, equity, trials_df, periods),
        "V2": _v2(clean_returns, trials_df),
        "V3": _v3(perf_matrix),
        "V4": _v4(clean_returns),
        "V5": _not_computable(
            "da verificare nel report del backtest (walk-forward/CPCV purged + embargo)"
        ),
        "V6": _not_computable(
            "richiede un secondo backtest con costi x2: da verificare nel report del backtest"
        ),
        "V7": _v7(n_oos_trades),
        "V8": _v8(plateau_grid, param_cols),
        "V9": _not_computable("da verificare nel report del backtest (finestre di stress)"),
        "V10": _v10(trades, equity, kill_switch_dd_pct),
        "V11": _not_computable(
            "da verificare nel report del backtest (buy-and-hold e TSMOM naive)"
        ),
        "V12": _not_computable(
            "da verificare nel report del backtest (venue wash-trading)"
        ),
    }
