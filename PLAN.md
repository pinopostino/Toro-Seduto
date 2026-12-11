# Piano — da zero a soldi veri (con i cancelli)

Ogni fase ha un **gate**: se non passa, non si va avanti. Niente scorciatoie.

## Fase 0: Fondamenta (settimana 1)
- Struttura repo, config, 19 prompt di agenti in 9 desk, schemi, CI di integrità, libreria di 90+ fonti ✅
- Scelta exchange + testnet, chiavi API **senza permesso di prelievo**
- **Gate**: `.env` fuori da git, kill-switch scritto e testato prima di qualsiasi altra cosa

## Fase 1: Dati (settimane 1-2)
- Downloader OHLCV 4h/1d + funding rate (ccxt), storico ≥ 2018 per BTC/ETH
- Controlli qualità: buchi, duplicati, outlier, timezone UTC, universo point-in-time (niente survivorship bias)
- **Gate**: report qualità dati pulito

## Fase 2: Backtester + ricerca dell'edge (settimane 2-5)
- Backtester event-driven con fee, spread, slippage dipendente dalla size, funding
- Trial log: **ogni** configurazione provata viene registrata (serve per DSR/PBO)
- Ricerca su `TSMOM_VT_v0` con walk-forward purged; holdout 2025-2026 **bloccato**
- **Gate** = RULES §Validation V1-V10 tutti verdi → edge passa a `paper`

## Fase 3: Agenti (settimane 4-6, in parallelo)
- Schemi pydantic per ogni ruolo, orchestratore, logging completo
- Test avversari: news false, dati vecchi, API in errore, prompt injection nelle news → il sistema deve rispondere VETO / no-trade
- **Gate**: 100% dei casi avversari gestiti correttamente

## Fase 4: Paper trading (≥ 60 giorni)
- Sistema completo su testnet/paper, dati live
- Metriche: tracking error vs backtest, slippage reale vs modello, precisione dei VETO per agente, costo token/trade
- **Gate**: live entro l'IC 95% del backtest, nessuna violazione di rischio, nessun bug operativo aperto

## Fase 5: Live micro (≥ 60 giorni)
- 5-10% del capitale previsto, stessi limiti
- **Gate**: come Fase 4 + slippage reale ≤ 1.5× il modello

## Fase 6: Scala
- Aumento capitale a scalini (×2 max ogni 30 giorni se i gate restano verdi)
- Ricerca dell'edge successivo dal backlog (funding carry → XS momentum → pairs); ognuno rifà Fase 2→5

## Regole che non si toccano
- Mai modificare `risk.yaml` durante un drawdown.
- Mai riottimizzare i parametri guardando il P&L live.
- Kill-switch scattato → il sistema resta spento finché un umano non ha scritto il post-mortem.
