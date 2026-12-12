"""Statistical validation gates (V1-V12) for Toro Seduto edges.

Pure calculation modules, plus :func:`toro.validation.trials.load_trials`
which reads the append-only trial log. Public API:

- :func:`sharpe`, :func:`probabilistic_sharpe_ratio`,
  :func:`expected_max_sharpe`, :func:`deflated_sharpe_ratio`,
  :func:`min_backtest_length_years`, :func:`t_stat`;
- :func:`probability_of_backtest_overfitting` (CSCV);
- :func:`bootstrap_sharpe_ci`, :func:`monte_carlo_drawdown`,
  :func:`plateau_ok`;
- :func:`load_trials`, :func:`trial_stats`;
- :func:`gate_report`.

Tags in square brackets refer to docs/research/LIBRARY.md.
"""

from toro.validation.gates import gate_report
from toro.validation.pbo import probability_of_backtest_overfitting
from toro.validation.robustness import bootstrap_sharpe_ci, monte_carlo_drawdown, plateau_ok
from toro.validation.stats import (
    deflated_sharpe_ratio,
    expected_max_sharpe,
    min_backtest_length_years,
    probabilistic_sharpe_ratio,
    sharpe,
    t_stat,
)
from toro.validation.trials import load_trials, trial_stats

__all__ = [
    "bootstrap_sharpe_ci",
    "deflated_sharpe_ratio",
    "expected_max_sharpe",
    "gate_report",
    "load_trials",
    "min_backtest_length_years",
    "monte_carlo_drawdown",
    "plateau_ok",
    "probabilistic_sharpe_ratio",
    "probability_of_backtest_overfitting",
    "sharpe",
    "t_stat",
    "trial_stats",
]
