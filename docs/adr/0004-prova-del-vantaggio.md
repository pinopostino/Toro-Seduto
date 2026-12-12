# ADR-0004 · Che cosa significa dimostrare il vantaggio

Stato: Proposta · 12 dicembre 2026 · Commit di riferimento: `abb793d` · Difetti collegati: D1 della [revisione](../reviews/2026-12-12-architecture-review.md)

## Contesto

I gate V1–V12 (`knowledge/RULES.md:11-23`) chiedono fra l'altro t ≥ 3 (V4), Deflated Sharpe ≥ 0,95 (V2) e un holdout toccato una volta sola (V5). L'holdout parte dal 2025 (`config/strategy.yaml:33`).

I numeri (script `e2`, `e3`):

- t = Sharpe × √anni. Per t ≥ 3 servono 9 anni con Sharpe vero 1,0 e 36 con 0,5.
- Sul codice unito, BTC ed ETH 2018–2024, senza swap: Sharpe 1,04 e 0,81, insieme t = 2,66. Sono i due asset più favorevoli, in-sample.
- Circa 10 trade l'anno per simbolo.
- Un holdout di due anni dà al massimo t ≈ 1,4 con Sharpe vero 1,0.
- In 90 giorni di demo la probabilità di perdere, avendo un vantaggio vero con Sharpe 1,0, è del 31%.
- Il trial log è un file locale escluso da git (`.gitignore:16`, `toro/backtest/engine.py:42`), con una riga per simbolo e per esecuzione.
- `toro backtest` esclude l'holdout di default (`toro/research/backtest_run.py:60-61`). `--include-holdout` chiede una conferma e si può ripetere (`toro/cli.py:145-153`).
- Il backtest è a simbolo singolo, ognuno con il suo capitale (`backtest_run.py:85`).

## Opzioni

**A. Tenere i gate come sono.**
- Pro: rigore massimo sulla carta.
- Contro: con i dati disponibili il gate non si può superare onestamente. Il progetto si ferma, oppure si prova finché passa.

**B. Abbassare le soglie.**
- Pro: il gate diventa superabile.
- Contro: una soglia scelta per essere superata non dimostra nulla.

**C. Dividere "il vantaggio esiste" in tre affermazioni, ciascuna con la fonte di evidenza che può davvero sostenerla.**
- Pro: ogni affermazione è verificabile con i dati che abbiamo.
- Contro: l'affermazione complessiva è più debole e va detta così.

## Decisione proposta

Opzione C.

| Affermazione | Fonte di evidenza | Si considera sostenuta quando |
|---|---|---|
| **1. Il momentum time-series esiste** | La letteratura (regole E1, E2). Non lo ridimostriamo: sette anni e nove simboli non possono né confermarlo né smentirlo | È un prior dichiarato, non un risultato nostro |
| **2. La nostra implementazione lo cattura dopo i costi del nostro broker** | Backtest di portafoglio sullo storico del broker, fino al 2024 | Tutte le condizioni qui sotto |
| **3. Il codice live fa ciò che fa il backtest** | Parità per replay in demo | ≥ 95% dei trade coincide per barra e lato su almeno 4 settimane; slittamento mediano entro quello modellato |

**Condizioni per l'affermazione 2**, da scrivere in `docs/research/PREREG_TSMOM.md` *prima* di guardare i dati del broker:

1. Sharpe netto di portafoglio positivo a costi doppi (V6).
2. Risultato positivo anche senza le crypto, e in almeno due classi di asset su tre.
3. Non peggiore della strategia canonica giornaliera (voto dei segni a 20, 60, 120 giorni per 1/volatilità) di più di 0,2 di Sharpe. La versione complessa resta la candidata solo se batte la canonica di almeno 0,2 in tutti e tre i sottoperiodi; altrimenti la candidata diventa la canonica, con uno stop di catastrofe.
4. Almeno 100 trade di portafoglio (V7) e plateau dei parametri (V8).
5. Al massimo 10 configurazioni provate in tutto, tutte nel trial log.

**L'holdout diventa un controllo di sanità, non un test di significatività.** Si apre una volta, alla fine. Passa se lo Sharpe non è sotto −0,5 e il drawdown massimo non supera 1,5 volte quello del backtest. Non può dimostrare il vantaggio e non lo deve pretendere.

**Il gate V4 (t ≥ 3) resta** per i segnali nuovi, senza evidenza pubblicata indipendente. Per le implementazioni di un effetto documentato valgono le tre affermazioni.

**Trial log versionato.** `research/trial_log.jsonl`, in git. Una riga per configurazione e per insieme di dati, non per simbolo. Campi: hash della configurazione, hash dei dati, versione del codice (`git describe --dirty`), universo, periodo, metriche, autore. Vale per chiunque esegua un backtest, persone e assistenti.

**Holdout sbloccabile una volta sola.** L'esclusione di default resta com'è. `--include-holdout` scrive nel trial log versionato una riga con data, autore e motivo; se la riga esiste già, il comando fallisce.

**Parità per replay al posto dell'Expert Advisor.** Ogni settimana il backtester rigira sulle barre del periodo in demo, con lo stesso codice del ciclo (ADR-0001), e confronta i trade con `history_deals_get`.

## Conseguenze

- Il progetto smette di dire "strategia validata statisticamente". Dice: "implementazione di un effetto documentato, verificata contro la versione canonica e contro i costi del broker". `README.md:16` e `README.md:139` vanno riscritti.
- Il rischio che un effetto pubblicato si consumi (regola E6) non si elimina con un backtest. Resta il monitoraggio in demo: errore di tracking rispetto al backtest, come in `PLAN.md:79`.
- Il passaggio al capitale reale resta fuori da questa decisione.
- `knowledge/RULES.md` cambia: V4 riformulato, V9 e V12 (specifici delle crypto su exchange) marcati come non applicabili ai CFD.

## Come si verifica

- `git log research/trial_log.jsonl` mostra una riga per ogni backtest citato in un report.
- Un test chiama due volte `toro backtest --include-holdout` e si aspetta un errore alla seconda.
- La pre-registrazione è unita in `main` con una data precedente al primo backtest sullo storico del broker.
