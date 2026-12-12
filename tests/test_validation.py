"""Tests for the V1-V12 statistical validation package."""

import json
import math

import numpy as np
import pandas as pd
import pytest

from toro.validation import (
    bootstrap_sharpe_ci,
    deflated_sharpe_ratio,
    expected_max_sharpe,
    gate_report,
    load_trials,
    min_backtest_length_years,
    monte_carlo_drawdown,
    plateau_ok,
    probabilistic_sharpe_ratio,
    probability_of_backtest_overfitting,
    sharpe,
    t_stat,
    trial_stats,
)

BASE = np.array([0.01, -0.005, 0.02, 0.0, 0.005, -0.002, 0.015, -0.01])


def test_sharpe_of_constant_series_is_nan():
    assert math.isnan(sharpe([0.01] * 100, 252.0))
    assert math.isnan(sharpe([0.01], 252.0))


def test_sharpe_matches_manual_value():
    returns = np.array([0.01, -0.005, 0.02, 0.0, 0.005, -0.002, 0.015, -0.01])
    expected = (returns.mean() / returns.std(ddof=1)) * math.sqrt(252.0)
    assert sharpe(returns, 252.0) == pytest.approx(expected)


def test_psr_is_half_at_its_own_sharpe():
    returns = np.tile(BASE, 40)
    per_period = returns.mean() / returns.std(ddof=1)
    assert probabilistic_sharpe_ratio(returns, per_period) == pytest.approx(0.5)


def test_psr_grows_with_sample_length():
    short = probabilistic_sharpe_ratio(np.tile(BASE, 2), 0.0)
    long = probabilistic_sharpe_ratio(np.tile(BASE, 40), 0.0)
    assert long > short


def test_expected_max_sharpe_grows_with_trials_and_is_zero_for_one():
    assert expected_max_sharpe(1, 0.01) == 0.0
    values = [expected_max_sharpe(n, 0.01) for n in (2, 10, 100)]
    assert values[0] < values[1] < values[2]


def test_dsr_is_not_above_psr_with_zero_benchmark():
    returns = np.random.default_rng(3).normal(0.0004, 0.01, size=500)
    psr_zero = probabilistic_sharpe_ratio(returns, 0.0)
    dsr = deflated_sharpe_ratio(returns, n_trials=10, var_sharpe_per_period=0.01)
    assert expected_max_sharpe(10, 0.01) > 0.0
    assert dsr <= psr_zero + 1e-12


def test_min_backtest_length_is_zero_for_one_trial_and_rejects_bad_target():
    assert min_backtest_length_years(1, 1.0) == 0.0
    assert min_backtest_length_years(10, 1.0) > 0.0
    with pytest.raises(ValueError):
        min_backtest_length_years(10, 0.0)


def test_t_stat_matches_manual_value():
    values = np.array([0.01, 0.02, 0.03, 0.04])
    expected = values.mean() / (values.std(ddof=1) / math.sqrt(values.size))
    assert t_stat(values) == pytest.approx(expected)


def test_pbo_is_near_zero_when_one_column_always_wins():
    rng = np.random.default_rng(7)
    matrix = rng.normal(0.0, 0.01, size=(64, 5))
    matrix[:, 0] = 0.02 + rng.normal(0.0, 0.001, size=64)
    result = probability_of_backtest_overfitting(pd.DataFrame(matrix), n_blocks=8, seed=0)
    assert result["pbo"] <= 0.10
    assert result["n_combinations"] == 70


def test_pbo_is_around_half_for_pure_noise():
    noise = pd.DataFrame(np.random.default_rng(6).normal(0.0, 0.01, size=(640, 20)))
    result = probability_of_backtest_overfitting(noise, n_blocks=16, seed=0)
    assert 0.30 <= result["pbo"] <= 0.70
    assert result["n_combinations"] == 5000


def test_pbo_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        probability_of_backtest_overfitting(pd.DataFrame(np.zeros((10, 1))))
    with pytest.raises(ValueError):
        probability_of_backtest_overfitting(pd.DataFrame(np.zeros((10, 2))), n_blocks=3)
    with pytest.raises(ValueError):
        probability_of_backtest_overfitting(pd.DataFrame(np.zeros((10, 2))), n_blocks=5)


