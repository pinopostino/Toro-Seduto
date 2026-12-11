# Architettura

Ispirata ad ARTEMIS (supervisore + sub-agenti + triage) e TradingAgents (ruoli + dibattito + risk team), con una regola in più: **gli LLM non generano rischio, lo filtrano.**

```
 dati mercato ─┐                       ┌─ SCOUT (news/eventi)  ─┐
 (ccxt, 4h)    ├─► ENGINE ─► signal ──►├─ QUANT (validazione)  ─┼─► CAPO ─► RISK GATE ─► EXECUTOR ─► exchange
 news feed ────┘  (codice              ├─ RED_TEAM (contro)    ─┤   (LLM)   (codice,     (codice)
                  deterministico)      └─ RISK (veto, LLM)     ─┘            risk.yaml)
                                                                                  │
                                              JOURNAL ◄── fill, P&L, decisioni ◄──┘
                                              (memoria, post-mortem, proposte → umano)
```

| Componente | Tipo | Può fare | Non può fare |
|---|---|---|---|
| ENGINE | Codice | Calcolare segnali, size, stop da `strategy.yaml` | Agire senza approvazione |
| SCOUT, QUANT, RED_TEAM, RISK | LLM | APPROVE / REDUCE / DELAY / VETO | Aumentare la size, creare trade |
| CAPO | LLM | Combinare i verdetti (size = minimo delle riduzioni) | Superare la size dell'engine |
| RISK GATE | Codice | Bloccare tutto ciò che viola `risk.yaml`, kill-switch | Essere scavalcato |
| EXECUTOR | Codice | Ordini limit/market, cancellazioni, retry | Decidere |
| JOURNAL | LLM + DB | Post-mortem, punteggio per agente, proposte | Cambiare regole da solo |

## Principi
1. **Doppia serratura**: limiti di rischio controllati in codice prima *e* dopo gli agenti.
2. **Default = non fare nulla**: dossier incompleto, dati vecchi o errore API → nessun trade.
3. **Niente look-ahead**: gli agenti vedono solo input con timestamp ≤ ora decisione; lo strato LLM si valida solo in avanti (vedi RULES L1).
4. **Token-efficienti**: `CORE.md` + `RULES.md` in prompt cache; ogni ruolo aggiunge ~200 token; output solo JSON. Gli agenti si chiamano solo quando l'engine produce un segnale (poche volte a settimana con timeframe 4h), non ad ogni tick.
5. **Modelli**: modello veloce per SCOUT/QUANT/RISK, modello più forte per CAPO e RED_TEAM. Le chiamate ad alto volume (sentiment su molte news) passano da FinBERT o dal lessico in locale.
6. **Tutto è loggato**: input, prompt, versione del modello, output, ordine. Ogni decisione è riproducibile.

## Stack previsto
Python 3.11+, `ccxt` (exchange + testnet), `pandas`/`polars`, backtester event-driven proprio (vettoriale solo per la ricerca), `pydantic` per gli schemi JSON degli agenti, SQLite/DuckDB per journal e trial log, Anthropic SDK con prompt caching.
