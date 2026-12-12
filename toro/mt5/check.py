"""MT5 diagnostic — READ-ONLY. Sends no orders.

Connects to the running MetaTrader 5 terminal, checks the account, and for every
symbol in config/broker.yaml reports the broker specs Toro Seduto needs
(lots, tick value, stops level, swap, filling, history depth, server UTC offset).
Writes reports/mt5_check_<timestamp>.json (git-ignored).
"""
import json
import sys
import time
from datetime import datetime, timezone

import pandas as pd
import yaml

from toro.paths import CONFIG, REPORTS

try:
    import MetaTrader5 as mt5
except ImportError:  # non-Windows or extra not installed
    mt5 = None

TRADE_MODE = {0: "DEMO", 1: "CONTEST", 2: "REAL"}
MARGIN_MODE = {0: "netting", 1: "exchange", 2: "hedging"}
FILLING = {1: "FOK", 2: "IOC", 4: "BOC"}


def fillings(mask: int) -> list:
    names = [name for bit, name in FILLING.items() if mask & bit]
    return names or ["RETURN"]


def find_symbol(canonical: str, mapped: str):
    for name in (mapped, canonical):
        if name and mt5.symbol_info(name) is not None:
            return name, []
    candidates = mt5.symbols_get(f"*{canonical}*") or []
    return None, [s.name for s in candidates][:5]


def main() -> None:
    if mt5 is None:
        sys.exit("MetaTrader5 package not installed (Windows only): pip install -e .[mt5]")
    if not mt5.initialize():
        sys.exit(f"Cannot connect to the MT5 terminal: {mt5.last_error()}. "
                 "Open MetaTrader 5, log in, and enable Algo Trading.")
    try:
        term, acc = mt5.terminal_info(), mt5.account_info()
        if acc is None:
            sys.exit("Terminal open but no account logged in.")
        mode = TRADE_MODE.get(acc.trade_mode, str(acc.trade_mode))
        print(f"Terminal build {term.build} | connected={term.connected} | algo trading allowed={term.trade_allowed}")
        print(f"Account: {acc.company} | server {acc.server} | {mode} | {acc.currency} | "
              f"leverage 1:{acc.leverage} | margin mode {MARGIN_MODE.get(acc.margin_mode, acc.margin_mode)}")
        if mode == "REAL":
            print("WARNING: REAL account. This script is read-only, but Toro Seduto must be tested on DEMO first.")

        cfg = yaml.safe_load((CONFIG / "broker.yaml").read_text(encoding="utf-8"))
        report = {"checked_at_utc": datetime.now(timezone.utc).isoformat(),
                  "account": {"company": acc.company, "server": acc.server, "mode": mode,
                              "currency": acc.currency, "leverage": acc.leverage,
                              "margin_mode": MARGIN_MODE.get(acc.margin_mode, acc.margin_mode)},
                  "terminal": {"build": term.build, "trade_allowed": term.trade_allowed},
                  "symbols": {}, "missing": {}}
        offsets = []

        for canonical, mapped in (cfg.get("symbols") or {}).items():
            name, candidates = find_symbol(canonical, mapped)
            if name is None:
                report["missing"][canonical] = candidates
                print(f"  {canonical:8} NOT FOUND  candidates: {candidates or '-'}")
                continue
            mt5.symbol_select(name, True)
            s = mt5.symbol_info(name)
            rates = mt5.copy_rates_from_pos(name, mt5.TIMEFRAME_H4, 0, 50000)
            first_bar = (datetime.fromtimestamp(int(rates[0]["time"]), timezone.utc).date().isoformat()
                         if rates is not None and len(rates) else None)
            tick = mt5.symbol_info_tick(name)
            if tick is not None and abs(time.time() - tick.time) < 6 * 3600:
                offsets.append(round((tick.time - time.time()) / 3600))
            report["symbols"][canonical] = {
                "broker_symbol": name, "spread_points": s.spread, "digits": s.digits, "point": s.point,
                "contract_size": s.trade_contract_size, "volume_min": s.volume_min,
                "volume_step": s.volume_step, "volume_max": s.volume_max,
                "tick_value": s.trade_tick_value, "tick_size": s.trade_tick_size,
                "stops_level": s.trade_stops_level, "freeze_level": s.trade_freeze_level,
                "swap_long": s.swap_long, "swap_short": s.swap_short,
                "swap_triple_day": s.swap_rollover3days, "filling": fillings(s.filling_mode),
                "trade_mode": s.trade_mode, "profit_ccy": s.currency_profit,
                "h4_bars": 0 if rates is None else len(rates), "h4_first_bar": first_bar}
            print(f"  {canonical:8} -> {name:12} spread {s.spread:>5} pts | min lot {s.volume_min} "
                  f"step {s.volume_step} | H4 bars {report['symbols'][canonical]['h4_bars']} since {first_bar}")

        report["server_utc_offset_hours_estimate"] = max(set(offsets), key=offsets.count) if offsets else None
        mode = (cfg.get("time") or {}).get("server_time", "ny_close")
        try:
            from toro.mt5.timeconv import offset_hours

            expected = offset_hours(pd.Timestamp(int(time.time()), unit="s"), mode)
        except ValueError:
            expected = None
        report["server_time_mode"], report["server_utc_offset_expected"] = mode, expected
        est = report["server_utc_offset_hours_estimate"]
        if est is not None and expected is not None and abs(est - expected) >= 1:
            print(f"WARNING: broker offset looks like UTC{est:+.0f} but config/broker.yaml server_time='{mode}' "
                  f"expects UTC{expected:+.0f}. Fix time.server_time (e.g. fixed:{est:+.0f}) before using history.")
        print(f"Estimated server UTC offset: {report['server_utc_offset_hours_estimate']} h "
              "(needs a symbol with recent ticks; weekends may give no estimate)")

        out = REPORTS / f"mt5_check_{datetime.now():%Y%m%d_%H%M%S}.json"
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(f"Report written to {out}")
    finally:
        mt5.shutdown()

