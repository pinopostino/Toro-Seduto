"""Glue between MT5 history and the backtester: `toro backtest`.

Inputs : data/history/<SYMBOL>_<TF>.parquet and data/history/specs.json (from `toro mt5 history`)
Output : data/backtests/<timestamp>/ (metrics.json, summary.md, <SYMBOL>_trades.csv, <SYMBOL>_equity.csv)
Every run is appended to data/trial_log.jsonl by the engine (V1: every trial counts).

The holdout period (config/strategy.yaml validation.holdout_start) is EXCLUDED by default.
Using it is a one-time event, recorded in the trial log and in the report.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import yaml

from toro.backtest import run_backtest
from toro.paths import CONFIG, DATA

HISTORY = DATA / "history"
OUT = DATA / "backtests"
CRYPTO = {"BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "BNBUSD"}


def _cfg(name: str) -> dict:
    return yaml.safe_load((CONFIG / name).read_text(encoding="utf-8"))


def load_specs() -> dict:
    path = HISTORY / "specs.json"
    if not path.exists():
        raise FileNotFoundError("data/history/specs.json missing: run `toro mt5 history` first")
    return json.loads(path.read_text(encoding="utf-8"))


def load_history(symbol: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    h4, d1 = HISTORY / f"{symbol}_H4.parquet", HISTORY / f"{symbol}_D1.parquet"
    if not h4.exists() or not d1.exists():
        raise FileNotFoundError(f"history for {symbol} missing: run `toro mt5 history --symbol {symbol}`")
    return pd.read_parquet(h4), pd.read_parquet(d1)


def run(symbols: list[str], *, initial_equity: float, slippage_points: float, include_holdout: bool,
        start: str | None = None, trial_log_path: Path | None = None) -> tuple[Path, list[dict]]:
    strategy, risk = _cfg("strategy.yaml"), _cfg("risk.yaml")
    edge = strategy["edges"][0]
    holdout = str((edge.get("validation") or {}).get("holdout_start") or strategy.get("holdout_start") or "2025-01-01")
    specs = load_specs()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = OUT / stamp
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for sym in symbols:
        try:
            h4, d1 = load_history(sym)
            if start:
                h4, d1 = h4[h4.index >= start], d1[d1.index >= pd.Timestamp(start) - pd.Timedelta(days=400)]
            if not include_holdout:
                h4, d1 = h4[h4.index < holdout], d1[d1.index < holdout]
            spec = specs[sym]
            res = run_backtest(h4, d1, spec, risk, symbol_name=sym, initial_equity=initial_equity,
                               params={"signal": {"lookbacks_days": (edge.get("signal") or {}).get("lookbacks_days", [20, 60, 120]),
                                                  "bars_per_day": 6}},
                               slippage_points=slippage_points,
                               periods_per_year=2190.0 if sym in CRYPTO else 1512.0,
                               edge_id=edge["id"] + ("+HOLDOUT" if include_holdout else ""),
                               **({"trial_log_path": trial_log_path} if trial_log_path else {}))
            pd.DataFrame(res.trades).to_csv(out / f"{sym}_trades.csv", index=False)
            res.equity_curve.to_csv(out / f"{sym}_equity.csv")
            m = res.metrics
            rows.append({"symbol": sym, "from": str(h4.index[0])[:10], "to": str(h4.index[-1])[:10], **m})
        except Exception as e:  # one symbol must not stop the batch
            rows.append({"symbol": sym, "error": f"{e.__class__.__name__}: {e}"})
    (out / "metrics.json").write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    (out / "summary.md").write_text(_summary(rows, include_holdout, holdout, slippage_points), encoding="utf-8")
    return out, rows


def _summary(rows: list[dict], include_holdout: bool, holdout: str, slippage: float) -> str:
    lines = [f"# Backtest TSMOM_VT_v0 - {datetime.now():%Y-%m-%d %H:%M}", "",
             f"- Holdout ({holdout} ->): {'**INCLUSO (uso una tantum)**' if include_holdout else 'escluso'}",
             f"- Slippage: {slippage} punti per lato; spread storico per barra; swap e commissioni del broker",
             "- Ogni simbolo è un backtest separato con lo stesso capitale iniziale (non è un portafoglio).",
             "- Questi numeri NON sono una prova del vantaggio: servono i gate V1-V12 (knowledge/RULES.md).", "",
             "| Simbolo | Periodo | Trade | CAGR | Sharpe | Max DD | Hit rate | R medio | Costi |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if "error" in r:
            lines.append(f"| {r['symbol']} | errore: {r['error'][:80]} | | | | | | | |")
            continue
        lines.append(f"| {r['symbol']} | {r['from']} → {r['to']} | {r['n_trades']} | {r['cagr']:.1%} | "
                     f"{r['sharpe']:.2f} | {r['max_drawdown']:.1%} | {r['hit_rate']:.0%} | {r['average_r']:.2f} | "
                     f"{r['total_costs']:.0f} |")
    return "\n".join(lines) + "\n"
