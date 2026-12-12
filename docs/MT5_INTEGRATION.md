# Integrazione con MetaTrader 5

MetaTrader 5 (MT5) è la piattaforma di esecuzione e di test di Toro Seduto. Tutto viene provato su MT5: prima in backtest, poi su conto **demo** (gratuito), solo alla fine su conto reale.

## 1. Come si collega

```mermaid
flowchart LR
  subgraph PY["Processo Python (Toro Seduto)"]
    ENG["Motore quant"]
    AG["Agenti LLM<br/>(nessun accesso a MT5)"]
    RG["Risk gate"]
    EXE["MT5 Adapter<br/>(unico con credenziali di trading)"]
    ING["Ingestione dati"]
  end
  subgraph TERM["Terminale MT5 (Windows)"]
    API["Python API<br/>pacchetto MetaTrader5"]
    CAL["Script MQL5<br/>export calendario"]
    ST["Strategy Tester<br/>EA MQL5"]
  end
  BRK["Server del broker<br/>(conto demo)"]
  ING -- "barre, tick, spread, specifiche simboli" --> API
  CAL -- "CSV eventi macro" --> ING
  EXE -- "order_check / order_send" --> API
  API <--> BRK
  ENG --> RG --> AG --> RG --> EXE
```

- **Pacchetto Python `MetaTrader5`** (gratuito, solo Windows): si collega al terminale aperto e fornisce dati storici, specifiche dei simboli, stato del conto e invio ordini (`initialize`, `copy_rates_range`, `copy_ticks_range`, `symbol_info`, `account_info`, `order_check`, `order_send`, `positions_get`, `history_deals_get`).
- **MT5 Adapter**: unico modulo che parla con il terminale per fare trading. Gli agenti LLM non lo vedono mai.
- **Password investor**: MT5 fornisce una password di sola lettura. I processi di monitoraggio e ingestione usano quella; solo l'adapter usa la password di trading.

## 2. Le quattro modalità di test

| Modalità | Dove | Cosa si testa | Agenti |
|---|---|---|---|
| **1. Ricerca** | Backtester Python su storico esportato da MT5 | Strategia, gate statistici V1–V12, costi reali del broker | No (L1: gli LLM non si backtestano sul passato) |
| **2. Parità** | Strategy Tester di MT5, modalità "Ogni tick basato su tick reali" | Che il motore, riscritto come Expert Advisor MQL5, produca gli stessi trade del backtester Python | No |
| **3. Demo in shadow** | Conto demo MT5, dati live | Sistema completo: motore + agenti in shadow mode | Sì, verdetti registrati non applicati |
| **4. Demo live, poi reale** | Conto demo, poi reale con capitale ridotto | Agenti che hanno superato la valutazione applicano i verdetti | Sì |

Perché due implementazioni del motore (Python e MQL5): se due codici indipendenti danno gli stessi trade sugli stessi dati, la probabilità di un bug nel backtest crolla. **Gate di parità:** ≥ 95% dei trade coincidenti (stessa barra, stesso lato), differenza di P&L totale < 5%.

Nota: il Python API **non** funziona dentro lo Strategy Tester. Per questo il test degli agenti avviene solo in avanti, su demo, coerente con la regola L1.

## 3. Dal segnale all'ordine MT5

Il motore produce un rischio in valuta; l'adapter lo converte in lotti con le specifiche del simbolo (`symbol_info`):

```
rischio_€      = equity × max_risk_pct_equity
distanza_stop  = |entry − stop| / trade_tick_size          (in tick)
lotti          = rischio_€ / (distanza_stop × trade_tick_value)
lotti          = floor(lotti / volume_step) × volume_step
se lotti < volume_min → nessun trade (mai arrotondare per eccesso il rischio)
```

Controlli prima dell'invio (in codice):
1. `order_check` deve passare (margine, volume, prezzi).
2. Distanza dello stop ≥ `trade_stops_level` del simbolo; nessuna modifica dentro `trade_freeze_level`.
3. Spread corrente ≤ `max_spread_multiple` × spread mediano dello stesso orario.
4. Margin level dopo l'ordine ≥ `min_margin_level_pct`.
5. `type_filling` tra quelli supportati dal simbolo (`symbol_info.filling_mode`), altrimenti l'ordine viene rifiutato.

Ogni ordine porta lo **stop loss lato server** (campo `sl`), il **magic number** della strategia (`edge_id` → magic in `config/broker.yaml`) e nel `comment` un ID breve del dossier, così ogni deal è riconducibile alla sua decisione.

## 4. Particolarità di MT5 da gestire

