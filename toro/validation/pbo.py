"""Probability of Backtest Overfitting via CSCV ([PBO], [PSEUDO-MATH]).

Combinatorially Symmetric Cross-Validation (Bailey, Borwein, López de Prado
and Zhu, 2015) measures how often the in-sample winner underperforms
out-of-sample. A high PBO means the parameter choice is likely overfitted.
"""

from __future__ import annotations

import itertools
import math
import random
from typing import Any

import numpy as np
import pandas as pd

__all__ = ["probability_of_backtest_overfitting"]


def _column_sharpe(matrix: np.ndarray) -> np.ndarray:
    """Per-column ``mean/std(ddof=1)``; undefined columns are ``-inf``."""
    mean = matrix.mean(axis=0)
    std = matrix.std(axis=0, ddof=1)
    spread = matrix.max(axis=0) - matrix.min(axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        values = np.where(spread == 0.0, -np.inf, mean / std)
    values = np.asarray(values, dtype=float)
    values[~np.isfinite(values)] = -np.inf
    return values


def _sample_combinations(
    n_blocks: int,
    k: int,
    cap: int | None,
    seed: int,
) -> list[tuple[int, ...]]:
    """All combinations, or a reproducible random sample when there are many."""
    total = math.comb(n_blocks, k)
    if cap is None or cap >= total:
        return list(itertools.combinations(range(n_blocks), k))

    if cap < 1:
        raise ValueError("max_combinations must be >= 1")

    rng = random.Random(seed)
    if cap * 2 > total:
        everything = list(itertools.combinations(range(n_blocks), k))
        return sorted(rng.sample(everything, cap))

    chosen: set[tuple[int, ...]] = set()
    while len(chosen) < cap:
        chosen.add(tuple(sorted(rng.sample(range(n_blocks), k))))
    return sorted(chosen)


def probability_of_backtest_overfitting(
    perf_matrix: pd.DataFrame,
    n_blocks: int = 16,
    max_combinations: int | None = 5000,
    seed: int = 0,
) -> dict[str, Any]:
    """Estimate the PBO of the best configuration with CSCV ([PBO]).

    Parameters
    ----------
    perf_matrix:
        Rows are periods (e.g. daily returns), columns are the configurations
        that were tried. At least two columns are required.
    n_blocks:
        Number of contiguous, equal-length blocks. Must be even; the rows left
        over at the end are discarded. Half the blocks form the in-sample set,
        the other half the out-of-sample set.
    max_combinations:
        If the number of block combinations exceeds this, a reproducible random
        sample of that size is used (seed = ``seed``). ``None`` uses all.
    seed:
        Seed for the combination sampling.

    Returns
    -------
    dict
        ``{"pbo": fraction of logits <= 0, "n_combinations": int,
        "logits": list[float]}``. The logit is
        ``ln(w / (1 - w))`` with ``w = rank_oos / (N + 1)`` and rank 1 = worst,
        N = best out-of-sample.
    """
    if not isinstance(perf_matrix, pd.DataFrame):
        raise TypeError("perf_matrix must be a pandas DataFrame")
    if perf_matrix.shape[1] < 2:
        raise ValueError("perf_matrix must have at least two configuration columns")
    if not isinstance(n_blocks, (int, np.integer)) or int(n_blocks) != n_blocks:
        raise ValueError(f"n_blocks must be an integer, got {n_blocks!r}")
    n_blocks = int(n_blocks)
    if n_blocks < 2:
        raise ValueError("n_blocks must be >= 2")
    if n_blocks % 2 != 0:
        raise ValueError("n_blocks must be even")
    n_rows = len(perf_matrix)
    if n_blocks > n_rows:
        raise ValueError("n_blocks cannot exceed the number of rows")

    try:
        matrix = perf_matrix.to_numpy(dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("perf_matrix must contain only numeric values") from exc
    if not np.isfinite(matrix).all():
        raise ValueError("perf_matrix must contain only finite values")

    block_size = n_rows // n_blocks
    if block_size < 1:
        raise ValueError("not enough rows to build the requested blocks")
    blocks = [
        matrix[i * block_size : (i + 1) * block_size]
        for i in range(n_blocks)
    ]

    half = n_blocks // 2
    if max_combinations is not None:
        max_combinations = int(max_combinations)
    combinations = _sample_combinations(n_blocks, half, max_combinations, int(seed))

    n_configs = matrix.shape[1]
    logits: list[float] = []
    for combination in combinations:
        in_sample_set = set(combination)
        out_of_sample_set = [i for i in range(n_blocks) if i not in in_sample_set]
        in_sample = np.concatenate([blocks[i] for i in combination], axis=0)
        out_of_sample = np.concatenate([blocks[i] for i in out_of_sample_set], axis=0)

        is_sharpe = _column_sharpe(in_sample)
        oos_sharpe = _column_sharpe(out_of_sample)
        best = int(np.argmax(is_sharpe))
        rank = int(np.sum(oos_sharpe < oos_sharpe[best])) + 1
        w = rank / (n_configs + 1)
        logits.append(float(math.log(w / (1.0 - w))))

    pbo = float(sum(1 for logit in logits if logit <= 0.0) / len(logits))
    return {"pbo": pbo, "n_combinations": len(logits), "logits": logits}
