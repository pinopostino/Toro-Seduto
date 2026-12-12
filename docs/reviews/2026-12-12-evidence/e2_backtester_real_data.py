"""E2 - the merged backtester (toro/backtest/engine.py) on real BTC/ETH H4 candles, 2018..2024.

Shows: (a) signals dropped by the minimum lot, (b) Sharpe annualisation for 24/7 symbols,
(c) the volatility the risk.yaml sizing really produces, (d) minimum equity for the smallest lot.
Diagnostic only: default parameters, plausible (not real) contract specs, no swaps. Each run is a trial;
the trial log is redirected to the temp folder so the repository's own log is not touched.
"""
import sys

sys.dont_write_bytecode = True
import numpy as np
import pandas as pd
import yaml

from _common import CFD_SPEC, ROOT, WORK, load
from toro.backtest import run_backtest
from toro.quant.indicators import atr
from toro.quant.signals import tsmom_vt_signals
from toro.quant.sizing import risk_to_lots

risk = yaml.safe_load((ROOT / "config/risk.yaml").read_text(encoding="utf-8"))
LOG = WORK / "trial_log_review.jsonl"
curves = {}
for sym in ("BTCUSDT", "ETHUSDT"):
    h4, d1 = load(sym)
    h4["spread"] = (h4["close"] * 5e-4 / CFD_SPEC["point"]).round()      # ~5 bps, in points
    years = (h4.index[-1] - h4.index[0]).days / 365.25
    sig = tsmom_vt_signals(h4, d1)
    n_sig = int(sig["entry"].notna().sum())
    print(f"\n{sym}: {years:.1f} years, signal-module entries {n_sig} ({n_sig / years:.1f}/yr), "
          f"time in market {np.mean(sig['side'] != 0):.0%}")
    for equity in (10_000, 100_000):
        r = run_backtest(h4, d1, CFD_SPEC, risk, symbol_name=sym, initial_equity=equity, trial_log_path=LOG)
        t, m = pd.DataFrame(r.trades), r.metrics
        by_year = t.groupby(pd.to_datetime(t["entry_time"]).dt.year).size().to_dict()
        rr = t["r_multiple"]
        print(f"  equity {equity:>7,}: trades {m['n_trades']:3d} of {n_sig} signals | avg R {m['average_r']:+.2f} "
              f"| t(R) {rr.mean() / rr.std(ddof=1) * np.sqrt(len(rr)):+.2f} | hit {m['hit_rate']:.0%} "
              f"| Sharpe at 1512 bars/yr {m['sharpe']:+.2f}, at 2190 bars/yr {m['sharpe'] * np.sqrt(2190 / 1512):+.2f} "
              f"| annual vol {m['volatility'] * np.sqrt(2190 / 1512):.1%} | max DD {m['max_drawdown']:.1%}")
        print(f"     trades by year {by_year}")
        if equity == 100_000:
            curves[sym] = r.equity / equity - 1.0
            print("     exits", t["exit_reason"].value_counts().to_dict(), "| median hold", int(t["bars_held"].median()), "H4 bars")
            notional = t["entry_price"] * t["lots"] * CFD_SPEC["contract_size"]
            fin_r = 0.20 * notional / t["risk_amount"] * t["bars_held"] / 6 / 365      # 20%/yr on notional, in R
            print(f"     financing at 20%/yr on notional would cost {fin_r.mean():.3f} R per trade "
                  f"= {fin_r.mean() / m['average_r']:.0%} of the average R (notional/risk {np.mean(notional / t['risk_amount']):.1f}x)")
    ts = np.flatnonzero((sig["exit_reason"] == "time_stop").to_numpy())
    ent = np.flatnonzero(sig["entry"].notna().to_numpy())
    side = sig["side"].to_numpy()
    back = sum(1 for i in ts if len(ent[ent > i]) and side[ent[ent > i][0]] == side[i - 1] and ent[ent > i][0] - i <= 30)
    print(f"  time-stop exits {len(ts)}, of which re-entered in the same direction within 5 days: {back}")
    a = float(atr(d1["high"], d1["low"], d1["close"], 14).iloc[-2])
    px = float(d1["close"].iloc[-2])
    loss = 2.5 * a * CFD_SPEC["contract_size"] * CFD_SPEC["volume_min"]
    lots = risk_to_lots(10_000, 0.5, px, px - 2.5 * a, 0.01, 0.01, 0.01, 0.01, 100)
    print(f"  end of 2024: price {px:,.0f}, ATR(14,D1) {a:,.0f} -> loss at stop of the smallest lot {loss:,.0f} USD "
          f"-> minimum equity long {loss / 0.005:,.0f}, short {loss / 0.0025:,.0f} | risk_to_lots at 10k = {lots}")

both = (curves["BTCUSDT"] + curves["ETHUSDT"]).diff().dropna()            # two positions sharing one account
daily = both.resample("1D").sum()
print(f"\nBTC+ETH on one account, risk.yaml sizing: annual vol {daily.std() * np.sqrt(365):.1%}, "
      f"annual return {daily.mean() * 365:+.1%}, Sharpe {daily.mean() / daily.std() * np.sqrt(365):+.2f} "
      f"(risk.yaml portfolio.target_vol_annual = {risk['portfolio']['target_vol_annual']:.0%})")
