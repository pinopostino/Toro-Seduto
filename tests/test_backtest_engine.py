"""Tests for the event-driven TSMOM_VT_v0 backtester.

Every test uses synthetic H4/D1 frames and replaces the signal generator with
a deterministic fake, so the assertions are about execution mechanics only:
next-bar fills, stop/gap handling, swaps, costs, sizing and kill-switches.
"""

from __future__ import annotations

import json
from typing import Any, Sequence

import numpy as np
import pandas as pd
import pytest

from toro.backtest import engine as bt_engine
from toro.backtest.engine import BacktestResult, run_backtest

START = "2024-01-01 00:00"  # Monday, needed by the triple-swap test.
HAND_BARS = [
    (100.0, 101.0, 99.0, 100.0),
    (100.0, 101.0, 99.0, 100.0),
    (100.5, 102.0, 100.0, 101.0),
    (101.0, 101.5, 100.5, 101.0),
    (101.0, 101.5, 100.5, 101.0),
    (102.0, 102.5, 101.5, 102.0),
    (102.0, 103.0, 101.0, 102.0),
]
HAND_SIDES = [0, 1, 1, 1, 0, 0, 0]


def _h4(rows: Sequence[tuple[float, float, float, float]], *, spread: float | None = None) -> pd.DataFrame:
    index = pd.date_range(START, periods=len(rows), freq="4h")
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index)
    if spread is not None:
        frame["spread"] = float(spread)
    return frame


def _d1(start: pd.Timestamp | None = None) -> pd.DataFrame:
    start = pd.Timestamp(START) - pd.Timedelta(days=80) if start is None else start
    index = pd.date_range(start, periods=100, freq="D")
    return pd.DataFrame(
        {
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.0,
        },
        index=index,
    )


def _symbol(**overrides: float) -> dict[str, float]:
    spec = {
        "point": 0.01,
        "tick_size": 0.01,
        "tick_value": 1.0,
        "volume_min": 0.01,
        "volume_step": 0.01,
        "volume_max": 100.0,
        "contract_size": 1.0,
        "swap_long": 0.0,
        "swap_short": 0.0,
        "swap_triple_day": 3,  # MT5 Wednesday
        "commission_per_lot": 0.0,
    }
    spec.update(overrides)
    return spec


def _risk(
    *,
    max_risk_pct: float = 0.5,
    max_trades_per_day: float = 3.0,
    cooldown_hours: float = 0.0,
    daily_loss_pct: float = 100.0,
    max_drawdown_pct: float = 100.0,
) -> dict[str, Any]:
    return {
        "per_trade": {"max_risk_pct_equity": max_risk_pct},
        "governor": {
            "max_new_trades_per_day": max_trades_per_day,
            "cooldown_after_stop_hours": cooldown_hours,
        },
        "kill_switch": {
            "daily_loss_pct": daily_loss_pct,
            "max_drawdown_pct": max_drawdown_pct,
        },
    }


def _signal_frame(
    index: pd.DatetimeIndex,
    sides: Sequence[int],
    *,
    stop: float,
    trailing: float | None = None,
    size_multiplier: float = 1.0,
) -> pd.DataFrame:
    n = len(index)
    stops = np.full(n, float(stop), dtype=float)
    trails = stops.copy() if trailing is None else np.full(n, float(trailing), dtype=float)
    sizes = np.full(n, float(size_multiplier), dtype=float)
    frame = pd.DataFrame(
        {
            "side": np.asarray(sides, dtype=int),
            "entry": np.full(n, np.nan, dtype=float),
            "stop": stops,
            "trailing_stop": trails,
            "size_multiplier": sizes,
        },
        index=index,
    )
    frame["exit_reason"] = pd.Series([None] * n, index=index, dtype=object)
    return frame[
        ["side", "entry", "stop", "trailing_stop", "exit_reason", "size_multiplier"]
    ]


def _install_signals(
    monkeypatch: pytest.MonkeyPatch,
    sides: Sequence[int],
    *,
    stop: float,
    trailing: float | None = None,
    size_multiplier: float = 1.0,
) -> None:
    def fake(h4: pd.DataFrame, d1: pd.DataFrame, params: Any = None) -> pd.DataFrame:
        return _signal_frame(
            h4.index,
            sides,
            stop=stop,
            trailing=trailing,
            size_multiplier=size_multiplier,
        )

    monkeypatch.setattr(bt_engine, "tsmom_vt_signals", fake)


