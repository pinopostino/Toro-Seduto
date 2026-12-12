# Revisione di architettura — 12 dicembre 2026

Commit esaminato: `abb793d`. Durante la revisione `main` è avanzato due volte (da `4c09be2` a `2db0aef`, poi ad `abb793d`): ogni volta ho riletto il codice nuovo e rifatto le misure. Tutto ciò che segue vale per `abb793d`.

Come leggere questo documento:

- **VERIFICATO** = l'ho letto nel codice (cito `file:riga`) o l'ho eseguito (cito il comando o lo script).
- **IPOTESI** = da confermare; accanto c'è il test che la conferma o la smentisce.
- Gli script che riproducono i numeri sono in [`2026-12-12-evidence/`](2026-12-12-evidence/README.md) (`e1` … `e8`). Non scrivono nulla nel repo.
- Le decisioni proposte sono nelle ADR [0001](../adr/0001-un-motore-due-broker.md), [0002](../adr/0002-orologio-del-server.md), [0003](../adr/0003-esecuzione-run-once.md), [0004](../adr/0004-prova-del-vantaggio.md), [0005](../adr/0005-agenti-congelati.md).

Controlli di base su `abb793d`: `python -m pytest -q` → 75 test superati; `python scripts/check_repo.py` → `OK: 19 agents, 93 library tags`.

---

## 1. Verdetto

1. **Stato reale.** Il percorso dal dato all'ordine ora esiste: download dello storico, segnali, risk gate, adapter degli ordini, runner, journal (`toro/mt5/`, `toro/risk/`, `toro/run.py`). È provato solo contro un finto MetaTrader (`tests/fake_mt5.py`); su un terminale vero non è mai stato eseguito, come dice anche `README.md:143`.
2. Le parti scritte oggi sono solide nei punti in cui di solito si sbaglia: barra in formazione scartata (`toro/mt5/client.py:103`), cambio d'ora del server (`toro/mt5/timeconv.py:23-26`), blocco sui conti non demo (`toro/run.py:71-72`), stop sempre sul server. Il fix del look-ahead (`8408077`) è corretto: 0 barre H4 su 3.594 usano una D1 ancora aperta, contro 2.400 su 3.599 prima (script `e6`). Il runner vede gli stessi segnali del backtester su 3.000 barre reali consecutive (script `e7`).
3. **Il rischio più grande non è tecnico: è la prova del vantaggio.** Il gate V4 chiede t ≥ 3. Con uno Sharpe vero di 1,0 servono 9 anni di dati; con 0,5 ne servono 36. Sui due asset più favorevoli dell'universo (BTC, ETH), in-sample e senza swap, il backtester dà t fra 2,0 e 2,7 in 7 anni.
4. Quindi i gate, così come sono scritti, o non passano mai o passano a forza di tentativi. Il registro che dovrebbe contare i tentativi è un file locale escluso da git (`.gitignore:16`, `toro/backtest/engine.py:42`).
5. Il conto demo non può dimostrare il vantaggio: in 90 giorni la probabilità di chiudere in perdita **avendo** un vantaggio vero è fra il 31% e il 40%. Il demo può dimostrare solo che il codice live fa gli stessi trade del backtest.
6. **Secondo rischio:** backtest e live applicano limiti di rischio diversi, con codice diverso. Il gate live legge 12 chiavi di `risk.yaml`, il backtester 5, e 16 non le legge nessuno (script `e8`). Il backtest non può prevedere ciò che il live farà.
7. **Terzo:** con 10.000 di capitale, che è il default di `toro backtest`, BTCUSD non può aprire nemmeno il lotto minimo ai prezzi di fine 2024. Il backtester esegue 43 segnali su 68 e non dice di averne scartati 25.
8. Lo swap che `toro mt5 history` salva e che `toro backtest` usa ha unità diverse da quelle che il backtester si aspetta. Il report che ne esce dichiara "swap del broker" ed è sbagliato in silenzio.
9. C'è un difetto di sicurezza dimostrato nel server MCP: `kg_query` legge qualsiasi file locale, `.env` compreso. La patch è in §3 ed è stata provata.
10. **Prossima mossa (lunedì):** conto demo da 100.000; `toro mt5 check`, `toro mt5 history`, `toro run` senza ordini per qualche barra; poi un comando `toro exec smoke --demo` che apre, sposta lo stop e chiude il lotto minimo, per collaudare l'adapter in due minuti senza aspettare uno dei circa 90 segnali l'anno. Gli agenti restano fermi.

---

## 2. Pipeline reale e pipeline documentata

Questo è ciò che il codice fa su `abb793d`. I nodi tratteggiati sono dichiarati nei documenti ma non esistono.

```mermaid
flowchart LR
  subgraph LIVE["Live: toro run"]
    MT5["Terminale MT5"] --> CLI["client.rates<br/>barre chiuse, in UTC"]
    CLI --> SIG["tsmom_vt_signals<br/>simula una propria posizione"]
    SIG --> RUN["run_once<br/>agisce sull'ultima riga"]
    RUN --> GATE["risk/gate.py<br/>12 chiavi di risk.yaml"]
    GATE --> ADP["mt5/adapter.py<br/>order_check, order_send"]
    ADP --> MT5
    RUN --> ST["data/state.json"]
    RUN --> JR["data/journal"]
  end
  subgraph RICERCA["Ricerca: toro backtest"]
    HIS["mt5/history.py<br/>parquet e specs.json"] --> BTR["research/backtest_run.py<br/>un simbolo alla volta"]
    BTR --> ENG["backtest/engine.py<br/>governor e kill-switch propri<br/>5 chiavi di risk.yaml"]
    ENG --> TL["data/trial_log.jsonl<br/>locale, escluso da git"]
  end
  subgraph STRUMENTI["Strumenti"]
    PDF["PDF e paper"] --> KGQ["Quant KG"] --> MCP["Server MCP"]
    PR["19 prompt"] --> LINT["checks/repo.py<br/>solo lint"]
  end
  subgraph MANCA["Dichiarato, non esiste"]
    PORT["Backtest di portafoglio"]:::m
    SAME["Stesso codice di rischio<br/>per backtest e live"]:::m
    MKG["Market KG<br/>tabelle vuote"]:::m
    AG["Runtime degli agenti"]:::m
  end
  MT5 --> HIS
  SIG --> ENG
  classDef m stroke-dasharray: 5 5
```

