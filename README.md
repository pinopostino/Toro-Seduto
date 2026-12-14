# Toro Seduto

Un programma di ricerca per il trading su MetaTrader 5 (MT5). Calcola i segnali
di una strategia semplice, controlla il rischio con regole scritte nel codice
e registra ogni decisione. Di default **non invia ordini**.

[![CI](https://github.com/pinopostino/Toro-Seduto/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/pinopostino/Toro-Seduto/actions/workflows/ci.yml)

## L'idea, in breve

1. Il programma guarda i prezzi passati e propone operazioni secondo una
   strategia definita in anticipo (vedi [La strategia](#la-strategia)).
2. Prima di qualsiasi ordine, dei controlli di rischio fissi possono ridurre
   la dimensione dell'operazione o bloccarla.
3. Ogni decisione viene scritta in un registro (`toro journal`), così si può
   sempre controllare perché è stata presa.
4. Gli agenti basati su modelli di linguaggio (LLM) sono pensati come filtri
   ulteriori: leggono notizie e dati, e possono solo ridurre o bloccare un
   trade. Nella prima versione sono attivi NEWS, DERIV e RISK, in **modalità
   ombra**: `toro run` chiede il loro parere su ogni ingresso approvato dal
   codice e lo registra, ma non cambia l'ordine. Usano modelli gratuiti in
   cloud (OpenRouter, poi Gemini, poi Ollama se installato): vedi
   [docs/LLM_PROVIDERS.md](docs/LLM_PROVIDERS.md).

In altre parole: i numeri importanti li calcola il codice deterministico, non
un modello di linguaggio. Il modello può aggiungere un parere, non può
aumentare l'esposizione.

## Installazione

Serve **Windows** (MetaTrader 5 esiste solo lì) e Python 3.11 o superiore.
Su Linux/macOS si possono usare solo le parti che non parlano con MT5
(knowledge graph, test).

```bat
git clone https://github.com/pinopostino/Toro-Seduto.git
cd Toro-Seduto
install.bat
```

`install.bat` crea un ambiente virtuale (`.venv`), installa il pacchetto con
il supporto MT5, crea il file `.env` dai valori di esempio e inizializza il
database della knowledge graph. Non installa MT5: quello va scaricato a parte
dal sito del broker (guida: [docs/SETUP_MT5.md](docs/SETUP_MT5.md)).

Opzioni dell'installer:

```bat
install.bat -WithKG       :: aggiunge la conversione dei PDF della libreria (download grande)
install.bat -WithOllama   :: scarica i modelli di linguaggio locali consigliati
install.bat -Dev          :: aggiunge gli strumenti di sviluppo (pytest)
```

Per usare il comando `toro` nella finestra corrente (PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
toro doctor
```

Se non attivi l'ambiente, puoi comunque chiamare i comandi con il percorso
completo, per esempio `.\.venv\Scripts\toro.exe doctor`.

## Primi comandi, in ordine

Dopo l'installazione, questo è il percorso normale:

```bat
toro doctor                    :: controlla Python, pacchetti e configurazione
toro doctor --mt5              :: come sopra, più connessione al terminale MT5
toro mt5 check                 :: in sola lettura: conto e simboli visibili in MT5
toro mt5 history               :: scarica lo storico prezzi (H4 e D1) da MT5
toro backtest                  :: prova la strategia sui prezzi scaricati
toro run                       :: esegue il motore in modalità prova: decide e registra, nessun ordine
toro journal                   :: mostra le ultime decisioni registrate
```

Due cose da sapere:

- `toro backtest` ha bisogno dello storico scaricato con `toro mt5 history`.
  Accetta anche `--symbol EURUSD`, `--start 2020-01-01` ed `--equity 10000`.
- `toro run --demo` è l'unico modo in cui il programma invia ordini, e funziona
  solo su un conto **demo**: su un conto reale si rifiuta. Con `--loop` resta
  in esecuzione e agisce a ogni nuova candela H4 chiusa.

## Tutti i comandi

| Comando | Cosa fa |
|---|---|
| `toro doctor [--mt5]` | Verifica che l'ambiente sia pronto |
| `toro run [--demo] [--loop]` | Prova il motore. Di default non invia ordini |
| `toro backtest` | Simula la strategia sui dati storici scaricati |
| `toro journal [--n 20]` | Ultime decisioni del motore |
| `toro risk-reset` | Riattiva il trading dopo un blocco da kill-switch (decisione umana, serve una motivazione scritta) |
| `toro mt5 check` | Controlla conto e simboli in MT5, senza inviare ordini |
| `toro mt5 history [--symbol EURUSD]` | Scarica le candele chiuse H4/D1 in `data/history/` |
| `toro repo check` | Controlla citazioni, prompt degli agenti, routing e schemi del repo |
| `toro version` | Mostra la versione |

### Knowledge graph

Il progetto raccoglie libri e paper gratuiti in un database consultabile
(DuckDB). Comandi principali:

| Comando | Cosa fa |
|---|---|
| `toro kg init` | Crea il database |
| `toro kg stats` | Numero di righe per tabella |
| `toro kg fetch` | Scarica i documenti della libreria in `corpus/` |
| `toro kg convert` | Converte i documenti in testo Markdown |
| `toro kg ingest` | Carica i testi nel database |
| `toro kg sources` | Documenti caricati, con numero di pagine e blocchi |
| `toro kg search "testo"` | Cerca nei documenti e mostra fonte e pagina |
| `toro kg viz` | Genera una pagina HTML interattiva con il grafo |

### Modelli di linguaggio

| Comando | Cosa fa |
|---|---|
| `toro models pull` | Scarica da Ollama i modelli indicati in `config/routing.yaml` |
| `toro llm status` | Provider configurati, chiavi presenti (mascherate), spesa del giorno |
| `toro llm set-key` | Salva una chiave API nel portachiavi del sistema operativo |
| `toro llm delete-key` | Rimuove una chiave salvata |
| `toro llm test` | Invia una richiesta di prova e mostra modello, token, costo e tempo |
| `toro llm free-models` | Elenca i modelli gratuiti di OpenRouter usati a rotazione dagli agenti |
| `toro agents list` | Agenti attivi e catena di modelli di ciascuno |
| `toro agents test` | Fa girare gli agenti su un dossier di prova (senza MT5, nessun ordine) |

`toro mcp` avvia il server MCP per Claude Code/OpenCode: serve a collegare
questi strumenti al progetto, non va lanciato a mano.

## La strategia

Si chiama `TSMOM_VT_v0`. In parole povere: per ogni mercato osserva i
rendimenti recenti su più orizzonti temporali (candele H4) e si posiziona
lungo la direzione del trend, con dimensione dell'operazione calcolata sulla
volatilità recente (volatility targeting) e stop basati sull'ATR. Le regole
da cui viene sono riassunte in [knowledge/RULES.md](knowledge/RULES.md).

Lo stato dichiarato è "ricerca": prima di usarla anche solo in paper trading
dovrebbe superare i controlli statistici V1–V12 descritti nel repo. Una parte
di questi controlli è già nel codice (`toro/validation/`), ma **non è ancora
collegata al report del backtest**.

## Stato del progetto

Cosa c'è già:

- motore deterministico (`toro run`): segnali, calcolo delle dimensioni,
  limiti di rischio, kill-switch e invio ordini su conto demo, testati con un
  MT5 simulato;
- backtester (`toro backtest`) collegato allo storico scaricato da MT5;
- controlli anti-errore sui dati e regole di decisione degli agenti scritte in
  codice (`toro/guards/`), con i relativi test;
- conoscenza bibliografica interrogabile (`toro kg ...`);
- agenti NEWS, DERIV e RISK collegati a `toro run` in modalità ombra, con prove
  da fonti gratuite (GDELT, Binance/Bybit, Deribit), AUDITOR e CAPO in codice;
  ogni dossier è salvato in `data/dossiers/`.

Cosa manca ancora:

- il collaudo su un terminale MT5 reale (finora i test usano un MT5 simulato);
- il collegamento delle guardie e dei gate statistici ai comandi `run` e
  `backtest` — i difetti noti e l'ordine dei lavori sono elencati in
  [docs/reviews/2026-12-12-guards-validation-review.md](docs/reviews/2026-12-12-guards-validation-review.md);
- la valutazione degli agenti in modalità ombra (servono settimane di dossier
  prima di decidere se applicare i loro verdetti) e gli altri 16 agenti.

La roadmap è in [PLAN.md](PLAN.md). Le scelte di architettura sono in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) e nelle ADR in `docs/adr/`.

## Dove si trova cosa

| Cartella o file | Contenuto |
|---|---|
| `toro/` | Il codice del programma e il comando `toro` |
| `agents/` | I prompt dei ruoli previsti (NEWS, RISK, AUDITOR, ...), uno per file |
| `config/` | Limiti di rischio, routing dei modelli, connessione MT5, registro strategie |
| `knowledge/RULES.md` | Regole di trading distillate dalla letteratura, con le fonti |
| `kg/` | Schema del database della conoscenza e manifesto dei documenti gratuiti |
| `schemas/` | Schemi JSON dei messaggi tra le parti |
| `docs/` | Documentazione tecnica, revisioni del codice e decisioni (ADR) |
| `tests/` | Test automatici |
| `scripts/check_repo.py` | Controllo di coerenza del repository |

## Sviluppo

```bat
install.bat -Dev
python -m pytest -q          :: tutti i test
toro repo check              :: stesso controllo via comando toro (citazioni, prompt, schemi)
```

## Avvertenza

Progetto di ricerca, non uno strumento pronto per soldi veri. Il trading
comporta il rischio di perdere il capitale investito; risultati passati o
simulati non garantiscono risultati futuri. Nulla qui è consulenza
finanziaria. Vedi anche [SECURITY.md](SECURITY.md) per le regole su chiavi e
dati personali.
