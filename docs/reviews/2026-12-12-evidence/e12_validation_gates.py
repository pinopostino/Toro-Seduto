"""E12 - toro/validation on real backtests (BTC/ETH H4, 2018..2024, same data and contract as E2).

Shows: (a) the gate statuses after one run; (b) re-running the identical configuration changes V1 and V2,
because the trial log has one row per symbol per run and the gates count rows; (c) the Monte-Carlo drawdown
of V10 against the drawdown the same backtest actually had; (d) what V1/V2 require once the parameter grid
needed by V8 is in the trial log; (e) V8 judges the best row of the grid, not the deployed parameters;
(f) calibration of DSR on zero-skill strategies.
Every run_backtest call is a trial. The trial log is a scratch file in the temp folder, deleted at start.
"""
import math
import sys

sys.dont_write_bytecode = True
import numpy as np
import pandas as pd
import yaml

from _common import CFD_SPEC, ROOT, WORK, load
from toro.backtest import run_backtest
from toro.validation import (deflated_sharpe_ratio, expected_max_sharpe, gate_report, load_trials,
                             min_backtest_length_years, monte_carlo_drawdown, plateau_ok,
                             probabilistic_sharpe_ratio, trial_stats)

risk = yaml.safe_load((ROOT / "config/risk.yaml").read_text(encoding="utf-8"))
KILL = risk["kill_switch"]["max_drawdown_pct"]
LOG = WORK / "trial_log_gates.jsonl"
LOG.unlink(missing_ok=True)
DATA = {}
for sym in ("BTCUSDT", "ETHUSDT"):
    h4, d1 = load(sym)
    h4["spread"] = (h4["close"] * 5e-4 / CFD_SPEC["point"]).round()
    DATA[sym] = (h4, d1)


def one_run():
    return {sym: run_backtest(h4, d1, CFD_SPEC, risk, symbol_name=sym, initial_equity=100_000,
                              periods_per_year=2190.0, trial_log_path=LOG) for sym, (h4, d1) in DATA.items()}


def gates(result, trials):
    returns = result.equity.pct_change().dropna().to_numpy()
    return gate_report(returns=returns, trades=result.trades, equity=result.equity_curve, trials_df=trials,
                       kill_switch_dd_pct=KILL, periods_per_year=2190.0)


def line(report):
    cell = lambda g: f"{g['status']} ({g['value']:.3f} vs {g['threshold']:.3f})"   # noqa: E731
    return " | ".join(f"{k} {cell(report[k])}" for k in ("V1", "V2", "V4", "V10"))


results = one_run()
trials = load_trials(LOG, edge_id="TSMOM_VT_v0")
print(f"(a) one run of the default configuration: {len(trials)} rows in the trial log")
for sym, result in results.items():
    report = gates(result, trials)
    print(f"  {sym}: {line(report)}")
print("  not computable:", [k for k, g in report.items() if g["status"] == "not_computable"])

for _ in range(9):
    one_run()
trials = load_trials(LOG, edge_id="TSMOM_VT_v0")
print(f"(b) same configuration run 9 more times: {len(trials)} rows, {trials['params_hash'].nunique()} distinct "
      f"params_hash, trial_stats = {trial_stats(trials)}")
for sym, result in results.items():
    print(f"  {sym}: {line(gates(result, trials))}")

print("(c) V10: drawdown from shuffled trade P&L vs the drawdown of the backtest itself")
for sym, result in results.items():
    mc = monte_carlo_drawdown([t["net_pnl"] for t in result.trades], 100_000)
    m = result.metrics
    print(f"  {sym}: realised {m['max_drawdown'] * 100:.2f}% | shuffled p50 {mc['p50']:.2f}% p95 {mc['p95']:.2f}% | "
          f"threshold {0.7 * KILL:.1f}% | annual volatility {m['volatility']:.1%}; at the declared 20% the realised "
          f"drawdown scales to about {m['max_drawdown'] * 100 * 0.20 / m['volatility']:.0f}%")

print("(d) rows in the trial log once V8's grid is run, and what V1/V2 then ask (9 symbols):")
for n_configs in (1, 11, 21, 81):
    n = n_configs * 9
    sr0 = [expected_max_sharpe(n, sd ** 2 / 2190) * math.sqrt(2190) for sd in (0.3, 0.5)]
    print(f"  {n_configs:2d} configurations -> N = {n:3d} | Sharpe to beat in V2: {sr0[0]:.2f} to {sr0[1]:.2f} per year "
          f"(Sharpe spread across rows 0.3 to 0.5) | V1 minimum length: {min_backtest_length_years(n, 1.0):.1f} years "
          f"at Sharpe 1.0, {min_backtest_length_years(n, 0.7):.1f} at 0.7")

grid = pd.DataFrame({"lookback": [50, 60, 70, 100, 110, 120], "sharpe": [0.2, 0.9, 0.2, 0.95, 1.0, 0.95]})
out = plateau_ok(grid, ["lookback"])
near = plateau_ok(grid[grid["lookback"] <= 70], ["lookback"])
print(f"(e) deployed lookback 60 sits on a spike (0.2 / 0.9 / 0.2), grid best is 110: plateau_ok -> ok={out['ok']}, "
      f"judged row {out['best']}; around the deployed value -> ok={near['ok']}, ratio {near['worst_neighbor_ratio']:.2f}")

rng = np.random.default_rng(0)
hits_psr = hits_dsr = 0
for _ in range(400):
    x = rng.normal(0, 0.01, (1500, 20))
    sr = x.mean(0) / x.std(0, ddof=1)
    best = int(np.argmax(sr))
    hits_psr += probabilistic_sharpe_ratio(x[:, best]) >= 0.95
    hits_dsr += deflated_sharpe_ratio(x[:, best], 20, float(np.var(sr, ddof=1))) >= 0.95
print(f"(f) best of 20 zero-skill strategies, 400 repetitions: PSR >= 0.95 in {hits_psr / 400:.0%}, "
      f"DSR >= 0.95 in {hits_dsr / 400:.0%}")