def _run(
    tmp_path: Any,
    h4: pd.DataFrame,
    *,
    symbol: dict[str, float] | None = None,
    risk: dict[str, Any] | None = None,
    **kwargs: Any,
) -> BacktestResult:
    return run_backtest(
        h4,
        _d1(),
        symbol or _symbol(),
        risk or _risk(),
        initial_equity=10_000.0,
        trial_log_path=tmp_path / "trial_log.jsonl",
        **kwargs,
    )


def test_hand_computed_pnl_next_bar_entry_and_exit(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    h4 = _h4(HAND_BARS)
    _install_signals(monkeypatch, HAND_SIDES, stop=95.5)

    result = _run(tmp_path, h4)

    assert len(result.trades) == 1
    trade = result.trades[0]

    # Signal at close of bar 1 -> fill at the open of bar 2.
    assert trade["entry_time"] == h4.index[2]
    assert trade["entry_price"] == pytest.approx(100.5)
    assert trade["entry_fill"] == pytest.approx(100.5)
    # Flat signal at close of bar 4 -> fill at the open of bar 5.
    assert trade["exit_time"] == h4.index[5]
    assert trade["exit_price"] == pytest.approx(102.0)
    assert trade["exit_reason"] == "signal"

    # 0.5% of 10,000 = 50 risk; stop 5.0 away = 500 ticks of 1.0 -> 0.10 lots.
    assert trade["lots"] == pytest.approx(0.1)
    assert trade["risk_amount"] == pytest.approx(50.0)
    # 1.5 price points x (0.1 lot * 1.0 / 0.01) = 15.0.
    assert trade["gross_pnl"] == pytest.approx(15.0)
    assert trade["net_pnl"] == pytest.approx(15.0)
    assert trade["total_costs"] == pytest.approx(0.0)
    assert trade["swap"] == pytest.approx(0.0)
    assert trade["r_multiple"] == pytest.approx(0.3)
    assert trade["turnover"] == pytest.approx((100.5 + 102.0) * 0.1 * 1.0)

    assert result.metrics["final_equity"] == pytest.approx(10_015.0)
    assert result.metrics["n_trades"] == 1
    assert result.metrics["hit_rate"] == pytest.approx(1.0)
    assert result.metrics["average_r"] == pytest.approx(0.3)
    assert result.equity_curve["equity"].iloc[-1] == pytest.approx(10_015.0)

    for key in (
        "cagr",
        "volatility",
        "sharpe",
        "sortino",
        "max_drawdown",
        "calmar",
        "hit_rate",
        "average_r",
        "turnover",
        "total_costs",
    ):
        assert key in result.metrics


def test_entry_happens_at_next_open_not_at_signal_close(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    bars = list(HAND_BARS)
    # Bar 1 closes at 100, bar 2 opens at 101: the fill must use 101.
    bars[2] = (101.0, 102.5, 100.5, 102.0)
    h4 = _h4(bars)
    _install_signals(monkeypatch, HAND_SIDES, stop=95.5)

    result = _run(tmp_path, h4)

    trade = result.trades[0]
    assert h4["close"].iloc[1] == pytest.approx(100.0)
    assert trade["entry_time"] == h4.index[2]
    assert trade["entry_price"] == pytest.approx(101.0)


def test_gap_through_stop_exits_at_open_not_at_stop(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    bars = [
        (100.0, 101.0, 99.0, 100.0),
        (100.0, 101.0, 99.0, 100.0),
        (100.0, 101.0, 99.5, 100.0),
        (90.0, 92.0, 89.0, 91.0),  # opens below the 95 stop
        (91.0, 92.0, 90.0, 91.0),
    ]
    h4 = _h4(bars)
    _install_signals(monkeypatch, [0, 1, 1, 1, 1], stop=95.0)

    result = _run(tmp_path, h4)

    trade = result.trades[0]
    assert trade["stop"] == pytest.approx(95.0)
    assert trade["exit_time"] == h4.index[3]
    assert trade["exit_price"] == pytest.approx(90.0)
    assert trade["exit_price"] != trade["stop"]
    assert trade["exit_reason"] == "stop"
    assert trade["net_pnl"] == pytest.approx((90.0 - 100.0) * 10.0)


def test_triple_swap_on_mt5_wednesday(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    bars = [(100.0, 100.5, 99.5, 100.0)] * 22
    sides = [0] + [1] * 19 + [0, 0]
    h4 = _h4(bars)
    _install_signals(monkeypatch, sides, stop=95.0)

    result = _run(
        tmp_path,
        h4,
        symbol=_symbol(swap_long=-1.0, swap_short=-1.0),
    )

    trade = result.trades[0]
    assert trade["entry_time"] == h4.index[2]  # Monday 08:00
    assert trade["exit_time"] == h4.index[21]  # Thursday 12:00
    # Rollovers: Tue 00 (1x), Wed 00 (3x), Thu 00 (1x) = 5 x -1.0 x 0.1 lot.
    assert trade["swap"] == pytest.approx(-0.5)
    assert trade["gross_pnl"] == pytest.approx(0.0)
    assert trade["net_pnl"] == pytest.approx(-0.5)
    assert result.metrics["total_costs"] == pytest.approx(0.5)


def test_costs_reduce_pnl_and_are_reported_per_item(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_signals(monkeypatch, HAND_SIDES, stop=95.5)

    clean = _run(tmp_path, _h4(HAND_BARS))
    charged = _run(
        tmp_path,
        _h4(HAND_BARS, spread=20.0),
        symbol=_symbol(commission_per_lot=2.0),
        slippage_points=5.0,
    )

    clean_trade = clean.trades[0]
    trade = charged.trades[0]
    qty = trade["lots"] * 1.0 / 0.01

    assert trade["net_pnl"] < clean_trade["net_pnl"]
    assert trade["spread_cost"] > 0.0
    assert trade["slippage_cost"] > 0.0
    assert trade["commission"] > 0.0

    # Half spread on entry + half on exit = one full 20-point spread.
    assert trade["spread_cost"] == pytest.approx(20.0 * 0.01 * qty)
    # Slippage is paid on both legs: 2 x 5 points.
    assert trade["slippage_cost"] == pytest.approx(2.0 * 5.0 * 0.01 * qty)
    # Commission per lot on entry and exit.
    assert trade["commission"] == pytest.approx(2.0 * 2.0 * trade["lots"])

    assert trade["net_pnl"] == pytest.approx(
        trade["gross_pnl"]
        - trade["spread_cost"]
        - trade["slippage_cost"]
        - trade["commission"]
        + trade["swap"]
    )
    assert trade["entry_fill"] > trade["entry_price"]  # long pays up
    assert trade["exit_fill"] < trade["exit_price"]  # long sells down


def test_zero_lots_means_no_trade(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_signals(monkeypatch, HAND_SIDES, stop=95.5)

    result = _run(tmp_path, _h4(HAND_BARS), symbol=_symbol(volume_min=1.0))

    assert result.trades == []
    assert result.metrics["n_trades"] == 0
    assert result.metrics["final_equity"] == pytest.approx(10_000.0)
    assert (result.equity_curve["position"] == 0).all()
    assert (tmp_path / "trial_log.jsonl").exists()


def test_daily_kill_switch_halts_until_next_day(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    loss_bar = (84.0, 85.0, 83.0, 84.0)
    flat_bar = (100.0, 101.0, 99.0, 100.0)
    bars = [
        flat_bar,  # Mon 00
        flat_bar,  # Mon 04
        flat_bar,  # Mon 08 entry
        loss_bar,  # Mon 12 gap through the 95 stop -> -160 = -1.6%
        loss_bar,  # Mon 16
        loss_bar,  # Mon 20
        flat_bar,  # Tue 00
        flat_bar,  # Tue 04
        flat_bar,  # Tue 08 second entry
        flat_bar,  # Tue 12
    ]
    sides = [0, 1, 1, 0, 1, 1, 0, 1, 1, 1]
    h4 = _h4(bars)
    _install_signals(monkeypatch, sides, stop=95.0)

    result = _run(
        tmp_path,
        h4,
        risk=_risk(daily_loss_pct=1.0, max_drawdown_pct=100.0),
    )

    assert len(result.trades) == 2
    first = result.trades[0]
    assert first["exit_time"] == h4.index[3]
    assert first["exit_price"] == pytest.approx(84.0)
    assert first["exit_reason"] == "stop"

    # The same-day 0 -> 1 transition at Mon 20 is blocked by the kill-switch;
    # trading resumes only on Tuesday.
    second = result.trades[1]
    assert second["entry_time"] == h4.index[8]
    assert second["entry_time"].date() > first["exit_time"].date()
    assert all(trade["entry_time"].date() > first["exit_time"].date() for trade in result.trades[1:])


def test_max_drawdown_kill_switch_turns_system_off(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    loss_bar = (84.0, 85.0, 83.0, 84.0)
    flat_bar = (100.0, 101.0, 99.0, 100.0)
    bars = [
        flat_bar,
        flat_bar,
        flat_bar,
        loss_bar,
        loss_bar,
        loss_bar,
        flat_bar,
        flat_bar,
        flat_bar,
        flat_bar,
    ]
    sides = [0, 1, 1, 0, 1, 1, 0, 1, 1, 1]
    h4 = _h4(bars)
    _install_signals(monkeypatch, sides, stop=95.0)

    result = _run(
        tmp_path,
        h4,
        risk=_risk(daily_loss_pct=100.0, max_drawdown_pct=1.0),
    )

    # One gap loss is >1% of equity: the system is off for the rest of the run.
    assert len(result.trades) == 1
    assert result.trades[0]["exit_price"] == pytest.approx(84.0)
    assert result.metrics["max_drawdown"] >= 0.015
    assert (result.equity_curve["position"].iloc[3:] == 0).all()


def test_short_uses_half_size_multiplier(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    bars = [
        (100.0, 101.0, 99.0, 100.0),
        (100.0, 101.0, 99.0, 100.0),
        (100.0, 100.5, 99.5, 100.0),
        (98.0, 98.5, 97.5, 98.0),
        (96.0, 96.5, 95.5, 96.0),
        (95.0, 95.5, 94.5, 95.0),
        (95.0, 95.5, 94.5, 95.0),
    ]
    h4 = _h4(bars)
    _install_signals(monkeypatch, [0, -1, -1, -1, 0, 0, 0], stop=105.0, size_multiplier=0.5)

    result = _run(tmp_path, h4)

    trade = result.trades[0]
    assert trade["side"] == -1
    assert trade["entry_price"] == pytest.approx(100.0)
    assert trade["exit_price"] == pytest.approx(95.0)
    # 0.5% x 0.5 = 0.25% of 10,000 = 25 risk / 5.0 points = 0.05 lots.
    assert trade["lots"] == pytest.approx(0.05)
    assert trade["risk_amount"] == pytest.approx(25.0)
    assert trade["gross_pnl"] == pytest.approx(25.0)
    assert trade["net_pnl"] == pytest.approx(25.0)
    assert trade["r_multiple"] == pytest.approx(1.0)


def test_cooldown_after_stop_blocks_the_next_entry(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    loss_bar = (84.0, 85.0, 83.0, 84.0)
    flat_bar = (100.0, 101.0, 99.0, 100.0)
    bars = [
        flat_bar,  # Mon 00
        flat_bar,  # Mon 04
        flat_bar,  # Mon 08 entry
        loss_bar,  # Mon 12 gap through the 95 stop
        flat_bar,  # Mon 16
        flat_bar,  # Mon 20 (blocked: inside the 12h cooldown)
        flat_bar,  # Tue 00
        flat_bar,  # Tue 04
        flat_bar,  # Tue 08 second entry
        flat_bar,  # Tue 12
    ]
    sides = [0, 1, 1, 0, 1, 1, 0, 1, 1, 1]
    h4 = _h4(bars)
    _install_signals(monkeypatch, sides, stop=95.0)

    result = _run(
        tmp_path,
        h4,
        risk=_risk(cooldown_hours=12.0, daily_loss_pct=100.0, max_drawdown_pct=100.0),
    )

    assert len(result.trades) == 2
    assert result.trades[0]["exit_time"] == h4.index[3]
    # The Mon 20 transition falls inside exit + 12h; the next one is Tue 08.
    assert result.trades[1]["entry_time"] == h4.index[8]


def test_trial_log_appends_one_line_per_run(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_signals(monkeypatch, HAND_SIDES, stop=95.5)
    log_path = tmp_path / "nested" / "trial_log.jsonl"
    h4 = _h4(HAND_BARS)

    run_backtest(
        h4,
        _d1(),
        _symbol(),
        _risk(),
        params={"variant": 1},
        trial_log_path=log_path,
    )
    run_backtest(
        h4,
        _d1(),
        _symbol(),
        _risk(),
        params={"variant": 2},
        trial_log_path=log_path,
    )

    records = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 2
    for record in records:
        assert record["edge_id"] == "TSMOM_VT_v0"
        assert record["symbol"] == "SYMBOL"
        assert record["period"]["start"] == h4.index[0].isoformat()
        assert record["period"]["end"] == h4.index[-1].isoformat()
        assert record["period"]["bars"] == len(h4)
        assert record["n_trades"] == 1
        assert record["metrics"]["n_trades"] == 1
        assert len(record["params_hash"]) == 64
    assert records[0]["params_hash"] != records[1]["params_hash"]
