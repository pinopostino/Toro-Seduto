# 🐂 Toro Seduto

> *Il toro che sa aspettare.*
> Desk di trading autonomo multi-agente: entra raramente, entra bene, sopravvive sempre.

**Toro Seduto** è un sistema di trading sistematico in cui un motore deterministico genera segnali da un edge validato statisticamente, e una squadra di agenti LLM (news, quant, red team, risk, capo, journal) li filtra prima che diventino ordini. Gli agenti **non inventano trade**: possono solo approvare, ridurre, rinviare o bloccare.

Il nome è un doppio senso: il *toro* del mercato rialzista e la pazienza di chi resta seduto finché l'occasione non vale il rischio.

## Filosofia
1. **Prima sopravvivere, poi guadagnare.** Obiettivo = Sharpe/Calmar, non rendimento grezzo.
2. **Nessun edge senza prova.** Deflated Sharpe, PBO, walk-forward purged, costi reali ([RULES](knowledge/RULES.md)).
3. **Il default è non fare nulla.** Ogni trade deve guadagnarsi l'ingresso.
4. **I limiti stanno nel codice, non nei prompt** ([risk.yaml](config/risk.yaml)).
5. **Niente look-ahead.** Gli LLM ricordano il passato: lo strato LLM si valida solo in avanti.

## Struttura
```
agents/        prompt di sistema: CORE (condiviso) + un file per ruolo
knowledge/     RULES.md, regole distillate dalla letteratura (caricate dagli agenti)
config/        risk.yaml (limiti rigidi), strategy.yaml (registro degli edge)
docs/          ARCHITECTURE.md, research/LIBRARY.md (paper e libri gratuiti)
PLAN.md        roadmap a fasi con cancelli di qualità
```

## Strategia iniziale
`TSMOM_VT_v0`: momentum time-series multi-orizzonte su crypto liquide, timeframe 4h, con volatility targeting, filtro di regime, stop ATR e Kelly frazionario. È l'edge meglio documentato in letteratura ([LIBRARY](docs/research/LIBRARY.md)). Stato: **ricerca**.

## Stato
Fase 0: fondamenta. Vedi [PLAN.md](PLAN.md).

## ⚠️ Disclaimer
Progetto di ricerca. Il trading comporta il rischio di perdere tutto il capitale investito. Nessun risultato passato o simulato garantisce risultati futuri. Non è consulenza finanziaria.
