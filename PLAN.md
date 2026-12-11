# Piano

Vincoli: **costo zero** (solo API gratuite e modelli locali), **tutto provato su MetaTrader 5** (backtest, Strategy Tester, conto demo) e **nessun capitale reale** finché i gate non sono verdi.

## MVP

L'MVP (Minimum Viable Product) è la versione più piccola del sistema che funziona da capo a fondo:

```
dati gratuiti → knowledge graph → motore quant → 3 agenti LLM → decisione → ordine sul conto demo MT5 → journal
```

| Componente | Nell'MVP | Implementazione |
|---|---|---|
| Motore quant (`TSMOM_VT_v0`) | Sì | Codice |
| Limiti di rischio, kill-switch, governor | Sì | Codice (`risk.yaml`) |
| MT5 Adapter (dati, specifiche, ordini) | Sì | Python, pacchetto `MetaTrader5` |
| Knowledge graph temporale | Sì, versione ridotta (eventi, entità, evidenze, episodi) | DuckDB (`kg/schema.sql`) |
| **NEWS** | Sì | LLM locale |
| **DERIV** | Sì | LLM locale |
| **RISK** | Sì | LLM locale + codice |
| CAPO, AUDITOR, DATA_QA, SENTINEL | Sì, come regole in codice | Deterministico |
| Gli altri 11 agenti | No | Prompt pronti, entrano uno alla volta dopo la valutazione |

Perché questi tre: NEWS copre il rischio da evento (la fonte di perdite più grande che il grafico non vede), DERIV lavora su numeri esatti (facile da valutare), RISK è il veto finale. Insieme coprono informazione, posizionamento e sopravvivenza.

## Valutazione degli agenti

Un agente entra nel sistema come una strategia: solo se dimostra di aggiungere valore.

1. **Shadow mode.** L'agente gira su ogni dossier; il suo verdetto viene registrato ma **non applicato**. Si misura cosa sarebbe successo.
2. **Baseline.** Il confronto è sempre contro il motore quant da solo, con gli stessi limiti di rischio.
3. **Ablation.** Si valuta il contributo di ogni agente separatamente: base, base + NEWS, base + DERIV, base + RISK, base + tutti.
4. **Metriche:**

| Metrica | Definizione |
|---|---|
| Precisione dei veti | Quota di trade bloccati che sarebbero stati in perdita |
| Valore netto dei veti | Perdite evitate − guadagni persi, in R |
| ΔSharpe, ΔMax drawdown | Sistema con agente − baseline, con intervallo di confidenza bootstrap |
| Tasso di errore di schema | Output JSON non validi / chiamate |
| Cattura delle injection | Quota di casi avversari sintetici bloccati |
| Latenza | Secondi per dossier |

5. **Regola di ingresso.** L'agente passa da shadow a live se il valore netto dei veti è positivo e il ΔMax drawdown è negativo con confidenza al 90%. Altrimenti resta in shadow o viene riscritto.

Limite da conoscere: con 100–200 trade all'anno servono mesi per avere abbastanza dati. Un agente che ha bloccato 10 trade non ha ancora dimostrato nulla.

## Roadmap 30 / 60 / 90 giorni

### Giorni 1–30: dati e motore
- Conto demo MT5 presso il broker scelto; MT5 Adapter: connessione, export dello storico H4/D1 e dei tick, specifiche dei simboli, conversione dell'orario del server in UTC.
- Funding e open interest crypto via `ccxt` e COT della CFTC come dati di contesto.
- Script MQL5 che esporta il calendario economico in CSV.
- Controlli di qualità dei dati; universo point-in-time.
- Backtester event-driven con i costi reali del broker: spread per ora del giorno, commissioni, swap (giorno triplo incluso), slippage.
- Trial log; ricerca su `TSMOM_VT_v0` con walk-forward purgato; holdout 2025–2026 bloccato.
- Ingestione notizie: RSS degli exchange, regolatori, Fed/BLS, DefiLlama. Raw store con hash.
- Knowledge graph: schema, entity linking deterministico, calendario eventi.
- **Gate:** dati puliti; report del backtest completo; KG interrogabile per `asof`.

### Giorni 31–60: agenti in shadow
- Runtime degli agenti con Ollama; validazione degli output con pydantic contro `schemas/`.
- NEWS, DERIV, RISK attivi in **shadow mode**; CAPO, AUDITOR, DATA_QA, SENTINEL come regole in codice.
- Estrazione eventi con LLM locale nel KG; retrieval ibrido (esatto, grafo, full-text, vettoriale).
- Suite avversaria: news false, injection, omoglifi, dati vecchi, errori API.
- Motore riscritto come Expert Advisor MQL5; **test di parità** nello Strategy Tester di MT5 (tick reali) contro il backtester Python.
- Motore da solo sul conto demo MT5.
- **Gate:** edge `TSMOM_VT_v0` promosso a paper dai gate V1–V12; parità ≥ 95% dei trade; 100% dei casi avversari gestiti.

### Giorni 61–90: prima valutazione
- Motore sul conto demo MT5; agenti in shadow su ogni dossier.
- Memoria episodica: episodi, riassunti settimanali del JOURNAL.
- Primo report di ablation: baseline vs ciascun agente.
- Decisione su quali agenti passare da shadow a live (in paper) e quale aggiungere dopo (candidati: MACRO, REGIME, RED_TEAM).
- **Gate:** report di ablation con intervalli di confidenza; nessuna violazione di rischio.

## Dopo i 90 giorni
1. Paper trading completo per almeno 60 giorni: tracking error rispetto al backtest dentro l'IC 95%.
2. Conto reale MT5 con il 5–10% del capitale previsto, stessi limiti, approvazione umana per il primo trade di ogni edge.
3. Scala a scalini (massimo ×2 ogni 30 giorni se i gate restano verdi).
4. Gli agenti restanti entrano uno alla volta con lo stesso protocollo shadow → ablation.

## Regole che non si toccano
- Mai modificare `risk.yaml` durante un drawdown.
- Mai riottimizzare i parametri guardando il P&L live.
- Kill-switch scattato: il sistema resta spento finché non c'è un post-mortem scritto.
