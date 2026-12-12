"""Event-driven backtesting for the ``TSMOM_VT_v0`` edge.

Public API:
    run_backtest   -- single-symbol, close-confirmed signal execution;
    BacktestResult -- trades, equity curve and metrics of one run;
    DEFAULT_TRIAL_LOG -- append-only ``data/trial_log.jsonl`` used by V1-V12.
"""

from toro.backtest.engine import DEFAULT_TRIAL_LOG, BacktestResult, run_backtest

__all__ = ["DEFAULT_TRIAL_LOG", "BacktestResult", "run_backtest"]