| Cosa dicono i documenti | Cosa fa il codice | Stato |
|---|---|---|
| "Doppia serratura: `risk.yaml` controllato prima e dopo gli agenti" (`README.md:28`) | Un gate prima dell'ordine esiste (`toro/risk/gate.py:39-65`) e legge 12 chiavi su 28. Il backtester ha un'implementazione sua, separata, che ne legge 5 (`toro/backtest/engine.py:136-153`). 16 chiavi non le legge nessuno (script `e8`) | VERIFICATO |
| "Volatility targeting … Kelly frazionario" (`README.md:139`) | `vol_target_scale` è definita (`toro/quant/sizing.py:84`) e mai chiamata; Kelly non esiste. Il sizing è rischio fisso su stop ATR | VERIFICATO |
| `config/strategy.yaml` è il registro delle strategie | 5 campi su 7 che definiscono la strategia non raggiungono il codice (script `e4`). I valori veri sono in `toro/quant/signals.py:23-33`; il runner passa solo `lookbacks_days` (`toro/run.py:48-50`) | VERIFICATO |
| Report del backtest: "swap e commissioni del broker" (`toro/research/backtest_run.py:84`) | Lo swap passa dal broker al backtester senza conversione di unità (D5) | VERIFICATO |
| "Trial log obbligatorio" (`SECURITY.md:16`, regola V1) | Scritto in `data/`, escluso da git: non condiviso né verificabile | VERIFICATO |
| "L'holdout si usa una volta" (`config/strategy.yaml:33`) | Escluso di default (`backtest_run.py:60-61`), ed è un passo avanti. Ma `--include-holdout` si può ripetere quanto si vuole e lascia traccia solo nel file locale | VERIFICATO |
| "PR con almeno 1 review" (`CONTRIBUTING.md:6`) | PR #3 unita in 106 secondi senza review. I commit `e337ef8` e `abb793d`, che contengono il codice che invia ordini, sono arrivati su `main` senza PR | VERIFICATO |
| Market KG, ingestione notizie, memoria episodica | `kg/schema.sql` crea le tabelle; nessun codice ci scrive | VERIFICATO |
| 19 agenti, 3 attivi nell'MVP | Nessun runtime: i prompt sono letti solo dal lint | VERIFICATO |

---

## 3. Difetti

Ordinati per gravità. "Bloccante" significa: ferma il primo trade in demo o rende non valida la prova del vantaggio.

### D1 · Bloccante · La prova del vantaggio, così com'è scritta, non è raggiungibile né misurabile

**Prova.**

- Potenza (script `e3`; t = Sharpe × √anni):

  | Sharpe vero | Anni per t ≥ 3 (V4) | t su un holdout di 2 anni | P(perdita in 90 giorni di demo) |
  |---|---|---|---|
  | 0,5 | 36 | 0,71 | 40% |
  | 0,7 | 18 | 0,99 | 36% |
  | 1,0 | 9 | 1,41 | 31% |
  | 1,5 | 4 | 2,12 | 23% |

- Misura sul codice (script `e2`; BTC ed ETH H4 2018–2024, parametri di default, 5 punti base di spread, senza swap): 68 e 69 trade in 7 anni, cioè circa **10 trade l'anno per simbolo**; t sui multipli di R 1,99 e 1,93; Sharpe 1,04 e 0,81; insieme t = 2,66. Sono i due asset con i trend più forti del periodo, scelti col senno di poi: per gli altri sette il valore atteso è più basso (IPOTESI; test: `toro backtest` sullo storico del broker).
- Nove simboli a 10 trade l'anno fanno circa 90 trade l'anno, non i 100–200 di `PLAN.md:47`.
- L'holdout dal 2025 (`config/strategy.yaml:33`) dà al massimo t ≈ 1,4: non può né confermare né smentire.
- Il backtest è a simbolo singolo, ognuno con il suo capitale (`toro/research/backtest_run.py:55-69`; il report lo dichiara alla riga 85). Non produce le metriche di portafoglio a cui V2, V3 e V10 andrebbero applicate.
- Il trial log è locale (`.gitignore:16`, `engine.py:42`), ha una riga per simbolo e per esecuzione, e non registra né l'hash dei dati né la versione del codice (`engine.py:239-253`). Il numero di configurazioni provate, che serve a V1 e V2, non si può ricostruire.
- L'esclusione dell'holdout è un default, non un vincolo: `--include-holdout` chiede una conferma e poi procede ogni volta (`toro/cli.py:145-153`).

**Impatto.** Il progetto si ferma al gate, oppure il gate viene superato a forza di varianti. In entrambi i casi la fase "agenti in shadow" poggia su una strategia non dimostrata.

**Correzione.** [ADR-0004](../adr/0004-prova-del-vantaggio.md): la letteratura è il prior; il backtest deve dimostrare che l'implementazione, dopo i costi del broker, non è peggiore della strategia canonica che cita; il demo dimostra la parità, non il vantaggio; trial log versionato in git; holdout sbloccabile una volta sola; backtest di portafoglio.

**Test.** `python docs/reviews/2026-12-12-evidence/e3_baseline_and_power.py` riproduce la tabella. Per l'holdout: un secondo `toro backtest --include-holdout` deve fallire.

### D2 · Bloccante · Con il capitale di default il lotto minimo scarta i segnali in silenzio

**Prova** (script `e2`; contratto ipotetico 1 lotto = 1 BTC, lotto minimo 0,01):

- A fine 2024 la perdita allo stop del lotto minimo è 97 USD: servono 19.450 USD per un long e 38.900 per uno short, che è dimensionato a metà. `risk_to_lots` a 10.000 restituisce `0.0`.
- `toro backtest` parte con 10.000 se non si indica altro (`toro/cli.py:142`).
- Su 7 anni il backtester a 10.000 esegue 43 segnali su 68: nessuno nel 2021, 3 nel 2022. A 100.000 li esegue tutti.
- Il risultato ne esce distorto: R medio +0,60 a 10.000 contro +0,41 a 100.000, perché cadono i trade dei periodi a prezzo alto.
- Il backtester non registra i segnali scartati: il ramo `if lots > 0` non ha alternativa (`engine.py:603`). Il runner live invece lo registra (`toro/run.py:153-156`).

