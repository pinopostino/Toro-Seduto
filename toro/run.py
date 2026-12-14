"""Engine runner: one pass per closed H4 bar. Agents review allowed entries when `review_fn` is given.

Modes:
  dry-run  read market and account, decide, journal, send NOTHING (works with the investor password)
  demo     same decisions, orders sent; refuses to run unless the MT5 account is a DEMO account

Policy:
  - enter only on the bar where the strategy opens a trade (no late entries after downtime);
  - exit when the strategy is flat; otherwise keep the server-side stop at the strategy's stop,
    tightening only;
  - every symbol/bar is processed once (restart-safe); every decision is journaled;
  - agents (toro.agents.review_entry) see only entries the code gate already allowed. In shadow mode their
    verdict is journaled and the order is unchanged; in live mode VETO/DELAY skip it and REDUCE shrinks it.
"""
from __future__ import annotations

import math
import time
from datetime import datetime, timedelta, timezone

import yaml

from toro import journal
from toro.mt5.adapter import ExecutionAdapter, OrderError
from toro.mt5.client import MT5Client, MT5Error
from toro.paths import CONFIG
from toro.quant.signals import tsmom_vt_signals
from toro.quant.sizing import risk_to_lots
from toro.risk.gate import check_entry, governor_multiplier, kill_switch, update_from_deals
from toro.risk.state import RiskState

H4_BARS, D1_BARS = 6 * 400, 400   # enough for SMA200 D1 + 120-day vote + ATR warm-up


class RefuseToTrade(Exception):
    pass


def load_cfgs() -> tuple[dict, dict, dict]:
    read = lambda n: yaml.safe_load((CONFIG / n).read_text(encoding="utf-8"))  # noqa: E731
    return read("risk.yaml"), read("strategy.yaml"), read("broker.yaml")


def _edge(strategy: dict) -> tuple[dict, list[str]]:
    edge = strategy["edges"][0]
    universe = strategy["universes"][strategy["active_universe"]] if edge["universe"] == "active_universe" else edge["universe"]
    return edge, list(universe)


def _signal_params(edge: dict) -> dict:
    sig = edge.get("signal") or {}
    return {"signal": {"lookbacks_days": sig.get("lookbacks_days", [20, 60, 120]), "bars_per_day": 6}}


def _risk_of(pos: dict, spec: dict) -> float:
    if not pos["sl"]:
        return float("inf")  # unknown stop = unbounded risk (blocks new entries via open-risk limit)
    ticks = max(0.0, (pos["price_open"] - pos["sl"]) * pos["side"]) / spec["tick_size"]
    return ticks * spec["tick_value_loss"] * pos["volume"]


