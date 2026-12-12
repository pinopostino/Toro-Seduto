"""Statistical primitives for the V1-V12 validation gates.

Pure functions only. The implementation uses ``numpy`` for moments and
``statistics.NormalDist`` for the normal CDF/quantile, so no SciPy dependency
is required.

Tags in square brackets refer to docs/research/LIBRARY.md:

- [DSR] The Deflated Sharpe Ratio (Bailey & López de Prado, 2014)
- [PSEUDO-MATH] Pseudo-Mathematics and Financial Charlatanism (2014)
- [HLZ] ...and the Cross-Section of Expected Returns (Harvey, Liu, Zhu, 2016)
"""

from __future__ import annotations

import math
from statistics import NormalDist
from typing import Sequence

import numpy as np

__all__ = [
    "deflated_sharpe_ratio",
    "expected_max_sharpe",
    "min_backtest_length_years",
    "probabilistic_sharpe_ratio",
    "sharpe",
    "t_stat",
]

EULER_GAMMA = 0.5772156649015329


def _finite_array(values: Sequence[float] | np.ndarray) -> np.ndarray | None:
    """Return a 1-D float array, or ``None`` when it is empty/non-finite."""
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size == 0 or not np.isfinite(arr).all():
        return None
    return arr


def _standard_deviation(arr: np.ndarray) -> float:
    """Sample standard deviation, exactly ``0.0`` for a constant series.

    ``np.std`` of a constant float array can be a tiny non-zero number because
    of the subtraction of the mean, so an explicit range check keeps the
    ``std == 0`` contract of the public functions.
    """
    if float(np.ptp(arr)) == 0.0:
        return 0.0
    return float(np.std(arr, ddof=1))


def sharpe(returns: Sequence[float] | np.ndarray, periods_per_year: float) -> float:
    """Annualised Sharpe ratio of a return series.

    ``SR = mean(returns) / std(returns, ddof=1)`` and
    ``SR_annual = SR * sqrt(periods_per_year)``.
    Less than two observations, a zero standard deviation, non-finite data or
    a non-positive ``periods_per_year`` return ``float('nan')``.
    """
    try:
        periods = float(periods_per_year)
    except (TypeError, ValueError):
        return float("nan")
    if not math.isfinite(periods) or periods <= 0:
        return float("nan")
    arr = _finite_array(returns)
    if arr is None or arr.size < 2:
        return float("nan")
    std = _standard_deviation(arr)
    if not math.isfinite(std) or std == 0.0:
        return float("nan")
    return float(np.mean(arr) / std * math.sqrt(periods))


def probabilistic_sharpe_ratio(
    returns: Sequence[float] | np.ndarray,
    sr_benchmark_per_period: float = 0.0,
) -> float:
    """Probability that the true Sharpe exceeds a benchmark ([DSR]).

    With per-period Sharpe ``SR = mean/std`` (``ddof=1``), ``T`` observations,
    sample skewness ``g3`` and non-excess kurtosis ``g4``:

        PSR = Phi( (SR - SR*) * sqrt(T - 1)
                   / sqrt(1 - g3*SR + (g4 - 1)/4 * SR^2) )

    ``Phi`` is the standard normal CDF. A non-positive or non-finite square
    root argument, fewer than two observations or a zero standard deviation
    return ``float('nan')``. Skewness and kurtosis use the biased moment
    ratios (the convention of the DSR paper and ``scipy.stats`` defaults).
    """
    arr = _finite_array(returns)
    if arr is None or arr.size < 2:
        return float("nan")
    if sr_benchmark_per_period is None or not math.isfinite(float(sr_benchmark_per_period)):
        return float("nan")

    n = arr.size
    mean = float(np.mean(arr))
    std = _standard_deviation(arr)
    if not math.isfinite(std) or std == 0.0:
        return float("nan")
    sr = mean / std

    centered = arr - mean
    m2 = float(np.mean(centered**2))
    if not math.isfinite(m2) or m2 <= 0.0:
        return float("nan")
    g3 = float(np.mean(centered**3)) / m2**1.5
    g4 = float(np.mean(centered**4)) / m2**2

    variance = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr**2
    if not math.isfinite(variance) or variance <= 0.0:
        return float("nan")

    z = (sr - float(sr_benchmark_per_period)) * math.sqrt(n - 1) / math.sqrt(variance)
    return float(NormalDist().cdf(z))