L'aritmetica è VERIFICATA con il codice del repo. Le specifiche del contratto sono un'IPOTESI: per XAUUSD con lotto da 100 once il problema è probabilmente lo stesso. Test: applicare la stessa formula a `data/history/specs.json` dopo `toro mt5 history`.

**Impatto.** In demo, su alcuni simboli il primo trade non arriva mai. In ricerca, il primo `toro backtest` che qualcuno lancerà misura una strategia diversa da quella dichiarata e mostra un R medio gonfiato.

**Correzione.**

1. Aprire il conto demo con 100.000 (è gratuito) e alzare a 100.000 il default di `toro backtest`.
2. Aggiungere a `toro mt5 check`, per ogni simbolo, "capitale minimo per il lotto minimo, long e short".
3. Nel backtester contare i segnali scartati, con il motivo, e riportarli nel report accanto al numero di trade.

**Test.** Un test del backtester con capitale insufficiente che si aspetta `metrics["skipped_signals"]["min_lot"] > 0`. Lo script `e2` a 10.000 deve riportare 25 segnali scartati.

### D3 · Alto · Backtest e live applicano limiti diversi, con codice diverso; un ingresso bloccato non viene riproposto

**Prova.**

- Due implementazioni separate dei limiti: `toro/risk/gate.py` per il live e funzioni interne al backtester (`engine.py:136-153`, `568-575`, `661-698`). Script `e8`: il live legge 12 chiavi di `risk.yaml`, il backtester 5. Solo nel live: `max_positions`, `max_open_risk_pct`, `max_spread_multiple`, `min_margin_level_pct`, `weekly_loss_pct`, `cooldown_after_3_losses_hours`, `max_consecutive_api_errors`.
- La strategia simula una propria posizione e non riceve quella vera (`toro/quant/signals.py:130-134`, `196-201`). Il runner entra solo sulla barra in cui la simulazione apre (`toro/run.py:141`). Script `e8`: un ingresso bloccato dal gate alla barra 1 produce `hold` alle barre 2, 3 e 4, con la strategia "long" e nessuna posizione sul broker.
- Nel backtester è lo stesso meccanismo a far perdere i 25 segnali del D2 (`engine.py:572`).

Non riproporre un ingresso è una scelta dichiarata (`toro/run.py:8`) e difendibile: evita ingressi in ritardo. Il difetto è che le cause di blocco del live (spread, posizioni massime, tre trade al giorno fra tutti i simboli, ordine rifiutato, PC spento) non esistono nel backtest a simbolo singolo, e nessuno dei due conta ciò che ha perso.

**Impatto.** Il live farà meno trade del backtest, e trade diversi, senza che la differenza sia misurabile. Il test di parità fallirà per ragioni che non sono errori.

**Correzione.** [ADR-0001](../adr/0001-un-motore-due-broker.md), in due passi. Primo, poco costoso: il backtester chiama `check_entry` e `kill_switch` di `toro/risk/gate.py` invece delle sue copie, e gira su tutti i simboli insieme con un capitale solo. Secondo: un solo ciclo di decisione per backtest e live, con la posizione letta sempre dal broker.

**Test.** Lo script `e8` deve riportare lo stesso insieme di chiavi per live e backtest. Un test che blocca un ingresso nel backtester e si aspetta di trovarlo fra i segnali scartati.

### D4 · Alto · `kg_query` del server MCP legge e scrive file locali

**Prova** (script `e1`, su un database temporaneo e un file finto): il controllo è un prefisso sul testo (`toro/mcp_server.py:58`).

```
ALLOWED  read an arbitrary local file -> [{'content': 'MT5_PASSWORD=not-a-real-password\n'}]
ALLOWED  list a directory
ALLOWED  second statement writes a file      (file creato: True)
```

**Impatto.** `SECURITY.md:13` dichiara "query SQL limitate a SELECT". In realtà una query può leggere `.env`, che ora contiene la password di trading usata da `toro run --demo`. La catena d'attacco è concreta: `search_chunks` restituisce testo di PDF scaricati, cioè non fidato; un'istruzione nascosta lì può spingere il client a chiamare `kg_query("SELECT content FROM read_text('.env')")`. Viola la regola S4. Oggi la password è di un conto demo; con un conto reale diventa critico.

**Correzione proposta** (provata su una copia: i 4 test di `tests/test_mcp_kg.py` restano verdi; `SELECT`, `WITH`, `DESCRIBE`, `SHOW` e `search_chunks` funzionano; lettura e scrittura di file falliscono):

```diff
--- a/toro/mcp_server.py
+++ b/toro/mcp_server.py
@@ -21,7 +21,12 @@
 
     if not KG_DB.exists():
         raise RuntimeError("knowledge graph not created: run `toro kg init`")
-    return duckdb.connect(str(KG_DB), read_only=read_only)
+    con = duckdb.connect(str(KG_DB), read_only=read_only)
+    # No file, network or extension access from SQL, and no way to switch it back on:
+    # read_text('.env'), COPY ... TO, ATTACH, INSTALL/LOAD all fail from here on.
+    con.execute("SET enable_external_access = false")
+    con.execute("SET lock_configuration = true")
+    return con
 
 
 def _rows(sql: str, params: list | None = None) -> list[dict]:
@@ -55,8 +60,11 @@
     """Run a read-only SQL query (DuckDB) on the knowledge graph. Max 200 rows.
     Tables: q_source, q_chunk, q_node, q_edge, q_citation, q_review, q_benchmark (quant KG);
     source, evidence, entity, relation, event, episode, lesson (market KG)."""
-    if not sql.lstrip().lower().startswith(("select", "with", "describe", "show")):
-        raise ValueError("only SELECT / WITH / DESCRIBE / SHOW queries are allowed")
+    import duckdb
+
+    statements = duckdb.extract_statements(sql)
+    if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
+        raise ValueError("exactly one SELECT / WITH / DESCRIBE / SHOW statement is allowed")
     return _rows(sql)
```

**Test da aggiungere.** In `tests/test_mcp_kg.py`: `kg_query("SELECT content FROM read_text(...)")` e `kg_query("SELECT 1; COPY (SELECT 1) TO ...")` devono sollevare un'eccezione, e il file non deve esistere.

### D5 · Alto · Lo swap arriva al backtester con l'unità sbagliata

**Prova.** La catena è tutta nel codice:

