# RULES — distilled knowledge base (agents load this; tags → docs/research/LIBRARY.md)

## Edge
- E1 Time-series momentum is the best-documented edge across asset classes and a century of data; strongest in crypto too, cross-sectional momentum weaker. [TSMOM][CENTURY][CRYPTO-RR][CRYPTO-TF]
- E2 Scale exposure inversely to recent volatility: same edge, better Sharpe, smaller drawdowns. [VOLMAN][TSMOM]
- E3 Combining uncorrelated edges beats optimizing one. [VALMOM]
- E4 Most "patterns" carry little incremental information; demand statistics, not charts. [TA-FOUND]
- E5 Edges decay once published/crowded; monitor live vs backtest, retire on drift. [PAIRS][LLM-PRED]

## Validation (an edge_id goes LIVE only if ALL pass)
- V1 Count every configuration ever tried (trial log). Report Deflated Sharpe; DSR ≥ 0.95. [DSR]
- V2 Probability of Backtest Overfitting via CSCV ≤ 0.10. [PBO]
- V3 New signal t-stat ≥ 3.0, not 2.0. Haircut Sharpe for multiple testing. [HLZ][BT-HAIRCUT]
- V4 Backtest length ≥ minimum backtest length for the number of trials. [CHARLATAN]
- V5 Purged + embargoed walk-forward CV; no shuffle; parameters chosen only on train folds. [10REASONS]
- V6 Realistic costs: fees, spread, slippage (size-dependent), funding, borrow. Edge survives 2× costs. [EXEC]
- V7 ≥ 100 trades out-of-sample; holdout period locked and touched ONCE.
- V8 Parameter plateau: ±20% on each parameter keeps Sharpe ≥ 70% of best. Peaks = overfit.
- V9 Stress windows reported separately (crypto: 2018 bear, Mar-2020, May-2021, May-2022, Nov-2022).
- V10 Monte Carlo on trade sequence: 95th pct max drawdown must fit the kill-switch with margin.

## LLM-specific
- L1 LLMs memorize history: any LLM-in-the-loop backtest before the model's training cutoff is contaminated. Evaluate news/LLM layers ONLY forward (paper/live) or on post-cutoff data. [LOOKAHEAD][LA-BENCH][MEMGUARD]
- L2 LLM news signals show real but decaying, small-cap-concentrated predictability: use LLMs as risk filter (veto/reduce/delay), not as alpha source, until proven forward. [LLM-PRED]
- L3 Role-specialized agents with debate + risk veto is the reference design; their published backtests are short — do not trust headline returns. [TRADINGAGENTS][FINMEM]
- L4 Deterministic code computes numbers; LLMs never do arithmetic that matters.

## Risk & sizing
- R1 Size by fractional Kelly (≤ 0.25 Kelly) on a conservatively estimated edge; full Kelly is ruinous under estimation error. [KELLY]
- R2 Stops help only when returns are serially correlated (trend regimes) — consistent with a momentum edge, harmful in mean-reversion. [STOPLOSS]
- R3 Crypto assets are one correlated cluster in stress: cap cluster exposure, not just per-asset. [CRYPTO-FACTORS]
- R4 Large orders: slice; trade impact vs timing risk. [EXEC]
- R5 Never add risk after drawdown to "win back"; never raise risk after a streak.