def expected_max_sharpe(n_trials: int, var_sharpe_per_period: float) -> float:
    """Expected maximum Sharpe of ``n_trials`` independent zero-skill trials.

    ``SR0 = sqrt(var) * ((1-gamma)*Z(1 - 1/N) + gamma*Z(1 - 1/(N*e)))``
    with Euler-Mascheroni ``gamma`` and the standard normal quantile ``Z``
    ([DSR], [PSEUDO-MATH]). ``N == 1`` returns ``0.0`` because there is no
    selection bias.
    """
    if not isinstance(n_trials, (int, np.integer)) or int(n_trials) != n_trials:
        raise ValueError(f"n_trials must be an integer, got {n_trials!r}")
    n = int(n_trials)
    if n < 1:
        raise ValueError(f"n_trials must be >= 1, got {n}")
    variance = float(var_sharpe_per_period)
    if not math.isfinite(variance) or variance < 0.0:
        raise ValueError(f"var_sharpe_per_period must be finite and >= 0, got {variance!r}")
    if n == 1 or variance == 0.0:
        return 0.0

    z = NormalDist().inv_cdf
    scale = (1.0 - EULER_GAMMA) * z(1.0 - 1.0 / n) + EULER_GAMMA * z(1.0 - 1.0 / (n * math.e))
    return float(math.sqrt(variance) * scale)


def deflated_sharpe_ratio(
    returns: Sequence[float] | np.ndarray,
    n_trials: int,
    var_sharpe_per_period: float,
) -> float:
    """PSR against the expected maximum Sharpe of ``n_trials`` trials ([DSR]).

    ``DSR = PSR(SR* = expected_max_sharpe(n_trials, var))``. It answers:
    given how many configurations were tried, is the observed Sharpe still
    distinguishable from the best of ``n_trials`` zero-skill strategies?
    """
    benchmark = expected_max_sharpe(n_trials, var_sharpe_per_period)
    return probabilistic_sharpe_ratio(returns, sr_benchmark_per_period=benchmark)


def min_backtest_length_years(n_trials: int, target_sharpe_annual: float) -> float:
    """Minimum backtest length that makes ``n_trials`` worth of search honest.

    ``MinBTL = ( ((1-gamma)*Z(1 - 1/N) + gamma*Z(1 - 1/(N*e)))
                 / target_sharpe_annual )^2`` ([PSEUDO-MATH]).

    ``N == 1`` returns ``0.0`` (no multiple-testing inflation). A non-positive
    target Sharpe is rejected because the formula is not meaningful there.
    """
    if not isinstance(n_trials, (int, np.integer)) or int(n_trials) != n_trials:
        raise ValueError(f"n_trials must be an integer, got {n_trials!r}")
    n = int(n_trials)
    if n < 1:
        raise ValueError(f"n_trials must be >= 1, got {n}")
    target = float(target_sharpe_annual)
    if not math.isfinite(target) or target <= 0.0:
        raise ValueError(f"target_sharpe_annual must be finite and > 0, got {target!r}")
    if n == 1:
        return 0.0

    z = NormalDist().inv_cdf
    scale = (1.0 - EULER_GAMMA) * z(1.0 - 1.0 / n) + EULER_GAMMA * z(1.0 - 1.0 / (n * math.e))
    return float((scale / target) ** 2)


def t_stat(values: Sequence[float] | np.ndarray) -> float:
    """One-sample t-statistic ``mean / (std(ddof=1) / sqrt(n))`` ([HLZ]).

    Fewer than two observations, non-finite data or a zero standard deviation
    return ``float('nan')`` rather than an infinite value.
    """
    arr = _finite_array(values)
    if arr is None or arr.size < 2:
        return float("nan")
    std = _standard_deviation(arr)
    if not math.isfinite(std) or std == 0.0:
        return float("nan")
    return float(np.mean(arr) / (std / math.sqrt(arr.size)))
