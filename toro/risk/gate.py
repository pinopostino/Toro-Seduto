"""Hard risk limits from config/risk.yaml, enforced in code before every order."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from toro.risk.state import RiskState


@dataclass
class GateResult:
    allowed: bool
    reasons: list[str] = field(default_factory=list)
    size_multiplier: float = 1.0


def kill_switch(state: RiskState, equity: float, cfg: dict) -> str | None:
    """Return the kill reason to activate now, or the active one. None = trading allowed."""
    if state.kill:
        return state.kill
    ks = cfg["kill_switch"]
    if state.day_start_equity and (state.day_start_equity - equity) / state.day_start_equity * 100 >= ks["daily_loss_pct"]:
        return "daily"
    if state.week_start_equity and (state.week_start_equity - equity) / state.week_start_equity * 100 >= ks["weekly_loss_pct"]:
        return "weekly"
    if state.peak_equity and (state.peak_equity - equity) / state.peak_equity * 100 >= ks["max_drawdown_pct"]:
        return "drawdown"
    if state.api_errors >= ks.get("max_consecutive_api_errors", 3):
        return "api"
    return None


def governor_multiplier(state: RiskState, now_utc: datetime) -> float:
    if state.losses_cooldown_until and now_utc < datetime.fromisoformat(state.losses_cooldown_until):
        return 0.5
    return 1.0


def check_entry(*, symbol: str, risk_cash: float, equity: float, open_risk_cash: float, n_positions: int,
                spread_points: float, median_spread_points: float | None, margin_level_after: float | None,
                trade_allowed: bool, state: RiskState, cfg: dict, now_utc: datetime) -> GateResult:
    r: list[str] = []
    pt, pf, gov, mt5 = cfg["per_trade"], cfg["portfolio"], cfg["governor"], cfg.get("mt5", {})
    if state.kill:
        r.append(f"kill switch active: {state.kill}")
    if not trade_allowed:
        r.append("trading not allowed on this terminal/account (enable Algo Trading)")
    if equity <= 0:
        r.append("no equity")
    elif risk_cash / equity * 100 > pt["max_risk_pct_equity"] * 1.001:
        r.append(f"trade risk {risk_cash / equity * 100:.2f}% > {pt['max_risk_pct_equity']}%")
    elif (open_risk_cash + risk_cash) / equity * 100 > pf["max_open_risk_pct"]:
        r.append(f"open risk would exceed {pf['max_open_risk_pct']}%")
    if n_positions >= pf["max_positions"]:
        r.append(f"max positions {pf['max_positions']} reached")
    if state.trades_today >= gov["max_new_trades_per_day"]:
        r.append(f"max {gov['max_new_trades_per_day']} new trades per day reached")
    last_stop = state.last_stop.get(symbol)
    if last_stop and now_utc < datetime.fromisoformat(last_stop) + timedelta(hours=gov["cooldown_after_stop_hours"]):
        r.append(f"cooldown after stop on {symbol}")
    if median_spread_points and spread_points > mt5.get("max_spread_multiple", 2.0) * median_spread_points:
        r.append(f"spread {spread_points:.0f} pts > {mt5.get('max_spread_multiple', 2.0)}x median {median_spread_points:.0f}")
    if margin_level_after and margin_level_after < mt5.get("min_margin_level_pct", 500):
        r.append(f"margin level after order {margin_level_after:.0f}% < {mt5.get('min_margin_level_pct', 500)}%")
    return GateResult(allowed=not r, reasons=r, size_multiplier=governor_multiplier(state, now_utc))


def update_from_deals(state: RiskState, deals: list, magics: set[int], mt5, cfg: dict, now_utc: datetime,
                      server_to_utc=None) -> None:
    """Count closed trades: consecutive losses (-> half size for a while) and stop-outs (-> cooldown)."""
    out_entry = getattr(mt5, "DEAL_ENTRY_OUT", 1)
    reason_sl = getattr(mt5, "DEAL_REASON_SL", 4)
    for d in sorted(deals, key=lambda d: d.time):
        if d.ticket in state.processed_deals or d.magic not in magics or d.entry != out_entry:
            continue
        state.processed_deals.append(d.ticket)
        pnl = float(d.profit) + float(getattr(d, "swap", 0.0)) + float(getattr(d, "commission", 0.0))
        state.consecutive_losses = state.consecutive_losses + 1 if pnl < 0 else 0
        if state.consecutive_losses >= 3:
            hours = cfg["governor"]["cooldown_after_3_losses_hours"]
            state.losses_cooldown_until = (now_utc + timedelta(hours=hours)).isoformat()
        if d.reason == reason_sl:
            state.last_stop[d.symbol] = now_utc.isoformat()
