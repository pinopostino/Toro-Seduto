# ADR-0001 · Un motore, due broker

Stato: Proposta · 12 dicembre 2026 · Commit di riferimento: `abb793d` · Difetti collegati: D2, D3 della [revisione](../reviews/2026-12-12-architecture-review.md)

## Contesto

Oggi esistono due percorsi che dovrebbero dare gli stessi trade e non possono:

- **Live.** `toro/run.py` ricalcola `tsmom_vt_signals`, guarda l'ultima riga, passa da `toro/risk/gate.py` e invia l'ordine.
- **Ricerca.** `toro/backtest/engine.py` calcola `tsmom_vt_signals` una volta, un simbolo alla volta, e applica una sua copia del governor e del kill-switch (`engine.py:136-153`, `568-575`, `661-698`).

I due leggono chiavi diverse di `risk.yaml`: 12 il live, 5 il backtester (script `e8`). Limiti come `max_positions`, lo spread massimo o il kill-switch settimanale esistono solo nel live.

In entrambi la strategia simula una propria posizione e non riceve quella vera (`toro/quant/signals.py:130-134`, `196-201`). Un ingresso bloccato non viene riproposto: la strategia resta "in posizione" senza posizione (script `e8`: `blocked`, poi `hold` per le barre seguenti). Nel backtester lo stesso meccanismo fa eseguire 43 segnali su 68 con 10.000 di capitale su BTC, senza contarne lo scarto (script `e2`).

Il piano prevede in più un secondo motore in MQL5 per il test di parità (`PLAN.md:67`).

## Opzioni

**A. Lasciare com'è.**
- Pro: nessun lavoro in più; i due percorsi sono già testati separatamente.
- Contro: il backtest non può prevedere il live; la parità fallirà per ragioni che non sono errori; i limiti di portafoglio non sono verificabili sul passato.

**B. Due motori indipendenti, Python e MQL5** (il piano attuale).
- Pro: due implementazioni che concordano riducono il rischio di errori nel backtest.
- Contro: il doppio del codice, in due linguaggi; i problemi dell'opzione A restano tutti.

**C. Un solo ciclo di decisione e un solo codice di rischio, dietro un'interfaccia `Broker`.**
- Pro: backtest e live eseguono lo stesso codice; la posizione viene sempre dal broker; i limiti di portafoglio valgono anche nel backtest.
- Contro: il backtester va rifattorizzato; il ciclo barra per barra è più lento del calcolo su tutta la serie.

## Decisione proposta

Opzione C, in due passi. Il primo dà la maggior parte del beneficio e costa poco.

### Passo 1 · Un solo codice di rischio, un solo capitale

- Il backtester chiama `check_entry`, `kill_switch` e `governor_multiplier` di `toro/risk/gate.py`. Le copie interne a `engine.py` spariscono.
- Il backtest gira su tutti i simboli insieme, barra per barra, con un capitale solo. `max_positions`, `max_open_risk_pct` e il limite di trade al giorno diventano veri anche sul passato.
- Ogni segnale non eseguito è contato con il suo motivo (`min_lot`, `gate:<chiave>`, `cooldown`) e riportato accanto al numero di trade.

### Passo 2 · Un solo ciclo, la posizione dal broker

**Interfaccia** (`toro/broker/protocol.py`):

```python
class Broker(Protocol):
    def now(self) -> datetime: ...
    def closed_bars(self, symbol: str, timeframe: str, n: int) -> pd.DataFrame: ...   # mai la barra aperta
    def symbol_spec(self, symbol: str) -> dict: ...
    def account(self) -> dict: ...                                   # equity, margine, valuta, demo o reale
    def positions(self, magic: int) -> list[dict]: ...               # la verità sulle posizioni
    def open(self, intent: dict) -> dict: ...                        # sempre con stop sul server
    def modify_stop(self, ticket: int, stop: float) -> str: ...
    def close(self, ticket: int, reason: str) -> dict: ...
```

`MT5Client` più `ExecutionAdapter` sono già, di fatto, l'implementazione live. `tests/fake_mt5.py` è già il finto per i test. Manca solo `SimBroker`, che contiene ciò che oggi è dentro `engine.py`: fill, spread, swap, gap.

**Motore in due funzioni pure:**

- `entry_signal(barre) -> Intent | None`. Non ha stato: voto, regime e breakout dipendono solo da una finestra di barre.
- `manage(posizione, barre) -> Hold | MoveStop(livello) | Close(motivo)`. Riceve la posizione vera.

**Lo stato della strategia sta nella posizione, non in una simulazione.**

| Serve | Da dove |
|---|---|
| Lato, lotti, prezzo d'ingresso | posizione del broker |
| Stop attivo | `sl` della posizione (lo stop non si allenta mai, quindi è già il massimo fra iniziale e a inseguimento) |
| Estremo dall'ingresso | massimo o minimo delle barre dall'orario di apertura della posizione |
| Barre trascorse, per l'uscita a tempo | barre dall'orario di apertura |
| Inversione del voto | barre |

Una decisione resta aperta e va presa con i dati: se un ingresso bloccato debba essere riproposto alla barra successiva o saltato come oggi. Con il passo 1 la differenza diventa misurabile. Entrambe le varianti contano come tentativi.

## Conseguenze

- `tsmom_vt_signals` resta come strumento di ricerca e riferimento per i test; dopo il passo 2 non è più la fonte delle decisioni.
- L'Expert Advisor MQL5 esce dal piano. Lo sostituisce la parità per replay (ADR-0004).
- Il backtest di 9 simboli su 7 anni fa circa 140.000 passi: accettabile.
- `toro/risk/gate.py` diventa il file più importante del repo e va protetto di conseguenza (D10 della revisione).

## Come si verifica

- Passo 1: lo script `e8` riporta lo stesso insieme di chiavi di `risk.yaml` per live e backtest. Lo script `e2` a 10.000 riporta 25 segnali scartati per `min_lot`.
- Passo 2, regressione: con un `SimBroker` che accetta tutto, gli 11 test di `tests/test_backtest_engine.py` passano senza cambiare le attese.
- Passo 2, proprietà: con un broker finto che rifiuta l'ingresso, il ciclo non riporta mai una posizione che il broker non ha.
