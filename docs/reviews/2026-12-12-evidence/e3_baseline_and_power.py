"""E3 - (1) TSMOM_VT_v0 as merged vs the canonical daily TSMOM it cites, (2) statistical power table.

Baseline B was fixed BEFORE looking at its result:
    w_t = vote(20, 60, 120 daily closes) * min(0.20 / realised_vol_20d, 2), decided at the D1 close, held next day.
No regime filter, no breakout, no stops, no time stop. Cost: 5 bps per unit of turnover.
Two trials on BTC/ETH 2018..2024 (holdout untouched). In-sample, two hindsight-selected assets: NOT evidence of edge.
"""
import sys

sys.dont_write_bytecode = True
from math import erf, sqrt

import numpy as np
import yaml

from _common import CFD_SPEC, ROOT, WORK, load
from toro.backtest import run_backtest
from toro.quant.indicators import realized_vol, tsmom_vote

risk = yaml.safe_load((ROOT / "config/risk.yaml").read_text(encoding="utf-8"))


def sharpe(r):
    r = r.dropna()
    return r.mean() / r.std(ddof=1) * np.sqrt(365), len(r) / 365


A, B = {}, {}
for sym in ("BTCUSDT", "ETHUSDT"):
    h4, d1 = load(sym)
    h4["spread"] = (h4["close"] * 5e-4 / CFD_SPEC["point"]).round()
    res = run_backtest(h4, d1, CFD_SPEC, risk, symbol_name=sym, initial_equity=100_000,
                       trial_log_path=WORK / "trial_log_review.jsonl")
    a = (res.equity / 100_000).diff().resample("1D").sum()
    c = d1["close"]
    w = (tsmom_vote(c, (20, 60, 120)) * (0.20 / realized_vol(c, 20, 365)).clip(upper=2.0)).shift(1)
    b = w * c.pct_change() - w.diff().abs() * 5e-4
    start = b.first_valid_index()
    A[sym], B[sym] = a.loc[start:], b.loc[start:]
    (sa, ya), (sb, yb), (sh, _) = sharpe(A[sym]), sharpe(B[sym]), sharpe(c.pct_change().loc[start:])
    print(f"{sym}: A merged engine Sharpe {sa:+.2f} (t {sa * sqrt(ya):+.2f}) | B daily baseline Sharpe {sb:+.2f} "
          f"(t {sb * sqrt(yb):+.2f}) | buy&hold Sharpe {sh:+.2f} | corr(A,B) {A[sym].corr(B[sym]):.2f}")
pa, pb = A["BTCUSDT"] + A["ETHUSDT"], (B["BTCUSDT"] + B["ETHUSDT"]) / 2
(sa, ya), (sb, yb) = sharpe(pa), sharpe(pb)
se = sqrt(2 * (1 - pa.corr(pb)) / ya)       # rough s.e. of a Sharpe difference between correlated strategies
print(f"BTC+ETH: A Sharpe {sa:+.2f} (t {sa * sqrt(ya):+.2f}, vol {pa.std() * np.sqrt(365):.1%}) | "
      f"B Sharpe {sb:+.2f} (t {sb * sqrt(yb):+.2f}, vol {pb.std() * np.sqrt(365):.1%}) | "
      f"difference {sb - sa:+.2f} with s.e. ~{se:.2f} -> not significant")
for lo, hi in (("2018", "2019"), ("2020", "2021"), ("2022", "2024")):
    print(f"   {lo}-{hi}: A {sharpe(pa.loc[lo:hi])[0]:+.2f}   B {sharpe(pb.loc[lo:hi])[0]:+.2f}")

phi = lambda x: 0.5 * (1 + erf(x / sqrt(2)))  # noqa: E731
print("\nPower, by TRUE annual Sharpe (t = Sharpe * sqrt(years)):")
print("  Sharpe | years for t>=3 (V4) | t on a 2-year holdout | P(loss in a 90-day demo) | P(loss in 1 year)")
for sr in (0.3, 0.5, 0.7, 1.0, 1.5):
    print(f"   {sr:.1f}   | {9 / sr ** 2:15.1f}     | {sr * sqrt(2):13.2f}         | {phi(-sr * sqrt(90 / 365)):15.0%}          | {phi(-sr):10.0%}")