1. `MT5Client.spec` copia `symbol_info().swap_long` così com'è (`toro/mt5/client.py:83-84`).
2. `toro mt5 history` salva quella specifica in `data/history/specs.json` (`toro/mt5/history.py:19-22`).
3. `toro backtest` la passa al backtester (`toro/research/backtest_run.py:62-63`).
4. Il backtester la tratta come valuta del conto per lotto per notte e la moltiplica per i lotti (`engine.py:357-358`, `499-501`).

Script `e8`: la specifica non contiene `swap_mode`. In MT5 l'unità di `swap_long` dipende da `swap_mode`: punti, valuta, oppure percentuale annua (documentazione MetaQuotes; da confermare sul broker scelto leggendo `symbol_info().swap_mode`).

**Impatto.** Il report dichiara "swap e commissioni del broker" (`backtest_run.py:84`) con un costo sbagliato e nessun errore. Se il broker usa i punti, su un contratto dove un punto per lotto vale 0,01 USD l'errore è di 100 volte. Se usa la percentuale annua, una costante in valuta non può seguire un prezzo che nel periodo è passato da 3.000 a 100.000. Quanto pesi lo swap sul risultato resta un'IPOTESI: con un finanziamento ipotetico del 20% annuo sul nozionale il costo sarebbe 0,06 R per trade, cioè il 15% del R medio su BTC e il 16% su ETH (script `e2`).

**Correzione.** `MT5Client.spec` esporta `swap_mode`. Il backtester riceve lo swap come funzione `(lato, lotti, prezzo, giorni) -> valuta`, costruita in base a `swap_mode`, e rifiuta di partire se `swap_mode` manca.

**Test.** Tre casi unitari (punti, valuta, percentuale) con valore atteso calcolato a mano. In demo: tenere il lotto minimo per una notte e confrontare lo swap del deal (`history_deals_get`) con quello calcolato.

### D6 · Medio · Punti deboli operativi del runner

Il runner è scritto bene nei casi principali: riparte dalla posizione vera del broker, non duplica un ordine sulla stessa barra, mette sempre lo stop sul server. Restano sei punti, tutti VERIFICATI per lettura.

