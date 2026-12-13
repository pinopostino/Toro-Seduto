# Decisioni di architettura (ADR)

Ogni file registra una decisione: il contesto, le opzioni considerate, la scelta e le sue conseguenze. Stato possibile: *Proposta*, *Accettata*, *Sostituita*.

| ADR | Decisione | Stato |
|---|---|---|
| [0001](0001-un-motore-due-broker.md) | Un solo codice di rischio e un solo ciclo di decisione per backtest e live; la posizione la dice sempre il broker | Proposta |
| [0002](0002-orologio-del-server.md) | Tenere la conversione in UTC già scritta, con tre garanzie: verifica dell'offset a ogni avvio, stima corretta, D1 contro H4 | Proposta |
| [0003](0003-esecuzione-run-once.md) | Il runner gira un passaggio per volta, lanciato dall'Utilità di pianificazione, con sei garanzie in più | Proposta |
| [0004](0004-prova-del-vantaggio.md) | La prova del vantaggio si divide in tre affermazioni con tre fonti di evidenza | Proposta |
| [0005](0005-agenti-congelati.md) | Gli agenti restano fermi finché il motore non supera due condizioni misurabili | Proposta |
| [0006](0006-guardie-chiuse-per-costruzione.md) | La decisione finale sugli agenti è una funzione che non può salire: ciò che non si legge da un gate vale zero | Proposta |

Le prove a sostegno sono in [`../reviews/2026-12-12-architecture-review.md`](../reviews/2026-12-12-architecture-review.md) (ADR 0001–0005) e in [`../reviews/2026-12-12-guards-validation-review.md`](../reviews/2026-12-12-guards-validation-review.md) (ADR 0006).