def test_monte_carlo_drawdown_is_zero_for_all_positive_pnls():
    result = monte_carlo_drawdown([10.0, 5.0, 3.0, 1.0], initial_equity=1000.0, n_sims=200, seed=0)
    assert result["p50"] == pytest.approx(0.0)
    assert result["p95"] == pytest.approx(0.0)
    assert result["p99"] == pytest.approx(0.0)


def test_bootstrap_sharpe_ci_is_ordered_and_finite():
    returns = np.random.default_rng(11).normal(0.001, 0.01, size=500)
    low, high = bootstrap_sharpe_ci(returns, periods_per_year=252.0, n_boot=200, seed=0)
    assert math.isfinite(low) and math.isfinite(high)
    assert low <= high


def test_plateau_ok_on_flat_grid():
    grid = pd.DataFrame(
        {
            "x": [1.0, 1.05, 0.95],
            "y": [1.0, 1.0, 1.0],
            "sharpe": [1.0, 1.0, 1.0],
        }
    )
    result = plateau_ok(grid, ["x", "y"])
    assert result["ok"] is True
    assert result["n_neighbors"] == 2
    assert result["worst_neighbor_ratio"] == pytest.approx(1.0)


def test_plateau_ok_rejects_isolated_spike():
    spike = pd.DataFrame(
        {
            "x": [1.0, 1.1, 3.0],
            "y": [1.0, 1.0, 1.0],
            "sharpe": [2.0, 0.5, 1.0],
        }
    )
    result = plateau_ok(spike, ["x", "y"], min_ratio=0.7)
    assert result["ok"] is False
    assert result["n_neighbors"] == 1
    assert result["worst_neighbor_ratio"] == pytest.approx(0.25)


def test_plateau_ok_rejects_row_without_neighbours():
    solo = pd.DataFrame({"x": [1.0, 3.0], "y": [1.0, 1.0], "sharpe": [2.0, 1.0]})
    result = plateau_ok(solo, ["x", "y"])
    assert result["ok"] is False
    assert result["n_neighbors"] == 0
    assert result["worst_neighbor_ratio"] == pytest.approx(0.0)


def test_load_trials_ignores_corrupt_lines(tmp_path):
    path = tmp_path / "trial_log.jsonl"
    lines = [
        json.dumps({"edge_id": "e1", "metrics": {"sharpe": 1.0, "periods_per_year": 252.0}}),
        "{this is not json",
        json.dumps({"edge_id": "e1", "metrics": {"sharpe": 2.0, "periods_per_year": 252.0}}),
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    frame = load_trials(path)
    assert len(frame) == 2
    assert "metrics.sharpe" in frame.columns


def test_load_trials_missing_file_is_empty(tmp_path):
    assert load_trials(tmp_path / "absent.jsonl").empty


def test_trial_stats_converts_annual_to_per_period_variance(tmp_path):
    path = tmp_path / "trial_log.jsonl"
    records = [
        {"edge_id": "e1", "metrics": {"sharpe": 1.0, "periods_per_year": 252.0}},
        {"edge_id": "e1", "metrics": {"sharpe": 3.0, "periods_per_year": 252.0}},
    ]
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")

    stats = trial_stats(load_trials(path, edge_id="e1"))
    assert stats["n_trials"] == 2
    assert stats["var_sharpe_per_period"] == pytest.approx(2.0 / 252.0)


def test_gate_report_never_passes_missing_inputs():
    report = gate_report(
        returns=None,
        trades=None,
        equity=None,
        trials_df=None,
        kill_switch_dd_pct=None,
        periods_per_year=None,
    )
    assert set(report) == {f"V{index}" for index in range(1, 13)}
    for gate in report.values():
        assert set(gate) == {"status", "value", "threshold", "reason"}
        assert gate["status"] == "not_computable"
        assert gate["status"] != "pass"


def test_gate_v4_uses_t_stat_threshold():
    returns = np.random.default_rng(5).normal(0.002, 0.01, size=1000)
    report = gate_report(
        returns=returns,
        trades=None,
        equity=None,
        trials_df=None,
        kill_switch_dd_pct=None,
        periods_per_year=252.0,
    )
    assert report["V4"]["status"] == "pass"
    assert report["V4"]["value"] > 3.0
    assert report["V3"]["status"] == "not_computable"
