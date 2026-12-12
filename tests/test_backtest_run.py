import json

import numpy as np
import pandas as pd
import pytest

from toro.research import backtest_run as br

SPEC = {"name": "SYM", "point": 0.01, "digits": 2, "tick_size": 0.01, "tick_value": 0.01, "tick_value_loss": 0.01,
        "volume_min": 0.01, "volume_step": 0.01, "volume_max": 100.0, "contract_size": 1.0, "stops_level": 0,
        "freeze_level": 0, "filling_mode": 2, "swap_long": -0.5, "swap_short": -0.5, "swap_triple_day": 3,
        "trade_mode": 4, "commission_per_lot": 0.0}


@pytest.fixture
def history(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "HISTORY", tmp_path / "history")
    monkeypatch.setattr(br, "OUT", tmp_path / "backtests")
    (tmp_path / "history").mkdir()
    rng = np.random.default_rng(7)
    idx = pd.date_range("2021-01-01", "2025-06-30", freq="4h")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.01, len(idx))))
    h4 = pd.DataFrame({"open": np.r_[close[0], close[:-1]], "close": close}, index=idx)
    h4["high"] = h4[["open", "close"]].max(axis=1) * 1.002
    h4["low"] = h4[["open", "close"]].min(axis=1) * 0.998
    h4["spread"] = 2.0
    d1 = h4.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    h4.to_parquet(tmp_path / "history" / "SYM_H4.parquet")
    d1.to_parquet(tmp_path / "history" / "SYM_D1.parquet")
    (tmp_path / "history" / "specs.json").write_text(json.dumps({"SYM": SPEC}))
    return tmp_path


def test_backtest_run_excludes_holdout_and_logs_trial(history):
    log = history / "trial_log.jsonl"
    out, rows = br.run(["SYM"], initial_equity=10_000, slippage_points=5, include_holdout=False, trial_log_path=log)
    assert "error" not in rows[0], rows[0]
    assert rows[0]["to"] < "2025-01-01"                 # holdout never touched by default
    assert (out / "summary.md").exists() and (out / "SYM_trades.csv").exists()
    assert len(log.read_text().splitlines()) == 1        # every run is a trial


def test_missing_history_is_reported_not_raised(history):
    _, rows = br.run(["NOPE"], initial_equity=10_000, slippage_points=5, include_holdout=False,
                     trial_log_path=history / "t.jsonl")
    assert "error" in rows[0]