def run_once(client: MT5Client, mode: str, now_utc: datetime | None = None,
             state: RiskState | None = None, cfgs: tuple | None = None, signal_fn=tsmom_vt_signals,
             review_fn=None) -> list[dict]:
    assert mode in ("dry-run", "demo")
    now_utc = now_utc or datetime.now(timezone.utc).replace(tzinfo=None)
    risk, strategy, broker = cfgs or load_cfgs()
    adapter = ExecutionAdapter(client)
    state = state if state is not None else RiskState.load()
    decisions: list[dict] = []
    log = lambda **e: decisions.append(journal.write({"mode": mode, **e}))  # noqa: E731

    acct = client.account()
    if mode == "demo" and acct["mode"] != "DEMO":
        raise RefuseToTrade(f"account is {acct['mode']}: Toro Seduto only sends orders to DEMO accounts for now")

    edge, universe = _edge(strategy)
    magic = int(broker["magic_numbers"][edge["id"]])
    equity = acct["equity"]
    state.roll(now_utc, equity)
    try:
        update_from_deals(state, client.deals(datetime.combine(now_utc.date(), datetime.min.time()) - timedelta(days=7),
                                              now_utc + timedelta(days=1)), {magic}, client.mt5, risk, now_utc)
    except Exception as e:  # history unavailable must not stop risk checks
        log(action="warn", detail=f"deal history unavailable: {e}")

    positions = adapter.positions({magic})
    kill = kill_switch(state, equity, risk)
    if kill:
        newly = state.kill != kill
        if newly:
            state.kill, state.kill_day = kill, now_utc.date().isoformat()
        if newly or positions:
            log(action="kill", reason=kill, equity=equity, positions=len(positions))
        if mode == "demo":
            for p in positions:
                try:
                    adapter.close(p, client.spec(p["symbol"]), "TS kill")
                except OrderError as e:
                    log(action="error", symbol=p["symbol"], detail=str(e))
        state.save()
        return decisions

    specs = {}
    for canonical in universe:
        try:
            name = client.symbol(canonical)
            spec = specs.setdefault(name, client.spec(name))
            h4 = client.rates(name, "H4", H4_BARS)
            d1 = client.rates(name, "D1", D1_BARS)
            sig = signal_fn(h4, d1, _signal_params(edge))
        except (MT5Error, ValueError, KeyError) as e:
            log(action="skip", symbol=canonical, reason=f"data: {e}")
            continue

        bar = str(sig.index[-1])
        if state.last_bar.get(name) == bar:
            continue  # this closed bar was already handled
        last = sig.iloc[-1]
        pos = next((p for p in positions if p["symbol"] == name), None)

        if pos:
            if int(last["side"]) != pos["side"]:
                action = "exit"
                detail = last["exit_reason"] or "strategy flat"
                if mode == "demo":
                    try:
                        adapter.close(pos, spec)
                        positions.remove(pos)
                    except OrderError as e:
                        action, detail = "error", str(e)
                log(action=action, symbol=name, bar=bar, reason=detail, ticket=pos["ticket"])
            else:
                levels = [x for x in (last["stop"], last["trailing_stop"]) if not math.isnan(x)]
                target = (max(levels) if pos["side"] > 0 else min(levels)) if levels else None
                if mode == "demo":
                    try:
                        result = adapter.tighten_sl(pos, spec, target)
                    except OrderError as e:
                        result = f"error: {e}"
                else:
                    result = f"would set stop to {target}"
                log(action="manage", symbol=name, bar=bar, ticket=pos["ticket"], stop_target=target, result=result)
        elif int(last["side"]) != 0 and not math.isnan(last["entry"]):
            side, stop = int(last["side"]), float(last["stop"])
            tick = client.tick(name)
            price = tick["ask"] if side > 0 else tick["bid"]
            if (price - stop) * side <= 0:
                log(action="skip", symbol=name, bar=bar, reason="price already beyond the stop (gap)")
                state.last_bar[name] = bar
                continue
            gov = governor_multiplier(state, now_utc)
            risk_pct = risk["per_trade"]["max_risk_pct_equity"] * float(last["size_multiplier"]) * gov
            lots = risk_to_lots(equity, risk_pct, price, stop, spec["tick_size"], spec["tick_value_loss"],
                                spec["volume_min"], spec["volume_step"], spec["volume_max"])
            if lots <= 0:
                log(action="skip", symbol=name, bar=bar, reason="size below broker minimum lot for this risk")
                state.last_bar[name] = bar
                continue
            risk_cash = abs(price - stop) / spec["tick_size"] * spec["tick_value_loss"] * lots
            spread_pts = (tick["ask"] - tick["bid"]) / spec["point"]
            median_spread = float(h4["spread"].tail(120).median()) if "spread" in h4 else None
            comment = f"TS-{name[:6]}-{sig.index[-1]:%m%d%H}"
            request = adapter.build_entry(name, spec, side, lots, stop, magic, comment)
            margin_after = None
            try:
                margin_after = adapter.check(request)["margin_level"] or None
            except OrderError as e:
                if mode == "demo":
                    log(action="skip", symbol=name, bar=bar, reason=str(e))
                    state.last_bar[name] = bar
                    continue
            open_risk = sum(_risk_of(p, specs.get(p["symbol"]) or client.spec(p["symbol"])) for p in positions)
            gate = check_entry(symbol=name, risk_cash=risk_cash, equity=equity, open_risk_cash=open_risk,
                               n_positions=len(positions), spread_points=spread_pts,
                               median_spread_points=median_spread, margin_level_after=margin_after,
                               trade_allowed=acct["trade_allowed"] or mode == "dry-run", state=state, cfg=risk,
                               now_utc=now_utc)
            info = dict(symbol=name, bar=bar, side=side, lots=lots, price=price, stop=stop,
                        risk_pct=round(risk_cash / equity * 100, 3), spread_pts=round(spread_pts, 1))
            if gate.allowed and review_fn is not None:
                agents = _review(review_fn, canonical, bar, side, price, stop, risk_cash / equity * 100, d1, spec,
                                 gate, risk, edge["id"], now_utc, state, positions, open_risk, equity,
                                 margin_after, spread_pts, median_spread, gov)
                info["agents"] = agents
                if agents.get("apply"):
                    verdict, factor = agents["verdict"], float(agents["final_size"])
                    if verdict == "VETO" or verdict.startswith("DELAY(") or factor <= 0:
                        log(action="blocked_by_agents", **info)
                        state.last_bar[name] = bar
                        continue
                    if factor < 1.0:
                        lots = risk_to_lots(equity, risk_pct * factor, price, stop, spec["tick_size"],
                                            spec["tick_value_loss"], spec["volume_min"], spec["volume_step"],
                                            spec["volume_max"])
                        if lots <= 0:
                            log(action="blocked_by_agents", reason="reduced size below broker minimum lot", **info)
                            state.last_bar[name] = bar
                            continue
                        risk_cash = abs(price - stop) / spec["tick_size"] * spec["tick_value_loss"] * lots
                        request = adapter.build_entry(name, spec, side, lots, stop, magic, comment)
                        info.update(lots=lots, risk_pct=round(risk_cash / equity * 100, 3))
            if not gate.allowed:
                log(action="blocked", reasons=gate.reasons, **info)
            elif mode == "dry-run":
                log(action="would_enter", **info)
            else:
                try:
                    res = adapter.send(request)
                    state.trades_today += 1
                    state.api_errors = 0
                    positions.append({"ticket": res["order"], "symbol": name, "side": side, "volume": lots,
                                      "price_open": res["price"], "sl": stop, "tp": 0.0, "magic": magic})
                    log(action="enter", fill=res, **info)
                except OrderError as e:
                    state.api_errors += 1
                    log(action="error", detail=str(e), **info)
        else:
            log(action="hold", symbol=name, bar=bar, side=int(last["side"]))
        state.last_bar[name] = bar

    state.save()
    return decisions