| Punto | Prova | Conseguenza | Test |
|---|---|---|---|
| Nessun blocco contro due esecuzioni insieme | `grep -n -i lock toro/run.py toro/risk/state.py` non trova nulla | Due processi avviati insieme (un `--loop` dimenticato e un'attività pianificata) leggono entrambi "nessuna posizione" e su un conto hedging aprono due posizioni | Due chiamate concorrenti a `run_once`: la seconda deve uscire subito |
| Lo stato si salva solo a fine passaggio | `toro/run.py:197`. Un'eccezione non prevista a metà (per esempio `symbol_info` che torna `None` durante una disconnessione: `client.py:74-75`, non coperta da `run.py:109`) interrompe il passaggio | Si perdono i contatori del governor; in `--loop` l'errore viene registrato e ripetuto ogni minuto (`run.py:208-209`), e i simboli successivi a quello che fallisce non vengono mai elaborati | Finto MT5 che fallisce sul secondo simbolo: il primo deve risultare elaborato e salvato |
| `state.json` scritto senza passaggio atomico | `toro/risk/state.py:43` | Un'interruzione durante la scrittura lascia un file illeggibile e il runner non riparte. Cancellare il file azzera il kill-switch e il picco dell'equity | Scrittura su file temporaneo e `os.replace`; test con file troncato |
| Ingresso fino a una barra in ritardo | `toro/run.py:113-116`, `141`: si agisce sull'ultima barra chiusa, senza guardare da quanto è chiusa | Se il PC si accende 3 ore dopo la chiusura, l'ordine parte lo stesso; il backtest assume l'apertura della barra successiva | Finto MT5 con barra chiusa da 3 ore: nessun ingresso |
| Tre `order_send` falliti chiudono tutto | `toro/risk/gate.py:28-29`, `toro/run.py:92-97`, `191` | Tre rifiuti di fila (mercato chiuso, stop troppo vicino) non sono un guasto dell'API, eppure chiudono a mercato tutte le posizioni e richiedono `toro risk-reset` | Tre rifiuti: nessun nuovo ingresso, nessuna chiusura |
| I cooldown partono da quando il deal viene *visto* | `toro/risk/gate.py:81`, `83`; il parametro `server_to_utc` alla riga 69 non è usato | Dopo due giorni di PC spento, uno stop vecchio fa partire un cooldown nuovo di 12 ore | Deal di 3 giorni prima: nessun cooldown attivo |

**Correzione.** [ADR-0003](../adr/0003-esecuzione-run-once.md).

### D7 · Medio · Metà della configurazione è prosa

**Prova.** Script `e4`:

```
edit initial_stop, trailing, entry_trigger, regime_filter, timeframe -> behaviour changes: False
edit time_stop_bars, lookbacks_days                               -> behaviour changes: True
```

Script `e8`, chiavi di `risk.yaml` che nessuno legge: `kelly_fraction_cap`, `max_leverage`, `min_reward_risk` (la strategia non ha un target: il limite non si può nemmeno calcolare), `target_vol_annual`, `max_gross_exposure`, `max_cluster_exposure`, `weekend_gap_slip_multiple`, `reduce_before_weekend`, `max_swap_cost_vs_edge`, `human_approval_above_pct`, `first_live_trade_per_edge`, `max_equity_per_broker_pct`, `mode`, `base_ccy`, `lot_rounding`, `require_order_check`.

**Impatto.** Chi modifica lo stop nello YAML crede di aver cambiato la strategia. Chi legge `max_cluster_exposure` crede che le crypto siano limitate come un solo gruppo.

**Correzione.** Lo YAML contiene numeri (`initial_stop_atr: 2.5`) letti da un modello pydantic che rifiuta chiavi sconosciute. Ogni chiave di `risk.yaml` o è applicata e ha un test, o viene cancellata.

**Test.** `e4` stampa `True` in entrambe le righe; `e8` stampa una lista vuota alla voce "read by nobody".

### D8 · Medio · Il sizing produce l'1,6% di volatilità annua per simbolo, non il 20% dichiarato

**Prova** (script `e2`): con lo 0,5% di rischio e lo stop a 2,5 ATR il backtester misura una volatilità annua dell'1,6% su BTC e dell'1,7% su ETH; i due insieme sullo stesso conto fanno il 3,2%, con un rendimento del 3,3% l'anno. Il drawdown massimo per simbolo è 2,1% e 2,3%. `risk.yaml:12` dichiara `target_vol_annual: 0.20`.

**Impatto.** Non è un problema di sicurezza. Il kill-switch giornaliero al 2% e il drawdown massimo al 15% sono fuori portata, quindi in demo il loro codice non verrà mai esercitato, e il gate V10 passa in modo banale. Lo Sharpe non dipende dalla scala: la prova del vantaggio non cambia.

**Correzione.** Decidere quale dei due numeri comanda. Per il demo raccomando lo 0,5% per trade: cancellare `target_vol_annual` e provare il kill-switch con un test dedicato.

**Test.** Il kill-switch va provato almeno una volta sul terminale vero: abbassare temporaneamente `daily_loss_pct` in un conto demo dedicato e verificare che le posizioni vengano chiuse.

### D9 · Medio · Ipotesi su MT5 non ancora provate sul terminale

| Punto | Fondamento | Test |
|---|---|---|
| Il server segue l'ora di New York più 7 ore | È il default (`toro/mt5/client.py:34`, `config/broker.yaml:15`). Lo verifica solo `toro mt5 check`, con un avviso a schermo (`toro/mt5/check.py:105`); il runner e il download non lo verificano | [ADR-0002](../adr/0002-orologio-del-server.md): il runner si ferma se l'offset misurato differisce da quello atteso |
| L'offset si stima da un tick vecchio fino a 6 ore | `toro/mt5/check.py:79-80`: l'errore è pari all'età del tick | Stimare dal tick più recente fra tutti i simboli e arrotondare alla mezz'ora |
| Tutti i simboli hanno 6 barre H4 al giorno | `toro/quant/signals.py:25`, `toro/run.py:50`. Se un indice ha una sessione più corta, "20 giorni" non sono 120 barre | `toro mt5 check` riporta le barre H4 per giorno di ogni simbolo |
| La D1 del broker coincide con le H4 raggruppate per giorno | Non verificato da nessuna parte | Confronto per simbolo sugli ultimi 500 giorni |
| `tick_value` di oggi vale per tutto lo storico | `engine.py:413`; conto in EUR e simboli quotati in USD o JPY (`config/broker.yaml:6`) | Riportare il risultato in multipli di R; segnalare nel report che i costi per lotto sono approssimati |
| Lo spread nella barra è quello pagato | `toro/run.py:159` e `engine.py:511` usano il campo `spread` della barra | Confronto con lo spread dei tick su una settimana |

### D10 · Medio · Le regole di revisione non sono applicate

**Prova.**

- `gh pr view 3 --json createdAt,mergedAt,reviews,additions` → 1.250 righe, unite 106 secondi dopo l'apertura, `"reviews": []`.
- `gh api repos/pinopostino/Toro-Seduto/commits/e337ef8/pulls --jq length` → `0`, e lo stesso per `abb793d`: 1.224 righe, con il codice che invia ordini, arrivate su `main` senza PR.
- `gh api repos/pinopostino/Toro-Seduto/branches/main --jq .protected` → `false`.

**Impatto.** `SECURITY.md:21` chiede due approvazioni per toccare `risk.yaml`; il codice che *applica* `risk.yaml` è entrato senza nessuna. I difetti D2, D3 e D5 sono di quelli che una lettura trova.

**Correzione.** Protezione di `main`: PR obbligatoria, una review, CI verde. Per `toro/run.py`, `toro/risk/`, `toro/mt5/adapter.py` e `toro/backtest/` la review deve essere di qualcuno diverso dall'autore, persona o assistente che sia.

**Test.** `gh api … .protected` → `true`.

### D11 · Basso

- **Uscita a tempo che rientra subito.** Su BTC 19 uscite su 68 sono per `time_stop`, e in 7 casi il motore rientra nella stessa direzione entro 5 giorni; su ETH 9 su 17 (script `e2`). Si pagano due volte i costi per restare nella stessa posizione. Toglierla è una variante da registrare nel trial log, non una correzione gratuita.
- **Giorno dello swap triplo.** `engine.py:500` applica il triplo quando la *nuova* data è il giorno indicato. IPOTESI: MT5 lo addebita al rollover che *chiude* quel giorno. Test: lo stesso del D5 in demo, a cavallo di mercoledì.
- **Universo scelto col senno di poi.** BTC, ETH e NAS100 sono in `config/strategy.yaml:4` perché oggi sappiamo che hanno avuto grandi trend. Il report deve mostrare il risultato per classe di asset e senza crypto.
- **`.mcp.json` punta a `.venv/Scripts/python.exe`:** su macOS e Linux il server non parte (errore `ENOENT` osservato in questa sessione).
- **Effetto del look-ahead corretto.** Sui dati reali il difetto alzava la quota di trade vincenti di 5–6 punti (BTC 41% → 46%, ETH 46% → 52%) e lo Sharpe di 0,03–0,04 (script `e5`). Reale ma modesto su questi due asset. Il test di regressione `tests/test_signals_utc.py` è adeguato.

### Ipotesi che ho provato e che sono risultate false

- **"La finestra mobile del runner dà segnali diversi dal backtester."** Il runner ricalcola la strategia sulle ultime 2.400 barre H4 (`toro/run.py:30`), il backtester su tutta la storia. Poiché la strategia simula una posizione a partire dalla prima barra, potevano divergere. Script `e7`, 3.000 barre consecutive per simbolo: stesse entrate (20 su 20 per BTC, 16 su 16 per ETH), nessuna barra con lato o stop diversi. Il disegno regge.
- **"Il backtester non modella il gap sullo stop."** Lo modella: se la barra apre oltre lo stop, l'uscita è all'apertura (`engine.py:531-542`).

---

## 4. Cosa smettere di fare e cosa rimandare

**Smettere.**

| Cosa | Perché | Al suo posto |
|---|---|---|
| Spingere su `main` senza PR, e unire PR senza review (D10) | Il codice che muove soldi è l'ultimo che deve entrare non letto | Protezione di `main` |
| Riscrivere il motore come Expert Advisor MQL5 per il test di parità (`PLAN.md:67`, `docs/MT5_INTEGRATION.md:42`) | Raddoppia il codice in un secondo linguaggio. Per una strategia H4 la precisione al tick conta poco | Parità per *replay*: ogni settimana il backtester rigira sulle barre del periodo in demo e confronta i trade con `history_deals_get` (ADR-0004) |
| Tenere due implementazioni dei limiti di rischio (D3) | Divergono già | Il backtester usa `toro/risk/gate.py` |
| Le 16 chiavi morte di `risk.yaml` (D7) | Promettono controlli che non esistono | Cancellarle o applicarle, una per una, con il loro test |
| Aggiungere documenti al corpus e nodi al Quant KG | 505 righe e 93 fonti; non sono sul percorso critico | Fermarsi qui finché il motore non fa trade in demo |
| Chiamare la strategia "volatility targeting con Kelly" | Non fa né l'uno né l'altro | Descriverla per ciò che è: breakout con rischio fisso su stop ATR |

**Rimandare a dopo il primo mese di demo.**

- Runtime degli agenti, suite avversaria, modalità shadow ([ADR-0005](../adr/0005-agenti-congelati.md)).
- Market KG, ingestione di notizie, memoria episodica.
- Dati di contesto: funding e open interest via `ccxt`, COT, calendario economico in MQL5 (`PLAN.md:53-54`).
- Export dei tick: lo spread delle barre basta per la prima stima.
- Docker, allocazione HRP.
- I 16 prompt non MVP: nessuna modifica finché non esiste un runtime che li esegue.

**DERIV fuori dall'MVP.** Sette simboli su nove non hanno funding né open interest di exchange; per quelli il prompt ripiega sul COT settimanale (`agents/intel/deriv.md:3`). Un agente che si astiene su sette dossier su nove non si può valutare.

---

## 5. Alternative e proposte

Per ogni area, un'alternativa che il piano non considera, con l'esperimento più economico che dice se è migliore.

### P1 · Audace · Cambiare che cosa significa "dimostrare il vantaggio", e mettere in gara la strategia canonica

`TSMOM_VT_v0` non è la strategia che la letteratura citata ha misurato. Le regole E1 ed E2 citano il momentum time-series con posizione proporzionale a 1/volatilità, ribilanciato a bassa frequenza. Il codice implementa un sistema a breakout su H4 con filtro di regime, stop iniziale, stop a inseguimento e uscita a tempo: 11 valori liberi (`signals.py:23-33`) contro 6. Ogni valore in più è superficie per l'overfitting e nessuno ha un'evidenza propria.

Ho messo le due a confronto sugli stessi dati (script `e3`). La regola B è stata scritta prima di guardarne il risultato: voto dei segni a 20, 60 e 120 giorni, moltiplicato per min(20% ÷ volatilità a 20 giorni, 2), deciso alla chiusura giornaliera.

| BTC+ETH 2018–2024 | Sharpe | t | Volatilità annua |
|---|---|---|---|
| A · codice del repo (H4, breakout, stop) | 1,03 | 2,66 | 3,3% |
| B · canonica giornaliera | 1,28 | 3,31 | 16,5% |
| Differenza B − A | +0,25 | errore standard ≈ 0,31 | — |

La differenza **non è significativa**, e nel 2022–2024 A fa meglio (0,83 contro 0,68). Ciò che i dati dicono è più modesto e più utile: non c'è evidenza che la complessità di A compri qualcosa.

- **Pro di B:** è la strategia per cui vale l'evidenza citata; metà dei parametri; un solo calcolo al giorno, quindi regge un PC acceso a intermittenza; una sola serie di barre; storico giornaliero gratuito lungo decenni, quindi più potenza statistica.
- **Contro di B:** drawdown più profondo a parità di Sharpe (non ha stop); va aggiunto uno stop di catastrofe sul server; posizioni tenute più a lungo, quindi più swap; ribilanciamenti piccoli che su lotti minimi non sono eseguibili.
- **Esperimento:** il backtest di portafoglio (passo 10 di §6) calcola A e B sugli stessi dati del broker con gli stessi costi. Regola fissata ora: A resta la candidata solo se batte B di almeno 0,2 di Sharpe netto su tutti e tre i sottoperiodi; altrimenti la candidata diventa B con uno stop di catastrofe. Entrambe contano come tentativi.

Questa proposta cambia il piano: sposta il lavoro dalla messa a punto di A alla costruzione del confronto.

### P2 · Il primo trade non deve aspettare un segnale

Il motore produce circa 90 segnali l'anno su nove simboli. Aspettarne uno per scoprire che l'adapter sbaglia il filling sul terminale vero è lento e casuale.

**Proposta:** `toro exec smoke --demo`. Apre il lotto minimo su un simbolo liquido con stop sul server, verifica la posizione, sposta lo stop, chiude, confronta con `history_deals_get`, scrive il journal. Due minuti. Usa lo stesso `ExecutionAdapter` e lo stesso blocco sui conti non demo.

- **Pro:** collauda sul terminale vero tutto ciò che oggi è provato solo col finto MT5; diventa il controllo da rifare dopo ogni aggiornamento del terminale.
- **Contro:** è un ordine non generato dalla strategia. Va marcato con un magic number dedicato ed escluso dalle statistiche.
- **Esperimento:** è esso stesso l'esperimento. Se passa su tre simboli di classi diverse, l'adapter è pronto.

### P3 · Un motore, due broker, al posto di due motori

È l'ADR-0001. L'alternativa al doppio motore Python + MQL5 è un solo ciclo di decisione che parla con un'interfaccia `Broker`: quello simulato per il backtest, quello MT5 per il live. Metà del lavoro è già fatta: `MT5Client` più `ExecutionAdapter` sono di fatto il broker live, e `tests/fake_mt5.py` è il finto.

- **Pro:** elimina il D3; backtest e live eseguono lo stesso codice per costruzione; i limiti di portafoglio diventano applicabili nel backtest.
- **Contro:** il backtester (735 righe) va rifattorizzato; il ciclo barra per barra è più lento.
- **Esperimento:** rifattorizzare e far passare gli 11 test di `tests/test_backtest_engine.py` senza modificarne le attese.

### P4 · L'holdout chiuso a chiave dal codice

L'esclusione di default c'è già. Manca la serratura. Lo sblocco scrive nel trial log versionato una riga con data, autore e motivo; se la riga esiste già, il comando fallisce.

- **Pro:** "l'holdout si tocca una volta sola" (V5) diventa un fatto controllabile con `git log`.
- **Contro:** si aggira modificando il codice; ma la modifica resta nella storia di git, che è il punto.
- **Esperimento:** un test che chiama due volte lo sblocco e si aspetta un errore alla seconda.

### P5 · Valutare gli agenti su un universo ombra, non sui soli trade

`PLAN.md:47` riconosce che dieci veti non dimostrano nulla. Con 90 trade l'anno e un agente che blocca un trade su dieci, servono anni. La regola L1 vieta di valutare gli LLM sul passato.

**Proposta:** in avanti, generare dossier ipotetici su un universo largo (30–50 simboli del broker, tutti i segnali, anche quelli che il portafoglio non prenderebbe). Gli agenti li giudicano; nessun ordine parte; l'esito di ciascun segnale ipotetico si misura con le barre successive.

- **Pro:** da 5 a 10 volte più campioni nello stesso tempo, a rischio zero e a costo zero con modelli locali.
- **Contro:** i simboli ombra non sono quelli negoziati, quindi il risultato vale per l'agente e non per il portafoglio; il carico sul modello locale cresce in proporzione.
- **Esperimento:** prima di costruirlo, contare con il backtester quanti segnali al mese produce l'universo largo. Se sono meno di 30, non vale la pena.

### P6 · Costo e latenza degli agenti: misurare prima di progettare

Il budget è di 14 chiamate e 180 secondi per dossier (`config/routing.yaml:33-37`). Il backtest esegue all'apertura della barra successiva. Ogni secondo fra la chiusura e l'ordine è una differenza fra backtest e live. IPOTESI: con un modello locale da 14 miliardi di parametri su un PC normale, tre agenti in sequenza stanno fra 1 e 3 minuti.

**Esperimento:** `toro llm test --tier strong` ripetuto 20 volte con un dossier di dimensione reale; poi, in demo, misurare dal journal la differenza fra il prezzo di apertura della barra e il prezzo ottenuto. Se la differenza media supera un decimo di R, gli agenti devono girare *prima* della chiusura su un segnale provvisorio, oppure il backtest deve includere il ritardo.

---

## 6. Percorso critico raccomandato

### Fino al primo trade in demo

| # | Passo | Chi | File toccati | Fatto quando |
|---|---|---|---|---|
| 1 | Conto demo da 100.000, hedging. `toro mt5 check`, `toro mt5 history`, poi `toro run` senza ordini per almeno 3 barre | Umano | nessuno | Nessun simbolo mancante, nessun avviso sull'orario del server, `toro journal` mostra decisioni sensate |
| 2 | Proteggere `main`; applicare la patch del D4 | Umano | `toro/mcp_server.py`, `tests/test_mcp_kg.py` | `gh api … .protected` → `true`; script `e1` mostra `BLOCKED` |
| 3 | `toro exec smoke --demo` (P2) | Assistente MT5 | `toro/mt5/smoke.py`, `toro/cli.py` | Passa su 3 simboli di classi diverse sul terminale vero |
| 4 | Indurire il runner (D6, ADR-0003): blocco di istanza, stato atomico e salvato per simbolo, limite sull'età della barra, uscite prima degli ingressi | Assistente MT5 | `toro/run.py`, `toro/risk/state.py`, `tests/test_mt5_exec.py` | I sei test della tabella del D6 |
| 5 | `mt5 check` esteso (D2, D5, D9): `swap_mode`, capitale minimo per simbolo, barre per giorno, D1 contro H4; verifica dell'offset a ogni avvio del runner | Assistente MT5 | `toro/mt5/check.py`, `toro/mt5/client.py` | Il report contiene i campi; il runner si ferma con un offset sbagliato |
| 6 | Avviare `toro run --demo` dall'Utilità di pianificazione | Umano | nessuno | Primo trade generato dalla strategia nel journal |

**Primo trade in demo = fine del passo 3.** Il primo trade *della strategia* arriva al passo 6, quando capita un segnale: in media uno ogni quattro giorni.

### Fino alla prova del vantaggio

| # | Passo | Chi | File toccati | Fatto quando |
|---|---|---|---|---|
| 7 | Il backtester usa `toro/risk/gate.py`, gira su tutti i simboli con un capitale solo, conta i segnali scartati, calcola lo swap secondo `swap_mode` (D2, D3, D5; ADR-0001) | OpenCode | `toro/backtest/`, `toro/research/`, `toro/risk/gate.py` | Gli 11 test esistenti passano; `e8` riporta le stesse chiavi per live e backtest |
| 8 | Trial log versionato; holdout sbloccabile una volta (ADR-0004, P4) | OpenCode | `research/trial_log.jsonl`, `toro/research/` | Il file è in git; il secondo sblocco fallisce |
| 9 | Pre-registrazione scritta: metriche, soglie, regola A contro B (P1), prima di guardare i dati del broker | Umano + architetto | `docs/research/PREREG_TSMOM.md` | Unita prima del passo 10 |
| 10 | Backtest di portafoglio sullo storico del broker fino al 2024: A, B, buy-and-hold; per classe di asset; a costi doppi | OpenCode | trial log | Report con le soglie della pre-registrazione, una riga per tentativo |
| 11 | Parità per replay, ogni settimana, fra demo e backtest sulle stesse barre | Assistente MT5 | `toro/research/replay.py` | ≥ 95% dei trade coincide per barra e lato su 4 settimane |
| 12 | Decisione secondo la regola dell'ADR-0004. L'holdout si apre qui, una volta | Umano | trial log | Riga di sblocco e verdetto scritto |

**Chi lavora in parallelo senza toccare gli stessi file.**

- Assistente MT5: passi 3, 4, 5, poi 11. Cartelle `toro/mt5/`, `toro/run.py`, `toro/risk/state.py`.
- OpenCode: passi 7, 8, 10. Cartelle `toro/backtest/`, `toro/research/`.
- Due file sono contesi. `toro/risk/gate.py`: lo modifica solo OpenCode al passo 7; le due correzioni del D6 che lo riguardano (errori API, orario dei cooldown) vanno nella stessa PR. `toro/cli.py`: una PR alla volta.
- Umano: passi 1 e 2 subito; 9 mentre gli altri lavorano.

**Che cosa non fare in questo periodo:** nessun runtime per gli agenti, nessun Expert Advisor, nessuna modifica ai parametri della strategia dopo aver visto un risultato senza una riga nel trial log.

---

## 7. Albero dei compiti

L'albero è stato riscritto tre volte. La prima quando la misura sui dati reali ha mostrato circa 10 trade l'anno per simbolo: la potenza statistica è salita dal fondo alla cima. La seconda quando sono entrati il fix del look-ahead e il backtester: "criticare" è diventato "provare". La terza quando è entrato il runner: "progettare l'esecuzione" è diventato "trovare i punti deboli di quella scritta".

| # | Compito | Domanda | Metodo | Fatto quando | Stato |
|---|---|---|---|---|---|
| 1 | **Modello del sistema** | Che cosa esegue davvero il codice? | Lettura di `toro/`, `tests/`, `config/`; `pytest`; `check_repo` | Diagramma e tabella delle divergenze | Fatto (§2) |
| 1.1 | Chi legge la configurazione | Quali chiavi YAML hanno effetto? | Script `e4`, `e8` | Elenco di chiavi lette e non lette | Fatto (D3, D7) |
| 2 | **Prova del vantaggio** | I gate sono raggiungibili con i dati disponibili? | Formula della potenza; backtester su dati reali | Tabella anni per t ≥ 3; t misurato | Fatto (D1) |
| 2.1 | Frequenza reale dei trade | Sono 150 l'anno? | Script `e2` | Trade per anno per simbolo | Fatto: circa 10 per simbolo |
| 2.2 | Trial log e holdout | Sono applicati dal codice? | Lettura di `engine.py`, `backtest_run.py`, `cli.py` | Sì o no con riga | Fatto: in parte (D1) |
| 2.3 | Strategia canonica a confronto | La complessità compra qualcosa? | Script `e3`, regola fissata prima | Differenza di Sharpe con errore | Fatto: non significativa (P1) |
| 2.4 | Costo dello swap | Quanto vantaggio consuma? | Serve `swap_mode` dal broker | Costo in R per trade | **Aperto:** richiede il passo 5 di §6 |
| 3 | **Correttezza del motore** | Look-ahead, stato, esecuzione | Esperimenti sintetici e reali | Un difetto dimostrato o escluso per voce | Fatto |
| 3.1 | Fix del look-ahead D1 | Regge con indici UTC? | Script `e6` | 0 barre con dati futuri | Fatto: corretto |
| 3.2 | Finestra mobile del runner | Stessi segnali del backtester? | Script `e7` | Barre in disaccordo | Fatto: nessuna |
| 3.3 | Ingressi bloccati | Vengono riproposti? Contati? | Script `e8`, `e2` | Segnali persi contati | Fatto (D3) |
| 3.4 | Gap, esecuzione a t+1 | Il backtester li modella? | Lettura di `engine.py:531-566` | Sì o no | Fatto: sì |
| 3.5 | Lotti e arrotondamento | Il lotto minimo distorce? | Script `e2` | Capitale minimo per simbolo | Fatto per BTC ed ETH (D2); **aperto** per gli altri sette |
| 3.6 | Swap e giorno triplo | Unità e giorno giusti? | Lettura; test in demo | Confronto con `history_deals_get` | Lettura fatta (D5); **aperto** il test in demo |
| 3.7 | Fuso e cambio d'ora | Lo storico si converte bene? | Lettura di `timeconv.py`, `client.py` | Regola e sua verifica | Fatto: la regola c'è, manca la verifica a ogni avvio (D9) |
| 4 | **Robustezza operativa** | Disconnessioni, riavvii, PC spento, doppio stato | Lettura di `run.py`, `gate.py`, `state.py` | Casi deboli con il loro test | Fatto (D6, ADR-0003) |
| 5 | **Sicurezza** | Chiavi, injection, MCP | Script `e1`; lettura di `llm/secrets.py` | Difetto dimostrato e patch provata | Fatto (D4) |
| 5.1 | Chiavi LLM | Finiscono su disco o nei log? | Lettura di `llm/secrets.py`, `llm/providers.py` | Sì o no | Fatto: no; nessun difetto trovato |
| 5.2 | Blocco sui conti reali | Il runner può inviare a un conto reale? | Lettura di `run.py:71-72`; test esistente | Sì o no | Fatto: no, rifiuta (`tests/test_mt5_exec.py:137`) |
| 6 | **Semplicità** | Che cosa si può togliere? | Conteggio di righe, parametri, chiavi morte | Kill list | Fatto (§4) |
| 7 | **Agenti: costo, latenza, valutazione** | Si possono valutare con questi numeri? | Aritmetica sui campioni | Proposta con esperimento | Fatto (P5, P6, ADR-0005); **aperta** la misura della latenza |
| 8 | **Processo** | Le regole di revisione sono applicate? | `gh pr view`, `gh api` | Sì o no | Fatto: no (D10) |

### Che cosa non ho potuto verificare

- Tutto ciò che richiede un terminale MT5: sono su macOS. Le voci del D9 e il giorno dello swap triplo vanno provate su Windows.
- Le chiamate ai provider LLM (`toro/llm/providers.py`): non le ho eseguite e non mi pronuncio sui parametri delle API.
- I simboli diversi da BTC ed ETH: non ho dati H4 gratuiti equivalenti. Le affermazioni su di essi sono IPOTESI.
- Il server MCP `toro` non si è avviato in questa sessione (`.mcp.json` punta a un percorso Windows): ho chiamato le sue funzioni direttamente da Python.

### Tentativi da registrare nel trial log

Ho eseguito backtest su dati reali, quindi contano (V1). Non potendo scrivere fuori da `docs/`, li elenco qui perché chi tiene il registro li aggiunga.

| Configurazione | Dati | Esecuzioni | Scopo |
|---|---|---|---|
| `TSMOM_VT_v0`, parametri di default | BTCUSDT ed ETHUSDT H4, Binance spot, 2018-01-01 → 2024-12-31 | Una configurazione; più esecuzioni con capitale 10.000 e 100.000 e con indici spostati di 2 ore | Diagnostica (D1, D2, D8, D11) |
| Strategia canonica giornaliera B (P1) | stessi dati, D1 | Una configurazione | Confronto (P1) |

Nessun parametro è stato variato per migliorare un risultato. I dati dal 2025 in poi non sono stati scaricati.