| Tema | Problema | Gestione |
|---|---|---|
| Orario del server | Le barre sono nell'orario del server del broker (spesso GMT+2/+3 con ora legale), non UTC | DATA_QA converte tutto in UTC; il calcolo delle H4 e dei daily usa la definizione del broker, documentata in `broker.yaml` |
| Volume | Per CFD e forex esiste solo il `tick_volume`, non il volume reale | MICRO usa spread e profondità del tick, non l'ADV; il modello d'impatto vale solo per le crypto con dati exchange |
| Spread variabile | Lo spread si allarga a rollover, notizie, weekend | Storico dello spread per ora del giorno; filtro sullo spread prima di ogni ordine |
| Swap | Costo overnight; tripla giornata (spesso il mercoledì) | Incluso nel modello di costi e nel controllo di QUANT/DERIV |
| Gap del weekend | Forex e indici chiudono il venerdì: lo stop può non essere eseguito al prezzo | RISK dimensiona per uno slittamento di 2× lo stop; opzione di ridurre prima della chiusura |
| Netting vs hedging | Il tipo di conto cambia la gestione delle posizioni | `broker.yaml` dichiara il tipo; l'adapter gestisce entrambi |
| Simboli del broker | Nomi diversi (`XAUUSD`, `XAUUSD.r`, `GOLD`) | Mappa `simbolo canonico → simbolo broker` in `broker.yaml` |
| Calendario economico | Le funzioni calendario MQL5 non funzionano nello Strategy Tester | Script MQL5 che esporta il calendario dal terminale live in CSV, ingerito nel knowledge graph con `recorded_at` |
| Riconnessioni | Il terminale si disconnette | Heartbeat; dopo `max_consecutive_api_errors` il kill-switch chiude e blocca |

## 5. Dati da MT5 (gratuiti con un conto demo)

| Dato | Funzione | Uso |
|---|---|---|
| Barre OHLC con spread e tick volume | `copy_rates_range` | Backtest, segnali |
| Tick (bid/ask) | `copy_ticks_range` | Costi reali, parità, MICRO |
| Specifiche del simbolo | `symbol_info` | Lotti, tick value, stops level, swap, sessioni |
| Conto e posizioni | `account_info`, `positions_get` | RISK, PORTFOLIO |
| Storico dei deal | `history_deals_get` | JOURNAL, slippage reale |
| Calendario economico | Script MQL5 → CSV | MACRO, knowledge graph |

## 6. Il motore: `toro run`
Un passaggio per ogni candela H4 chiusa (in `--loop` controlla ogni minuto):
1. Legge conto e posizioni (solo quelle con il magic number della strategia) e aggiorna lo stato di rischio (`data/state.json`): equity di inizio giorno e settimana, picco, perdite consecutive, stop recenti.
2. **Kill-switch**: perdita giornaliera, settimanale o drawdown oltre i limiti di `risk.yaml`, oppure troppi errori API → chiude tutto (in demo) e blocca. Il blocco giornaliero si toglie il giorno dopo; gli altri solo con `toro risk-reset`.
3. Per ogni simbolo dell'universo: scarica H4 e D1 chiusi, calcola i segnali di `TSMOM_VT_v0`.
   - Posizione aperta e strategia flat → **chiude**. Posizione aperta e strategia ancora dentro → **stringe lo stop** al livello della strategia (mai lo allarga, rispettando stops level e freeze level del broker).
   - Nessuna posizione e segnale di ingresso **su questa candela** → calcola i lotti (rischio 0,5% × moltiplicatori), `order_check`, controlli di `risk.yaml` (rischio per trade e totale, posizioni massime, trade al giorno, cooldown dopo uno stop, metà size dopo 3 perdite, spread, margin level) e, in demo, invia l'ordine con lo stop.
   - Nessun ingresso in ritardo: se il bot era spento quando è nato il segnale, quel trade si salta.
4. Ogni decisione finisce nel journal (`data/journal/AAAA-MM.jsonl`), comprese quelle bloccate e il motivo.

Gli stop della strategia sono calcolati sul prezzo di chiusura della candela di segnale; l'ordine viene eseguito al prezzo di mercato subito dopo. Il backtest deve usare la stessa convenzione (esecuzione a t+1).

## 7. Scelte aperte
- **Broker e conto demo**: le specifiche (spread, commissioni, swap, simboli disponibili) dipendono dal broker. Il backtest va fatto con i costi dello stesso broker su cui si andrà live.
- **Universo**: dipende dai simboli offerti dal broker (vedi `config/strategy.yaml`).
