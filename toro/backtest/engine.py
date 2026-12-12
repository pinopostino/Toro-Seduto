"""Event-driven backtester for ``TSMOM_VT_v0`` on one symbol at a time.

The engine consumes already-computed H4/D1 candles in UTC and executes the
signals of :func:`toro.quant.signals.tsmom_vt_signals` at the next bar open.
It is deliberately deterministic and free of network or broker I/O.

Execution model
---------------
- A signal at the close of bar ``t`` is executed at the open of ``t + 1``.
- Market fills pay half the bar spread plus a fixed slippage, both expressed
  in points of the symbol.
- Protective stops are server-side: a gap through the stop fills at the open,
  an intrabar touch fills at the stop level.
- Swaps are charged on every observed UTC date change while the position is
  open; the triple multiplier applies when the new bar's UTC weekday matches
  ``swap_triple_day`` (MT5 convention, 0=Sunday ... 3=Wednesday ...).
  Weekends without bars are not charged separately: the triple day covers them.
- Commissions are charged per lot on entry and on exit.
- The governor and kill-switch limits come from ``config/risk.yaml``.

Tags in square brackets refer to docs/research/LIBRARY.md.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from toro.quant.signals import DEFAULT_PARAMS, tsmom_vt_signals
from toro.quant.sizing import risk_to_lots

__all__ = ["BacktestResult", "DEFAULT_TRIAL_LOG", "run_backtest"]

DEFAULT_TRIAL_LOG = Path(__file__).resolve().parents[2] / "data" / "trial_log.jsonl"

_DEFAULT_RISK = {
    "max_risk_pct_equity": 0.5,
    "max_new_trades_per_day": 3,
    "cooldown_after_stop_hours": 12.0,
    "daily_loss_pct": 2.0,
    "max_drawdown_pct": 15.0,
}


@dataclass
class BacktestResult:
    """Result of one backtest run."""

    trades: list[dict[str, Any]]
    equity_curve: pd.DataFrame
    metrics: dict[str, Any]

    @property
    def equity(self) -> pd.Series:
        """Equity series (alias for ``equity_curve['equity']``)."""
        return self.equity_curve["equity"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "trades": self.trades,
            "equity_curve": self.equity_curve.reset_index().to_dict(orient="records"),
            "metrics": self.metrics,
        }


@dataclass
class _Position:
    side: int
    entry_index: int
    entry_time: pd.Timestamp
    entry_mid: float
    entry_fill: float
    lots: float
    stop_initial: float
    trailing_level: float
    risk_amount: float
    entry_spread_cost: float
    entry_slippage_cost: float
    entry_commission: float
    swap_total: float = 0.0


def _prepare_ohlc(frame: pd.DataFrame, name: str) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError(f"{name} must be a pandas DataFrame")
    out = frame.copy()
    out.columns = [str(column).lower() for column in out.columns]
    if "time" in out.columns and not isinstance(out.index, pd.DatetimeIndex):
        out = out.set_index("time")

    missing = {"open", "high", "low", "close"} - set(out.columns)
    if missing:
        raise ValueError(f"{name} is missing columns: {sorted(missing)}")
    if not isinstance(out.index, pd.DatetimeIndex):
        raise ValueError(f"{name} must have a DatetimeIndex")
    if not out.index.is_monotonic_increasing:
        raise ValueError(f"{name} must be sorted by time")
    if out.index.has_duplicates:
        raise ValueError(f"{name} has duplicate timestamps")

    if out.index.tz is not None:
        out.index = out.index.tz_convert("UTC")

    for column in ("open", "high", "low", "close"):
        out[column] = pd.to_numeric(out[column], errors="raise").astype(float)
        if not np.isfinite(out[column].to_numpy()).all():
            raise ValueError(f"{name} has non-finite values in {column!r}")
    if "spread" in out.columns:
        out["spread"] = pd.to_numeric(out["spread"], errors="coerce").fillna(0.0).astype(float)
    else:
        out["spread"] = 0.0
    if not np.isfinite(out["spread"].to_numpy()).all():
        raise ValueError(f"{name} has non-finite spread values")
    if (out["spread"] < 0).any():
        raise ValueError(f"{name} has negative spread values (points)")
    return out


def _nested(mapping: Mapping[str, Any], path: str, default: Any) -> Any:
    current: Any = mapping
    for key in path.split("."):
        if not isinstance(current, Mapping) or key not in current:
            return default
        current = current[key]
    return current


def _risk_limits(risk: Mapping[str, Any]) -> dict[str, float]:
    values = {
        "max_risk_pct_equity": float(
            _nested(risk, "per_trade.max_risk_pct_equity", _DEFAULT_RISK["max_risk_pct_equity"])
        ),
        "max_new_trades_per_day": float(
            _nested(risk, "governor.max_new_trades_per_day", _DEFAULT_RISK["max_new_trades_per_day"])
        ),
        "cooldown_after_stop_hours": float(
            _nested(risk, "governor.cooldown_after_stop_hours", _DEFAULT_RISK["cooldown_after_stop_hours"])
        ),
        "daily_loss_pct": float(
            _nested(risk, "kill_switch.daily_loss_pct", _DEFAULT_RISK["daily_loss_pct"])
        ),
        "max_drawdown_pct": float(
            _nested(risk, "kill_switch.max_drawdown_pct", _DEFAULT_RISK["max_drawdown_pct"])
        ),
    }
    if any(value < 0 for value in values.values()):
        raise ValueError("risk limits must be non-negative")
    return values


def _symbol_spec(symbol: Mapping[str, Any]) -> dict[str, float]:
    required = (
        "point",
        "tick_size",
        "tick_value",
        "volume_min",
        "volume_step",
        "volume_max",
        "contract_size",
        "swap_long",
        "swap_short",
        "swap_triple_day",
        "commission_per_lot",
    )
    missing = [key for key in required if key not in symbol]
    if missing:
        raise ValueError(f"symbol spec is missing keys: {missing}")

    spec = {key: float(symbol[key]) for key in required}
    for key in ("point", "tick_size", "tick_value", "volume_min", "volume_step", "volume_max", "contract_size"):
        if not math.isfinite(spec[key]) or spec[key] <= 0:
            raise ValueError(f"symbol {key} must be positive")
    if spec["volume_max"] < spec["volume_min"]:
        raise ValueError("volume_max must be >= volume_min")
    if spec["commission_per_lot"] < 0:
        raise ValueError("commission_per_lot must be non-negative")
    if not math.isfinite(spec["swap_long"]) or not math.isfinite(spec["swap_short"]):
        raise ValueError("swap_long and swap_short must be finite")
    if int(spec["swap_triple_day"]) != spec["swap_triple_day"] or not 0 <= spec["swap_triple_day"] <= 6:
        raise ValueError("swap_triple_day must be an integer in 0..6 (MT5 convention)")
    return spec


def _adverse_fill(mid: float, side: int, cost: float, entering: bool) -> float:
    """Fill price after half-spread and slippage, always against the trader."""
    direction = side if entering else -side
    return mid + direction * cost


def _exit_label(signals: pd.DataFrame, row: int) -> str:
    if row < 0 or row >= len(signals):
        return "signal"
    reason = signals["exit_reason"].iloc[row]
    if reason is None or (isinstance(reason, float) and math.isnan(reason)):
        return "signal"
    return str(reason)


def _signal_side(signals: pd.DataFrame, row: int) -> int:
    """Target side at ``row`` as -1/0/+1; NaN or out-of-range is flat."""
    if row < 0 or row >= len(signals):
        return 0
    value = signals["side"].iloc[row]
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return 0
    return int(np.sign(float(value)))


def _json_default(value: Any) -> Any:
    if isinstance(value, (np.integer, np.floating)):
        return value.item()
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    return str(value)


def _write_trial_log(
    path: str | Path,
    *,
    edge_id: str,
    symbol_name: str,
    params_hash: str,
    result: BacktestResult,
    start: pd.Timestamp,
    end: pd.Timestamp,
    bars: int,
    initial_equity: float,
) -> None:
    record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "edge_id": edge_id,
        "symbol": symbol_name,
        "params_hash": params_hash,
        "period": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "bars": int(bars),
        },
        "initial_equity": float(initial_equity),
        "final_equity": float(result.metrics["final_equity"]),
        "n_trades": int(result.metrics["n_trades"]),
        "metrics": result.metrics,
    }
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, default=_json_default) + "\n")


def _params_hash(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=_json_default, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _compute_metrics(
    equity_curve: pd.DataFrame,
    trades: list[dict[str, Any]],
    initial_equity: float,
    periods_per_year: float,
) -> dict[str, Any]:
    equity = equity_curve["equity"].astype(float)
    final_equity = float(equity.iloc[-1]) if len(equity) else float(initial_equity)
    total_return = final_equity / initial_equity - 1.0 if initial_equity else 0.0

    index = equity_curve.index
    years = 0.0
    if len(index) >= 2:
        years = (index[-1] - index[0]).total_seconds() / (365.25 * 24 * 3600)
    if years > 0 and final_equity > 0:
        cagr = (final_equity / initial_equity) ** (1.0 / years) - 1.0
    elif years > 0 and final_equity <= 0:
        cagr = -1.0
    else:
        cagr = 0.0

    returns = equity.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    vol = sharpe = sortino = 0.0
    if len(returns) >= 2:
        std = float(returns.std(ddof=1))
        if math.isfinite(std) and std > 0:
            vol = std * math.sqrt(periods_per_year)
            sharpe = float(returns.mean() / std * math.sqrt(periods_per_year))
        downside = float(math.sqrt(float(np.mean(np.minimum(returns.to_numpy(), 0.0) ** 2))))
        if downside > 0:
            sortino = float(returns.mean() / downside * math.sqrt(periods_per_year))

    running_peak = equity.cummax()
    drawdown = -(equity / running_peak - 1.0)
    max_drawdown = float(drawdown.max()) if len(drawdown) else 0.0
    calmar = float(cagr / max_drawdown) if max_drawdown > 0 else 0.0

    n_trades = len(trades)
    wins = sum(1 for trade in trades if trade["net_pnl"] > 0)
    hit_rate = float(wins / n_trades) if n_trades else 0.0
    r_values = [trade["r_multiple"] for trade in trades if trade["risk_amount"] > 0]
    average_r = float(np.mean(r_values)) if r_values else 0.0
    turnover = float(sum(trade["turnover"] for trade in trades))
    average_equity = float(equity.mean()) if len(equity) else float(initial_equity)
    turnover_ratio = float(turnover / average_equity) if average_equity > 0 else 0.0
    total_costs = float(sum(trade["total_costs"] for trade in trades))

    return {
        "cagr": float(cagr),
        "volatility": vol,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": max_drawdown,
        "calmar": calmar,
        "hit_rate": hit_rate,
        "average_r": average_r,
        "turnover": turnover,
        "turnover_ratio": turnover_ratio,
        "total_costs": total_costs,
        "total_return": float(total_return),
        "final_equity": final_equity,
        "n_trades": n_trades,
        "periods_per_year": float(periods_per_year),
    }


def run_backtest(
    df_h4: pd.DataFrame,
    df_d1: pd.DataFrame,
    symbol: Mapping[str, Any],
    risk: Mapping[str, Any],
    *,
    symbol_name: str = "SYMBOL",
    initial_equity: float = 10_000.0,
    params: Mapping[str, Any] | None = None,
    slippage_points: float = 0.0,
    periods_per_year: float = 1512.0,
    trial_log_path: str | Path = DEFAULT_TRIAL_LOG,
    edge_id: str = "TSMOM_VT_v0",
    force_close_at_end: bool = True,
) -> BacktestResult:
    """Run an event-driven single-symbol ``TSMOM_VT_v0`` backtest.

    Parameters
    ----------
    df_h4, df_d1:
        UTC OHLC frames (``open, high, low, close``; optional ``spread`` in
        points for H4). The D1 frame is forwarded to the signal generator,
        which uses only the last closed daily bar.
    symbol:
        Broker symbol spec: ``point, tick_size, tick_value, volume_min,
        volume_step, volume_max, contract_size, swap_long, swap_short,
        swap_triple_day, commission_per_lot``. Swap rates are account currency
        per lot per rollover. ``swap_triple_day`` uses the MT5 convention
        (0=Sunday, 1=Monday, ..., 3=Wednesday, ..., 6=Saturday).
    risk:
        Full ``config/risk.yaml`` dictionary; the engine reads
        ``per_trade.max_risk_pct_equity``, ``governor.*`` and
        ``kill_switch.*``. Shorts use the signal ``size_multiplier`` (0.5x).
    trial_log_path:
        Append-only JSONL trial log. Every call writes one row, so running the
        same test twice is visible to the V1-V12 gates.

    Notes
    -----
    Timestamps are UTC bar-open times; the equity value stored on a row is
    measured at that bar's close. A trade that exits on an intrabar stop is
    stamped with the bar time, not the exact second of the touch.
    """
    if initial_equity <= 0 or not math.isfinite(initial_equity):
        raise ValueError("initial_equity must be positive")
    if not math.isfinite(periods_per_year) or periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")
    if not math.isfinite(slippage_points) or slippage_points < 0:
        raise ValueError("slippage_points must be non-negative")

    h4 = _prepare_ohlc(df_h4, "df_h4")
    d1 = _prepare_ohlc(df_d1, "df_d1")
    if len(h4) == 0:
        raise ValueError("df_h4 must contain at least one bar")
    if (h4.index.tz is None) != (d1.index.tz is None):
        raise ValueError("df_h4 and df_d1 must both be tz-aware or both tz-naive (UTC)")
    spec = _symbol_spec(symbol)
    limits = _risk_limits(risk)
    payload = {
        "edge_id": edge_id,
        "symbol": symbol_name,
        "symbol_spec": spec,
        "risk": limits,
        "params": params or {},
        "default_params": DEFAULT_PARAMS,
        "initial_equity": initial_equity,
        "slippage_points": slippage_points,
        "periods_per_year": periods_per_year,
    }
    params_hash = _params_hash(payload)

    signals = tsmom_vt_signals(h4, d1, params)
    if len(signals) != len(h4):
        raise ValueError("signal generator returned a different number of bars")
    signals = signals.reindex(h4.index)
    required_signals = {"side", "stop", "trailing_stop", "exit_reason"}
    missing_signals = sorted(required_signals - set(signals.columns))
    if missing_signals:
        raise ValueError(f"signal generator is missing columns: {missing_signals}")

    point = spec["point"]
    tick_size = spec["tick_size"]
    tick_value = spec["tick_value"]
    commission_per_lot = spec["commission_per_lot"]
    half_spread_scale = 0.5
    slippage_price = float(slippage_points) * point
    python_triple_day = (int(spec["swap_triple_day"]) - 1) % 7  # MT5 -> Python weekday

    cash = float(initial_equity)
    peak_equity = float(initial_equity)
    day_start_equity = float(initial_equity)
    current_date: date | None = None
    daily_halt = False
    system_off = False
    new_trades_today = 0
    cooldown_until: pd.Timestamp | None = None

    position: _Position | None = None
    trades: list[dict[str, Any]] = []
    equity_values: list[float] = []
    cash_values: list[float] = []
    position_values: list[int] = []

    def close_position(
        *,
        bar_index: int,
        exit_time: pd.Timestamp,
        exit_mid: float,
        reason: str,
        spread_points: float,
    ) -> None:
        nonlocal cash, position, cooldown_until
        assert position is not None
        pos = position
        qty_value = pos.lots * tick_value / tick_size
        exit_cost = half_spread_scale * spread_points * point + slippage_price
        exit_fill = _adverse_fill(exit_mid, pos.side, exit_cost, entering=False)
        exit_spread = half_spread_scale * spread_points * point * qty_value
        exit_slippage = slippage_price * qty_value
        exit_commission = commission_per_lot * pos.lots
        gross = pos.side * (exit_mid - pos.entry_mid) * qty_value
        cash += gross - exit_spread - exit_slippage - exit_commission

        spread_cost = pos.entry_spread_cost + exit_spread
        slippage_cost = pos.entry_slippage_cost + exit_slippage
        commission = pos.entry_commission + exit_commission
        net_pnl = gross - spread_cost - slippage_cost - commission + pos.swap_total
        total_costs = spread_cost + slippage_cost + commission - pos.swap_total
        turnover = (abs(pos.entry_mid) + abs(exit_mid)) * pos.lots * spec["contract_size"]

        trades.append(
            {
                "symbol": symbol_name,
                "side": int(pos.side),
                "entry_time": pos.entry_time,
                "exit_time": exit_time,
                "entry_price": float(pos.entry_mid),
                "exit_price": float(exit_mid),
                "entry_fill": float(pos.entry_fill),
                "exit_fill": float(exit_fill),
                "lots": float(pos.lots),
                "stop": float(pos.stop_initial),
                "exit_reason": str(reason),
                "gross_pnl": float(gross),
                "spread_cost": float(spread_cost),
                "slippage_cost": float(slippage_cost),
                "commission": float(commission),
                "swap": float(pos.swap_total),
                "total_costs": float(total_costs),
                "net_pnl": float(net_pnl),
                "risk_amount": float(pos.risk_amount),
                "r_multiple": float(net_pnl / pos.risk_amount) if pos.risk_amount > 0 else 0.0,
                "turnover": float(turnover),
                "bars_held": int(bar_index - pos.entry_index),
            }
        )
        if reason in {"stop", "trailing_stop"}:
            cooldown_until = exit_time + timedelta(hours=limits["cooldown_after_stop_hours"])
        position = None

    for i, (bar_time, bar) in enumerate(h4.iterrows()):
        bar_date = bar_time.date()
        if current_date is None:
            current_date = bar_date
            day_start_equity = float(initial_equity)
        elif bar_date != current_date:
            rollover_swap = 0.0
            if position is not None:
                rate = spec["swap_long"] if position.side > 0 else spec["swap_short"]
                multiplier = 3.0 if bar_date.weekday() == python_triple_day else 1.0
                rollover_swap = rate * position.lots * multiplier
                position.swap_total += rollover_swap
                cash += rollover_swap
            current_date = bar_date
            new_trades_today = 0
            daily_halt = False
            previous_equity = float(equity_values[-1]) if equity_values else float(initial_equity)
            # The rollover swap was charged after the previous close.
            day_start_equity = previous_equity + rollover_swap

        spread_points = float(bar["spread"])
        bar_open = float(bar["open"])
        bar_high = float(bar["high"])
        bar_low = float(bar["low"])
        bar_close = float(bar["close"])
        acted = False

        if position is not None and i >= 1:
            signal_row = i - 1
            initial_stop = signals["stop"].iloc[signal_row]
            trail_stop = signals["trailing_stop"].iloc[signal_row]
            initial_stop = position.stop_initial if pd.isna(initial_stop) else float(initial_stop)
            trail_stop = position.trailing_level if pd.isna(trail_stop) else float(trail_stop)
            if position.side > 0:
                active_stop = max(initial_stop, trail_stop)
                trailing_active = trail_stop > initial_stop
            else:
                active_stop = min(initial_stop, trail_stop)
                trailing_active = trail_stop < initial_stop

            gapped = (position.side > 0 and bar_open <= active_stop) or (
                position.side < 0 and bar_open >= active_stop
            )
            if gapped:
                close_position(
                    bar_index=i,
                    exit_time=bar_time,
                    exit_mid=bar_open,
                    reason="trailing_stop" if trailing_active else "stop",
                    spread_points=spread_points,
                )
                acted = True
            else:
                desired = _signal_side(signals, signal_row)
                if desired != position.side:
                    close_position(
                        bar_index=i,
                        exit_time=bar_time,
                        exit_mid=bar_open,
                        reason=_exit_label(signals, signal_row),
                        spread_points=spread_points,
                    )
                    acted = True
                else:
                    touched = (position.side > 0 and bar_low <= active_stop) or (
                        position.side < 0 and bar_high >= active_stop
                    )
                    if touched:
                        close_position(
                            bar_index=i,
                            exit_time=bar_time,
                            exit_mid=active_stop,
                            reason="trailing_stop" if trailing_active else "stop",
                            spread_points=spread_points,
                        )
                        acted = True

        if position is None and not acted and not system_off and not daily_halt and i >= 1:
            signal_row = i - 1
            desired = _signal_side(signals, signal_row)
            previous_desired = _signal_side(signals, signal_row - 1)
            transition = desired != 0 and previous_desired == 0
            governor_ok = new_trades_today < limits["max_new_trades_per_day"]
            cooldown_ok = cooldown_until is None or bar_time >= cooldown_until
            if transition and governor_ok and cooldown_ok:
                stop_level = signals["stop"].iloc[signal_row]
                if not pd.isna(stop_level):
                    if "size_multiplier" in signals.columns:
                        size_multiplier = signals["size_multiplier"].iloc[signal_row]
                    else:
                        size_multiplier = np.nan
                    if pd.isna(size_multiplier) or float(size_multiplier) <= 0:
                        size_multiplier = 1.0 if desired > 0 else 0.5
                    entry_cost = half_spread_scale * spread_points * point + slippage_price
                    entry_mid = bar_open
                    entry_fill = _adverse_fill(entry_mid, desired, entry_cost, entering=True)
                    stop_level = float(stop_level)
                    valid_stop = desired * (entry_fill - stop_level) > 0
                    if valid_stop:
                        risk_pct = limits["max_risk_pct_equity"] * float(size_multiplier)
                        equity_for_size = cash
                        lots = risk_to_lots(
                            equity_for_size,
                            risk_pct,
                            entry_fill,
                            stop_level,
                            tick_size,
                            tick_value,
                            spec["volume_min"],
                            spec["volume_step"],
                            spec["volume_max"],
                        )
                        if lots > 0:
                            qty_value = lots * tick_value / tick_size
                            entry_spread = half_spread_scale * spread_points * point * qty_value
                            entry_slippage = slippage_price * qty_value
                            entry_commission = commission_per_lot * lots
                            cash -= entry_spread + entry_slippage + entry_commission
                            position = _Position(
                                side=desired,
                                entry_index=i,
                                entry_time=bar_time,
                                entry_mid=entry_mid,
                                entry_fill=entry_fill,
                                lots=lots,
                                stop_initial=stop_level,
                                trailing_level=float(signals["trailing_stop"].iloc[signal_row])
                                if not pd.isna(signals["trailing_stop"].iloc[signal_row])
                                else stop_level,
                                risk_amount=lots
                                * (abs(entry_fill - stop_level) / tick_size)
                                * tick_value,
                                entry_spread_cost=entry_spread,
                                entry_slippage_cost=entry_slippage,
                                entry_commission=entry_commission,
                            )
                            new_trades_today += 1
                            acted = True

                            # The entry fills at the open; the stop is already
                            # armed for the rest of this bar.
                            if position is not None:
                                if position.side > 0:
                                    active_stop = max(position.stop_initial, position.trailing_level)
                                    trailing_active = position.trailing_level > position.stop_initial
                                else:
                                    active_stop = min(position.stop_initial, position.trailing_level)
                                    trailing_active = position.trailing_level < position.stop_initial
                                touched = (position.side > 0 and bar_low <= active_stop) or (
                                    position.side < 0 and bar_high >= active_stop
                                )
                                if touched:
                                    close_position(
                                        bar_index=i,
                                        exit_time=bar_time,
                                        exit_mid=active_stop,
                                        reason="trailing_stop" if trailing_active else "stop",
                                        spread_points=spread_points,
                                    )

        if position is not None:
            qty_value = position.lots * tick_value / tick_size
            unrealized = position.side * (bar_close - position.entry_mid) * qty_value
            equity = cash + unrealized
        else:
            equity = cash
        equity_values.append(float(equity))
        cash_values.append(float(cash))
        position_values.append(int(position.side) if position is not None else 0)

        peak_equity = max(peak_equity, equity)
        if not system_off and peak_equity > 0 and equity <= peak_equity * (
            1.0 - limits["max_drawdown_pct"] / 100.0
        ):
            if position is not None:
                close_position(
                    bar_index=i,
                    exit_time=bar_time,
                    exit_mid=bar_close,
                    reason="max_drawdown",
                    spread_points=spread_points,
                )
            system_off = True
            daily_halt = True
            equity = cash
            equity_values[-1] = float(equity)
            cash_values[-1] = float(cash)
            position_values[-1] = 0
            continue

        if (
            not daily_halt
            and day_start_equity > 0
            and equity <= day_start_equity * (1.0 - limits["daily_loss_pct"] / 100.0)
        ):
            if position is not None:
                close_position(
                    bar_index=i,
                    exit_time=bar_time,
                    exit_mid=bar_close,
                    reason="kill_switch",
                    spread_points=spread_points,
                )
            daily_halt = True
            equity = cash
            equity_values[-1] = float(equity)
            cash_values[-1] = float(cash)
            position_values[-1] = 0

    if position is not None and force_close_at_end:
        close_position(
            bar_index=len(h4) - 1,
            exit_time=h4.index[-1],
            exit_mid=float(h4["close"].iloc[-1]),
            reason="end_of_data",
            spread_points=float(h4["spread"].iloc[-1]),
        )
        equity_values[-1] = float(cash)
        cash_values[-1] = float(cash)
        position_values[-1] = 0

    equity_curve = pd.DataFrame(
        {
            "equity": equity_values,
            "cash": cash_values,
            "position": position_values,
        },
        index=h4.index,
    )
    equity_curve["drawdown"] = -(equity_curve["equity"] / equity_curve["equity"].cummax() - 1.0)
    metrics = _compute_metrics(equity_curve, trades, initial_equity, periods_per_year)
    result = BacktestResult(trades=trades, equity_curve=equity_curve, metrics=metrics)

    _write_trial_log(
        trial_log_path,
        edge_id=edge_id,
        symbol_name=symbol_name,
        params_hash=params_hash,
        result=result,
        start=h4.index[0],
        end=h4.index[-1],
        bars=len(h4),
        initial_equity=initial_equity,
    )
    return result
