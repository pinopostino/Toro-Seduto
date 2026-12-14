"""Decision dossier for one engine entry signal (schemas/dossier.schema.json).

Privacy: the dossier goes to cloud models (free tiers may log or train on it), so it carries NO account
identity and NO money amounts: no login, server, balance, equity or lots. Risk is expressed only as
percentages of equity and the engine size is normalized to 1.0 (= 100% of the engine's proposal).
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

import pandas as pd

from toro.agents import evidence as ev

FORBIDDEN_KEYS = {"login", "server", "password", "balance", "equity", "margin", "margin_free", "profit",
                  "volume", "volume_lots", "lots", "ticket", "account", "name"}


def _market(d1: pd.DataFrame, side: int, price: float, stop: float, risk_pct: float) -> dict:
    d1 = d1.dropna(subset=["close"])
    prev = d1["close"].shift()
    tr = pd.concat([d1["high"] - d1["low"], (d1["high"] - prev).abs(), (d1["low"] - prev).abs()], axis=1).max(axis=1)
    atr = float(tr.tail(14).mean())
    adverse = (-(d1["close"].diff()) * side).dropna()          # price move against our side, per day
    tail = adverse.sort_values(ascending=False)
    k = max(1, int(math.ceil(len(tail) * 0.025)))
    es_move = float(tail.head(k).mean())
    worst = float(tail.iloc[0]) if len(tail) else float("nan")
    stop_dist = abs(price - stop)
    per_move = risk_pct / stop_dist if stop_dist else float("nan")  # % equity lost per unit of adverse move
    return {
        "last_close": round(float(d1["close"].iloc[-1]), 6), "atr14_d1": round(atr, 6),
        "stop_distance_atr": round(stop_dist / atr, 2) if atr else None,
        "stop_distance_pct_of_price": round(stop_dist / price * 100, 3),
        "es975_daily_adverse_move": round(es_move, 6),
        "es975_loss_pct_equity": round(es_move * per_move, 3),
        "worst_daily_adverse_move": round(worst, 6),
        "gap_through_stop_stress_pct_equity": round(worst * per_move, 3),
        "history_days": int(len(adverse)),
        "method": "historical D1 close-to-close moves against our side; loss scaled by risk_pct/stop_distance",
    }


def entry_dossier(*, symbol: str, bar: str, side: int, price: float, stop: float, risk_pct: float,
                  d1: pd.DataFrame, spec: dict, gate_allowed: bool, gate_reasons: list, portfolio: dict,
                  risk_cfg: dict, edge_id: str, asof: datetime, fetch: bool = True,
                  news_cfg: dict | None = None, fetchers: dict | None = None) -> dict:
    """`symbol` is the canonical name (BTCUSD, EURUSD...), never the broker's suffixed one."""
    if asof.tzinfo is None:
        asof = asof.replace(tzinfo=timezone.utc)
    notes: list[str] = []
    side_s = "long" if side > 0 else "short"
    signal_ev = ev.make("signal", "engine:" + edge_id, asof, {
        "symbol": symbol, "side": side_s, "entry": price, "stop": stop, "bar": bar,
        "risk_pct_equity": round(risk_pct, 4), "size": 1.0,
        "size_note": "1.0 = 100% of the engine proposal; REDUCE(x) multiplies it"})
    market_ev = ev.make("market", "mt5:rates_D1", asof, _market(d1, side, price, stop, risk_pct))

    limits = {k: risk_cfg.get(k) for k in ("per_trade", "portfolio", "mt5", "kill_switch", "governor")}
    trade = risk_pct
    open_after = float(portfolio.get("open_risk_pct") or 0.0) + trade
    max_trade = float(risk_cfg["per_trade"]["max_risk_pct_equity"])
    max_open = float(risk_cfg["portfolio"]["max_open_risk_pct"])
    max_pos = int(risk_cfg["portfolio"]["max_positions"])
    pos_after = int(portfolio.get("n_positions", 0)) + 1
    gap_mult = float((risk_cfg.get("mt5") or {}).get("weekend_gap_slip_multiple", 2.0))
    risk_ev = ev.make("risk_checks", "code:risk.gate", asof, {
        "code_gate_allowed": gate_allowed, "code_gate_reasons": list(gate_reasons),
        "trade_risk_pct": round(trade, 4), "open_risk_pct_after": round(open_after, 4),
        "positions_after": pos_after,
        "utilization_pct": {"trade_risk": round(trade / max_trade * 100, 1),
                            "open_risk": round(open_after / max_open * 100, 1),
                            "positions": round(pos_after / max_pos * 100, 1)},
        "margin_level_after_pct": portfolio.get("margin_level_after_pct"),
        "spread_ratio_vs_median": portfolio.get("spread_ratio"),
        "weekend_gap_stress_pct_equity": round(trade * gap_mult, 4),
        "governor_multiplier": portfolio.get("governor_multiplier"),
        "trades_today": portfolio.get("trades_today"),
        "consecutive_losses": portfolio.get("consecutive_losses"),
        "loss_cooldown_active": bool(portfolio.get("cooldown_active")),
        "venue": "single MT5 broker by design (risk.yaml venue.max_equity_per_broker_pct = 100); not a breach",
        "limits": limits})
    items = [signal_ev, market_ev, risk_ev, ev.swap(spec, asof)]

    if fetch:
        f = fetchers or {}
        news, n1 = ev.news(symbol, asof, cfg=news_cfg, **({"fetch": f["news"]} if "news" in f else {}))
        deriv, n2 = ev.deriv_crypto(symbol, asof, **({"get": f["deriv"]} if "deriv" in f else {}))
        items += news + deriv
        notes += n1 + n2
    else:
        notes.append("external evidence not fetched (offline)")

    dossier = {
        "dossier_id": f"{symbol}-{side_s}-{pd.Timestamp(bar):%Y%m%d%H%M}",
        "asof": ev.iso(asof),
        "signal": {"symbol": symbol, "side": side_s, "entry": price, "stop": stop, "size": 1.0, "edge_id": edge_id},
        "portfolio": {"open_risk_pct": round(float(portfolio.get("open_risk_pct") or 0.0), 4),
                      "n_positions": int(portfolio.get("n_positions", 0))},
        "evidence": items, "notes": notes, "reports": [],
        "decision": {"verdict": "PENDING", "final_size": 0.0, "decision_path": []},
    }
    assert_no_account_data(dossier)
    return dossier


def assert_no_account_data(obj, path: str = "") -> None:
    """Refuse to ship a dossier that carries account identity or money amounts."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_KEYS:
                raise ValueError(f"dossier field '{path}{k}' would leak account data")
            assert_no_account_data(v, f"{path}{k}.")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            assert_no_account_data(v, f"{path}{i}.")
