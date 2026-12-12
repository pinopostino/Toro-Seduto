"""Trial-log helpers: every backtest attempt is a trial ([PSEUDO-MATH]).

The backtester appends one JSON object per run to ``data/trial_log.jsonl``.
These helpers read that append-only log and turn it into the trial count and
Sharpe dispersion used by the Deflated Sharpe Ratio.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

__all__ = ["load_trials", "trial_stats"]


def load_trials(path: str | Path = "data/trial_log.jsonl", edge_id: str | None = None) -> pd.DataFrame:
    """Load the append-only trial log, one row per valid JSON record.

    Missing files return an empty DataFrame, and malformed lines or lines that
    are not JSON objects are skipped. Nested objects (``metrics``, ``period``)
    are flattened with dotted column names by ``pandas.json_normalize``.
    ``edge_id`` filters the rows when the column exists.
    """
    target = Path(path)
    if not target.exists():
        return pd.DataFrame()

    records: list[dict[str, Any]] = []
    with target.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                records.append(record)

    if not records:
        return pd.DataFrame()

    frame = pd.json_normalize(records)
    if edge_id is not None and "edge_id" in frame.columns:
        frame = frame[frame["edge_id"] == edge_id].reset_index(drop=True)
    return frame


def _metric_series(frame: pd.DataFrame, key: str) -> np.ndarray | None:
    """Extract ``metrics.<key>`` from flattened, nested or flat trial frames."""
    flattened = f"metrics.{key}"
    if flattened in frame.columns:
        return pd.to_numeric(frame[flattened], errors="coerce").to_numpy(dtype=float)
    if "metrics" in frame.columns:
        values = frame["metrics"].map(
            lambda item: item.get(key) if isinstance(item, Mapping) else None
        )
        return pd.to_numeric(values, errors="coerce").to_numpy(dtype=float)
    if key in frame.columns:
        return pd.to_numeric(frame[key], errors="coerce").to_numpy(dtype=float)
    return None


def trial_stats(trials: pd.DataFrame) -> dict[str, Any]:
    """Trial count and per-period Sharpe variance across all attempts.

    The engine stores an annualised Sharpe and the row's ``periods_per_year``;
    each value is converted with ``sharpe_per_period = sharpe_annual /
    sqrt(periods_per_year)``. The variance is the sample variance (``ddof=1``)
    of the finite per-period values. With fewer than two valid rows the
    variance is ``0.0``: ``expected_max_sharpe`` then returns ``0`` for a
    single trial anyway.
    """
    if trials is None or len(trials) == 0:
        return {"n_trials": 0, "var_sharpe_per_period": 0.0}

    n_trials = int(len(trials))
    annual = _metric_series(trials, "sharpe")
    periods = _metric_series(trials, "periods_per_year")
    if annual is None or periods is None:
        return {"n_trials": n_trials, "var_sharpe_per_period": 0.0}

    with np.errstate(divide="ignore", invalid="ignore"):
        per_period = annual / np.sqrt(periods)
    valid = np.isfinite(per_period) & np.isfinite(periods) & (periods > 0)
    values = per_period[valid]
    if values.size >= 2:
        variance = float(np.var(values, ddof=1))
        if not math.isfinite(variance):
            variance = 0.0
    else:
        variance = 0.0
    return {"n_trials": n_trials, "var_sharpe_per_period": variance}
