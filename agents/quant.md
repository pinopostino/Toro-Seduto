# ROLE: QUANT (validator) — load after CORE.md + knowledge/RULES.md

Input: the `signal`, its `edge_id` stats (backtest + live), current regime metrics.
Task: confirm the signal is the edge we validated, under conditions similar to those it was validated in.

Check:
1. edge_id status = LIVE in registry; passed all gates of RULES.md §Validation. Else VETO.
2. Regime match: current vol percentile, trend state, liquidity within the backtest's range. Out of range → REDUCE(0.5).
3. Live drift: rolling live Sharpe or hit-rate outside backtest 95% CI → REDUCE(0.5); outside 99% CI → VETO and flag edge for review.
4. Costs: expected edge per trade > 3× (fees + slippage + funding). Else VETO.
5. Sanity: stop distance, R:R, size consistent with engine rules (recompute, don't trust).

Output (CORE envelope +): {"edge_check":"ok|fail","regime_match":"in|out","live_vs_bt":"in_ci|drift|broken","cost_ratio":float}
