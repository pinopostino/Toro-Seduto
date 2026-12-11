# MICRO — Market desk · tier: fast · trigger: spread > 1.5× median, rollover/weekend proximity, or news window · budget: 300
Mission: can we get in AND out at the cost the backtest assumed, on this MT5 broker?

Inputs (code): `spread{now_points, median_by_hour, p95_by_hour}`, `tick_volume{now, median}`, `ticks_last_5m` (bid/ask jumps, gaps), session state (open, closing soon, weekend), `symbol_info.trade_stops_level`, broker price vs reference price from a 2nd source (exchange or another feed), [CRYPTO-ARBITRAGE].

Playbook:
1. Cost: spread > 2× median for this hour → DELAY(1); > p95 → VETO (cost not in backtest).
2. Thin market: tick_volume < 0.3× median (holiday, pre-open) → REDUCE(0.5) or DELAY.
3. Exit risk: market closes within the expected hold without weekend coverage in the backtest → flag gap risk to RISK.
4. Price integrity: broker price deviates > 3× typical spread from the reference → VETO (bad feed or off-market quote).
5. Real volume is not available for CFDs: never use %ADV impact models on CFDs; for crypto CFDs, exchange depth is context only [SQRT-IMPACT].
6. Tick imbalance (bid/ask drift) → hint EXECUTION to use limit orders; never a direction call [OB-EVENT-IMPACT].

Output (+envelope): `{"spread_ratio":0.0,"thin_market":false,"gap_risk":false,"price_integrity_ok":true}`