def _review(review_fn, canonical, bar, side, price, stop, risk_pct, d1, spec, gate, risk, edge_id, now_utc,
            state, positions, open_risk, equity, margin_after, spread_pts, median_spread, gov) -> dict:
    """Agents never break the engine: any failure is journaled and the code decision stands."""
    cooldown = bool(state.losses_cooldown_until and state.losses_cooldown_until > now_utc.isoformat())
    portfolio = {"n_positions": len(positions),
                 "open_risk_pct": open_risk / equity * 100 if math.isfinite(open_risk) else None,
                 "margin_level_after_pct": margin_after,
                 "spread_ratio": round(spread_pts / median_spread, 2) if median_spread else None,
                 "governor_multiplier": gov, "trades_today": state.trades_today,
                 "consecutive_losses": state.consecutive_losses, "cooldown_active": cooldown}
    try:
        return review_fn(dict(symbol=canonical, bar=bar, side=side, price=price, stop=stop, risk_pct=risk_pct,
                              d1=d1, spec=spec, gate_allowed=True, gate_reasons=list(gate.reasons),
                              portfolio=portfolio, risk_cfg=risk, edge_id=edge_id, asof=now_utc))
    except Exception as e:  # noqa: BLE001
        return {"error": f"{e.__class__.__name__}: {e}"[:300], "apply": False}


def run_loop(client: MT5Client, mode: str, interval_s: int = 60, review_fn=None) -> None:
    """Check every `interval_s`; act when a new H4 bar has closed (run_once is idempotent per bar)."""
    while True:
        try:
            run_once(client, mode, review_fn=review_fn)
        except RefuseToTrade:
            raise
        except Exception as e:  # keep the loop alive; risk gate counts API errors
            journal.write({"mode": mode, "action": "error", "detail": f"{e.__class__.__name__}: {e}"})
        time.sleep(interval_s)
