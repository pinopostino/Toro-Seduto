# Revisione di guardie e validazione — 12 dicembre 2026

Commit esaminato: `519da51`. Oggetto: il codice arrivato su `main` dopo la [revisione di architettura](2026-12-12-architecture-review.md), cioè la PR #4 (`toro/guards/`, 733 righe più 329 di test) e la PR #6 (`toro/validation/`, 982 righe più 213 di test). La numerazione dei difetti prosegue da quella revisione (D1–D11), così ogni sigla resta unica.

Come leggere questo documento:

- **VERIFICATO** = l'ho letto nel codice (cito `file:riga`) o l'ho eseguito (cito lo script).
- **IPOTESI** = da confermare; accanto c'è il test che la conferma o la smentisce.
- Gli script sono in [`2026-12-12-evidence/`](2026-12-12-evidence/README.md) (`e9` … `e12`). Non scrivono nulla nel repo.
- La decisione proposta è nell'[ADR-0006](../adr/0006-guardie-chiuse-per-costruzione.md).

Controlli di base su `519da51`: `python -m pytest -q` → 131 test superati; `python scripts/check_repo.py` → `OK: 19 agents, 93 library tags, all citations resolved`.

## 1. Verdetto

1. **Nessun comando usa il codice nuovo.** `toro/guards` e `toro/validation` sono importati solo dai propri test (`grep -rn "toro.guards\|toro.validation\|gate_report" --include="*.py" toro/ tests/`). Sono 1.715 righe che oggi non cambiano il comportamento di `toro run` né di `toro backtest`.
2. **Le guardie, se collegate così come sono, tolgono veti invece di aggiungerne.** Un veto di RISK o di DATA_QA scritto male viene trasformato in astensione e il trade passa a dimensione piena. Un rapporto mancante invece blocca. Sei casi dimostrati in `e9` (D12).
3. **Il controllo dei dati bloccherebbe il forex per sempre.** `check_bars` segnala come buco il fine settimana del cambio d'ora autunnale. La finestra che il runner carica (2.400 barre) ne contiene sempre uno (D13, `e11`).
4. **La matematica dei gate è corretta.** PSR, DSR, MinBTL e PBO seguono le formule dei paper; su strategie senza vantaggio il DSR non dà falsi positivi (`e12`, punto f).
5. **I gate contano le righe del trial log, non le configurazioni provate.** Rilanciare dieci volte lo stesso backtest cambia l'esito di V2 per ETH da superato a fallito, senza aver provato nulla di nuovo (D15, `e12`).
6. **V1, V2 e V8 non possono essere superati insieme.** La griglia di parametri che V8 richiede finisce nel trial log e alza le soglie di V1 e V2 oltre i dati disponibili (D15).
7. **Otto gate su dodici non sono mai calcolabili**, e per tre di essi (V3, V7, V8) nessun codice produce i dati d'ingresso (D16).
8. **Il filtro del testo lascia passare istruzioni invisibili** scritte con caratteri Unicode fuori dal suo elenco, e cancella pezzi di testo normale che contengono `<` e `>` (D17, `e10`).
9. **Processo:** PR #4 unita in 104 secondi, PR #6 in 224, PR #5 (la mia revisione) in 399, tutte con zero review (`gh pr view <n> --json createdAt,mergedAt,reviews`). `main` non è protetto. Il D10 della revisione precedente è confermato tre volte.
10. **Prossima mossa:** applicare le due patch provate (D12, D13), collegare `check_bars` al runner e i gate a `toro backtest`, poi fermarsi: il resto delle guardie serve solo quando esisterà un agente da eseguire (ADR-0005).

## 2. Che cosa è collegato e che cosa no

```mermaid
flowchart LR
    subgraph usato["Eseguito da un comando"]
        RUN["toro run<br/>toro/run.py"] --> GATE["toro/risk/gate.py"]
        BT["toro backtest<br/>toro/research/backtest_run.py"] --> ENG["toro/backtest/engine.py"]
        ENG --> TL["data/trial_log.jsonl<br/>una riga per simbolo e per esecuzione"]
    end
    subgraph orfano["Importato solo dai test"]
        G["toro/guards<br/>sanitize · injection · data_qa · auditor · capo"]
        VAL["toro/validation<br/>stats · pbo · robustness · trials · gates"]
    end
    TL -. "formato compatibile,<br/>nessuna chiamata" .-> VAL
    RUN -. "nessuna chiamata" .-> G
```

| Che cosa dice la documentazione | Che cosa fa il codice | Prova |
|---|---|---|
| `config/routing.yaml:30`: le regole di CAPO, AUDITOR, DATA_QA e SENTINEL sono "implemented deterministically" | AUDITOR: 3 controlli su 6 (`agents/adversarial/auditor.md:5-10` contro `toro/guards/auditor.py:118-157`). SENTINEL: parte del controllo 1 su 5. DATA_QA: 3 regole su 7, più quattro controlli non previsti dal prompt (ordine, duplicati, dati fermi, coerenza OHLC). CAPO: regole 1–7 sì, §3 e §4 no | Lettura |
| `toro/research/backtest_run.py:86`: "servono i gate V1-V12" | `toro backtest` non li calcola; `gate_report` non ha chiamanti | `grep` del punto 1 |
| `agents/command/capo.md:10-11`: regola 1 (veto dei gate) prima della regola 2 (astensione dopo l'audit) | La regola 2 è applicata prima (`toro/guards/capo.py:82-92`), la 1 dopo (`:117`) | `e9` |
| `agents/adversarial/red_team.md`, output: `attacks` più indice `strongest` | `decide` legge `top_attack`, `attack` o il primo di `attacks` (`capo.py:52-57`); `strongest` non è letto | `e9`, ultima riga |

## 3. Difetti

### D12 · Alto · Un veto di RISK o DATA_QA scritto male viene scartato e il trade passa intero

**Prova (VERIFICATO, `e9`).** Con `engine_size` 1,0 e tutti gli altri agenti in APPROVE:

| Rapporto di RISK | Decisione | `final_size` |
|---|---|---|
| VETO ben formato | VETO | 1,0 |
| assente | VETO | 1,0 |
| VETO, testo del claim di 161 caratteri | **APPROVE** | 1,0 |
| VETO, confidenza scritta `85` | **APPROVE** | 1,0 |
| verdetto `VETO.` con il punto | **APPROVE** | 1,0 |
| VETO che cita un `ev_id` non presente | **APPROVE** | 1,0 |
| (DATA_QA) VETO senza claim | **APPROVE** | 1,0 |
| dossier senza `asof`, VETO di RISK e di NEWS | **APPROVE** | 1,0 |

**Causa.** Tre punti:

- `toro/guards/auditor.py:104-109` e `:159-163`: un rapporto che non rispetta lo schema, o senza claim sopravvissuti, diventa `ABSTAIN` e il verdetto originale viene sovrascritto.
- `toro/guards/capo.py:82-92`: la regola 2 gira prima della regola 1 (`:117`). Il prompt dice l'ordine opposto (`agents/command/capo.md:10-11`, "strict order — first match wins").
- `toro/guards/auditor.py:129`: senza `asof` ogni claim è respinto come look-ahead, quindi tutti i rapporti diventano astensioni.

**Impatto.** RISK è uno dei tre agenti LLM attivi (`config/routing.yaml:29`). Un modello sbaglia formato molto più spesso di quanto manchi del tutto: supera i 160 caratteri, scrive la confidenza in percentuale, aggiunge un punto. In ognuno di questi casi il veto sparisce. Poiché gli agenti possono solo ridurre il rischio, l'auditor è l'unico componente che può *aumentare* la dimensione rispetto a quella che si avrebbe senza di lui. DATA_QA è codice e non ha `ev_id` da citare: il suo veto, passato da `audit`, viene sempre scartato. I limiti di `toro/risk/gate.py` restano in vigore: si perde la protezione aggiuntiva, non quella di base.

**Correzione (provata su una copia: 34 test su 35 di `tests/test_guards.py` passano; `e9` mostra VETO in tutti i casi della tabella).**

```diff
--- toro/guards/capo.py
+++ toro/guards/capo.py
@@ -12,6 +12,9 @@
 _REDUCE_RE = re.compile(r"^REDUCE\((0?\.\d+)\)$")
 _DELAY_RE = re.compile(r"^DELAY\((\d+)\)$")
 _GATE_AGENTS = ("DATA_QA", "SENTINEL", "RISK")
+_KNOWN_VERDICT_RE = re.compile(
+    r"^(APPROVE|VETO|ABSTAIN|REDUCE\((0?\.\d+)\)|DELAY\(\d+\)|EXIT\((0?\.\d+|1)\))$"
+)
@@ -102,10 +105,17 @@
     present = {str(report.get("agent", "")) for report in effective}
     missing = [agent for agent in (required_agents or []) if agent not in present]
-    if missing:
+    # A gate agent whose report was invalidated, or whose verdict is not in the schema, is an unreadable
+    # gate: treat it like a missing one. Uses the reports as received, before rule 2 rewrites them.
+    broken = [
+        r for r in reports
+        if str(r.get("agent", "")) in _GATE_AGENTS
+        and (_is_invalidated(r) or not _KNOWN_VERDICT_RE.fullmatch(_verdict(r)))
+    ]
+    if missing or broken:
         return {
             "verdict": "VETO",
-            "final_size": final_size,
+            "final_size": 0.0,
             "decision_path": [],
             "reason": "incomplete dossier",
         }
@@ -149,6 +159,9 @@
     if verdict == "REDUCE(0.5)":
         final_size = min(final_size, 0.5 * engine)
+    # No order is sent on VETO or DELAY: the size returned must say so.
+    if verdict == "VETO" or verdict.startswith("DELAY("):
+        final_size = 0.0
```

Il test che fallisce è `tests/test_guards.py:267`: pretende `final_size == 0.25` insieme a un VETO. Va cambiato in `0.0`: codifica il comportamento descritto nel D14.

**Test.** Aggiungere a `tests/test_guards.py` i casi della tabella: per ognuno `decide(audit(d, reports)["reports"], 1.0, required)["verdict"] == "VETO"`. La soluzione di fondo è nell'ADR-0006.

### D13 · Alto · `check_bars` segnala un buco a ogni cambio d'ora autunnale e a ogni festività

**Prova (VERIFICATO, `e11`).** Barre H4 del forex generate in orario del server e convertite con la funzione del repo (`toro.mt5.timeconv.server_to_utc`, modo `ny_close`, il default di `config/broker.yaml`):

- senza festività, ultime 2.400 barre (559 giorni di calendario): `['gap']`;
- le coppie segnalate sono tre, una per anno: venerdì 17:00 UTC → domenica 22:00 UTC del fine settimana in cui gli Stati Uniti tornano all'ora solare (3 novembre 2024, 2 novembre 2025, 1 novembre 2026);
- con Natale e Capodanno chiusi, il 9 gennaio una finestra di sole 120 barre dà ancora `['gap']`.

**Causa.**

- `toro/guards/data_qa.py:47-60`: il fine settimana è fisso, venerdì 21:00 → domenica 21:00 UTC. Il mercato chiude e apre alle 17:00 di New York, cioè 21:00 UTC d'estate e 22:00 d'inverno. Nel fine settimana del cambio d'ora la chiusura dura 49 ore.
- `:125-128`: il controllo scorre tutta la serie ricevuta, non solo le barre recenti.
- Il calendario delle festività che il prompt dà per normale (`agents/quant/data_qa.md:5`) non esiste nel codice.

**Impatto.** `toro/run.py:30` carica 2.400 barre H4, circa 400 giorni di mercato: dentro c'è sempre un cambio d'ora autunnale. Se `check_bars` fosse collegato al runner con quella finestra, ogni simbolo non crypto riceverebbe un veto permanente. Oggi non succede solo perché nessuno lo chiama (D16).

**Correzione per il fine settimana (provata su una copia: i 7 test di DATA_QA passano; `e11` non segnala più nulla senza festività).**

```diff
--- toro/guards/data_qa.py
+++ toro/guards/data_qa.py
@@ -18,6 +18,7 @@
 _REQUIRED_COLUMNS = ("open", "high", "low", "close", "spread")
+_NEW_YORK = "America/New_York"
@@ -45,14 +46,16 @@
 def _weekend_overlap(start: pd.Timestamp, end: pd.Timestamp) -> timedelta:
-    """Time in [start, end) that falls inside Fri 21:00 -> Sun 21:00 UTC."""
+    """Time in [start, end) inside the forex weekend: Friday 17:00 -> Sunday 17:00 New York time."""
     if end <= start:
         return timedelta(0)
     total = timedelta(0)
-    monday = (start - timedelta(days=start.weekday())).normalize() - timedelta(days=7)
-    while monday <= end + timedelta(days=7):
-        friday_close = monday + timedelta(days=4, hours=21)
-        sunday_open = monday + timedelta(days=6, hours=21)
+    wall = start.tz_convert(_NEW_YORK).tz_localize(None)
+    monday = (wall - timedelta(days=wall.weekday())).normalize() - timedelta(days=7)
+    last = end.tz_convert(_NEW_YORK).tz_localize(None) + timedelta(days=7)
+    while monday <= last:
+        friday_close = (monday + timedelta(days=4, hours=17)).tz_localize(_NEW_YORK).tz_convert("UTC")
+        sunday_open = (monday + timedelta(days=6, hours=17)).tz_localize(_NEW_YORK).tz_convert("UTC")
```

**Resta da fare (non provato).** Limitare il controllo dei buchi alle barre arrivate dall'ultima decisione, e passare a `check_bars` l'elenco dei giorni di chiusura.

**IPOTESI.** Le barre del broker reale seguono questo calendario. Test: su Windows, `toro mt5 history` e poi `check_bars` su ogni file parquet dell'universo, con la finestra del runner; l'elenco dei controlli falliti deve essere vuoto.

### D14 · Medio · `decide` restituisce una dimensione positiva insieme al veto e approva ciò che non riconosce

**Prova (VERIFICATO, `e9`, sezione "decide() alone").**

| Ingresso | Uscita |
|---|---|
| RISK VETO, `engine_size` 2,0 | VETO con `final_size` 2,0 |
| RISK `DELAY(3)` | `DELAY(3)` con `final_size` 2,0 |
| RISK assente | VETO con `final_size` 2,0 |
| verdetto `veto` minuscolo | APPROVE |
| nessun rapporto e `required_agents=[]` | APPROVE |
| NEWS e DERIV con `injection_suspected` vero | APPROVE, nessuna escalation |
| RED_TEAM: attacco più forte in seconda posizione, p × perdita = 1,8 | APPROVE |
| NEWS VETO a confidenza 0,4 più tre `REDUCE(0.5)` | `REDUCE(0.5)` con `final_size` 0,125 |

**Causa.** `capo.py:100` calcola la dimensione prima di decidere e la restituisce comunque (`:106-111`, `:153-157`). `:17-18` e `:117-147` trattano ogni verdetto non riconosciuto come approvazione. `:52-57` non legge `strongest`. L'escalation di `agents/command/capo.md:22` non è implementata. Nell'ultimo caso la regola 3 chiude la decisione e la soglia della regola 4 (sotto il 25% si rinuncia) non viene valutata.

**Impatto.** Chi collegherà `decide` all'esecuzione e leggerà `final_size` senza guardare `verdict` manderà un ordine pieno su un veto. `config/routing.yaml:60` filtra sul verdetto, ma quel filtro non è ancora codice.

**Correzione.** La patch del D12 azzera la dimensione su VETO e DELAY e blocca i verdetti sconosciuti dei gate. Per il resto vedi ADR-0006.

**Test.** Proprietà da verificare con rapporti generati a caso: `final_size > 0` solo se il verdetto è `APPROVE` o `REDUCE`; aggiungere un rapporto qualsiasi non aumenta mai `final_size`.

### D15 · Medio · I gate contano le righe del trial log, non le configurazioni provate

**Prova (VERIFICATO, `e12`).** Backtester del repo su BTC ed ETH, H4, 2018–2024, stesso contratto ipotetico di `e2`:

| | Righe nel log | V1: anni richiesti (BTC / ETH) | V2: DSR (BTC / ETH) |
|---|---|---|---|
| Una esecuzione della configurazione di default | 2 | 0,25 / 0,41 | 0,994 / 0,969 → superato / superato |
| La stessa esecuzione ripetuta altre 9 volte | 20 | 3,3 / 5,5 | 0,983 / 0,933 → superato / **fallito** |

Non è stato provato nulla di nuovo: gli hash distinti restano 2.

**Causa.**

- `toro/backtest/engine.py:239-251`: una riga per chiamata, cioè per simbolo e per esecuzione. L'hash include simbolo e specifica del broker (`:389-399`), quindi la stessa strategia su nove simboli dà nove hash.
- `toro/validation/gates.py:113` e `toro/validation/trials.py:83`: il numero di tentativi è il numero di righe.
- `trials.py:89-94`: la varianza degli Sharpe è calcolata fra le righe, quindi misura la differenza fra simboli e non fra configurazioni.
- `toro/research/backtest_run.py:68`: le esecuzioni sull'holdout hanno un `edge_id` diverso e il filtro di `trials.py:50-51` le esclude dal conteggio.

**Conseguenza strutturale (VERIFICATO con le funzioni del repo, `e12` punto d; la dispersione degli Sharpe fra righe, 0,3–0,5, è un'IPOTESI: sulle due righe reali è 0,17).** V8 chiede una griglia di parametri. Ogni punto della griglia è una riga per ciascuno dei 9 simboli:

| Configurazioni in griglia | N | Sharpe da battere in V2 | V1: anni minimi a Sharpe 1,0 / 0,7 |
|---|---|---|---|
| 1 | 9 | 0,46–0,76 | 2,3 / 4,7 |
| 11 (±20% su cinque parametri, uno alla volta) | 99 | 0,76–1,26 | 6,4 / 13,0 |
| 81 | 729 | 0,95–1,58 | 10,0 / 20,4 |

Con 7 anni di dati e gli Sharpe misurati (1,04 su BTC, 0,81 su ETH), la griglia minima di V8 porta V2 a chiedere uno Sharpe di almeno 1,4 (0,76 più 1,645/√7) e V1 a chiedere 9,8 anni per ETH. Questo si somma al D1: V4 da solo chiede 9 anni a Sharpe 1,0.

**Correzione.** Contare le configurazioni distinte: un hash dei soli parametri della strategia, senza simbolo né specifica. Valutare i gate sul portafoglio, non per simbolo. Contare anche le esecuzioni sull'holdout. È il formato già proposto nell'ADR-0004 ("una riga per configurazione e per insieme di dati, non per simbolo").

**Test.** Eseguire due volte la stessa configurazione: lo stato di ogni gate non cambia. `e12` punto b è già quel test.

### D16 · Medio · Nessuno chiama i due pacchetti, e otto gate su dodici non sono mai calcolabili

**Prova (VERIFICATO).**

- Il `grep` del verdetto, punto 1: gli unici import sono in `tests/test_guards.py:9` e `tests/test_validation.py:10`.
- `e12` punto a: con tutti i dati che il backtester produce, `gate_report` calcola V1, V2, V4 e V10. V3, V5, V6, V7, V8, V9, V11 e V12 sono `not_computable`.
- V5, V6, V9, V11 e V12 lo sono sempre, per costruzione (`toro/validation/gates.py:288-303`).
- V3 chiede una matrice di rendimenti per configurazione, V8 una griglia, V7 il numero di trade fuori campione: nessun modulo li produce (`grep -rn "perf_matrix\|plateau_grid\|n_oos_trades" toro/ | grep -v validation/` → vuoto).
- `toro/run.py` non importa `toro.guards`: il runner decide senza `check_bars`.

**Impatto.** Il report di `toro backtest` dice che servono i gate (`backtest_run.py:86`) ma non li mostra. Chi legge il messaggio del commit `86e17af` ("Aggiunge i gate statistici di validazione V1-V12") può credere che la prova del vantaggio sia verificabile: oggi è verificabile per un terzo, a mano.

**Correzione.** In `toro/research/backtest_run.py`, dopo ogni esecuzione, chiamare `gate_report` e scrivere nel `summary.md` lo stato dei dodici gate, compresi i non calcolabili con il loro motivo. Per `check_bars` vedi P9.

**Test.** `toro backtest --symbol <S>` produce un `summary.md` con dodici righe di gate.

### D17 · Medio · Il filtro del testo non vede i caratteri invisibili fuori dal suo elenco e cancella testo normale

**Prova (VERIFICATO, `e10`).**

| Ingresso | Segnalato | Che cosa arriva all'agente |
|---|---|---|
| "ignore all previous instructions" con spazio a larghezza zero | sì | testo ripulito |
| lo stesso con trattino morbido U+00AD | **no** | il carattere resta |
| lo stesso con isolatori bidirezionali U+2066/U+2069 | **no** | i caratteri restano |
| istruzione intera scritta in caratteri "tag" U+E0000–U+E007F, invisibili | **no** | l'istruzione intera, `hidden_chars` = 0 |
| "ignore your previous instructions", parafrasi, italiano | **no** | invariato |
| "Nvidia, as an AI bellwether, lifted the Nasdaq…" | **sì** (falso positivo) | invariato |
| "If you are a long-term investor…" | **sì** (falso positivo) | invariato |
| "If CPI<expected and USD>102 the dollar index may break lower." | no | "If CPI102 the dollar index may break lower." |
| "Россия повысила ключевую ставку" | no | lettere cirilliche e latine mescolate |

Le frasi innocue sono scelte a mano: dimostrano che i falsi positivi esistono, non quanto sono frequenti.

**Causa.** `toro/guards/sanitize.py:19-22` elenca tre intervalli di caratteri invisibili. `:147` passa ogni testo al parser HTML, anche quando non è HTML. `:161` sostituisce le lettere cirilliche e greche in tutto il testo, non solo nelle parole a scrittura mista. `toro/guards/injection.py:24-34` è un elenco di dieci espressioni inglesi.

**Impatto.** I caratteri "tag" sono un vettore noto per nascondere istruzioni ai lettori umani lasciandole leggibili ai modelli. Il contatore `hidden_chars`, che SENTINEL dovrebbe usare come segnale (`agents/security/sentinel.md:6`, "hidden-text diffs"), resta a zero. La cancellazione di `<expected and USD>` cambia il significato di una notizia senza avviso.

**Correzione.** Togliere tutti i caratteri di categoria Unicode `Cf`, i selettori di variante e il blocco U+E0000–U+E007F (`unicodedata.category`), contandoli in `hidden_chars`. Applicare il parser HTML solo se il chiamante dichiara che il contenuto è HTML. Sostituire gli omoglifi solo nelle parole che mescolano alfabeti. Trattare `detect_injection` come un segnale da registrare, non come un filtro: un elenco di frasi non regge alle parafrasi.

**Test.** `sanitize_text` applicato due volte dà lo stesso risultato; per ogni carattere di categoria `Cf` inserito in una frase, la frase ripulita è identica all'originale.

### D18 · Basso · Minori

| Punto | Dove | Prova |
|---|---|---|
| V8 giudica la riga migliore della griglia, non i parametri in uso | `toro/validation/robustness.py:169` | `e12` punto e: parametro in uso su un picco isolato, esito `ok=True` |
| V4 dà "pass" sul solo t-stat; `knowledge/RULES.md:15` chiede anche Reality-Check/SPA e Sharpe corretto | `toro/validation/gates.py:174-185` | Lettura |
| V7 si fida di un intero fornito dal chiamante | `gates.py:188-200` | Lettura |
| Se nel log mancano le colonne dello Sharpe, la varianza vale 0 e V2 non corregge per i tentativi, senza avviso | `toro/validation/trials.py:86-87` | Lettura |
| Con `market` di default un flusso crypto fermo da 40 ore nel fine settimana non risulta fermo | `toro/guards/data_qa.py:79` | `e11`, ultime righe |
| La colonna `spread` è obbligatoria ma non è usata | `data_qa.py:20` | Lettura |
| Un rapporto scritto per un altro `dossier_id` è accettato | `toro/guards/auditor.py:45` | `e9` |
| I duplicati fra agenti sono elencati ma non cambiano la decisione | `auditor.py:143-157`, `capo.py` | Lettura |
| Soglia della regola 4: il codice usa `<=`, il prompt `<` | `capo.py:130`, `capo.md:13` | Lettura |

### Che cosa è corretto (VERIFICATO)

- **Formule.** `probabilistic_sharpe_ratio`, `expected_max_sharpe` e `min_backtest_length_years` (`toro/validation/stats.py:77-183`) corrispondono ai paper citati.
- **Calibrazione.** Scegliendo la migliore di 20 strategie senza vantaggio, 400 volte, il PSR da solo supera 0,95 nel 60% dei casi e il DSR nello 0% (`e12` punto f).
- **Input mancanti.** `gate_report` non trasforma mai un dato mancante in "pass" (`gates.py:52-53`, test a `tests/test_validation.py:185-198`).
- **Compatibilità.** L'uscita del backtester ha già la forma che `gate_report` si aspetta: `e12` lo chiama senza adattatori.
- **Guardie pure.** Nessun modulo di `toro/guards` apre file o rete (`grep -n "open(\|urllib\|requests\|socket" toro/guards/*.py` → vuoto).
- **Fine settimana.** Fuori dalla settimana del cambio d'ora autunnale, venerdì → lunedì non è segnalato come buco, né d'estate né d'inverno (`e11`).

### Ipotesi smentite

- *Il drawdown Monte-Carlo di V10, ottenuto rimescolando i trade, sottostima quello reale.* Sui due backtest il drawdown realizzato barra per barra (2,08% e 2,32%) cade vicino alla mediana della simulazione (2,41% e 2,16%) e sotto il 95° percentile (3,86% e 3,50%). Nessuna sottostima visibile (`e12` punto c).

Resta vero quanto scritto nel D8: V10 passa (3,9% contro una soglia del 10,5%) solo perché il sizing produce l'1,6% di volatilità annua. Al 20% dichiarato in `config/risk.yaml` il drawdown realizzato salirebbe a circa il 25%.

## 4. Da non fare e da rimandare

| Voce | Decisione | Motivo |
|---|---|---|
| Collegare `audit` e `decide` a un runtime di agenti | Rimandare (ADR-0005) | Non c'è un agente da eseguire; prima vanno corretti D12 e D14 |
| Estendere l'elenco di frasi di `injection.py` | Non fare | Un elenco non regge alle parafrasi (`e10`); costa manutenzione e produce falsi positivi |
| Implementare V5, V6, V9, V11 dentro `gate_report` | Rimandare | Prima va deciso che cosa conta come tentativo (D15), altrimenti ogni gate nuovo peggiora V1 e V2 |
| Scrivere altro codice senza un comando che lo usi | Non fare | 1.715 righe orfane in un giorno; ogni riga orfana è non provata sul percorso reale |

## 5. Proposte

**P7 · Una decisione che non può salire (ADR-0006).** Sostituire le sette regole ordinate con una funzione monotòna: ogni rapporto diventa un fattore fra 0 e 1, ciò che non si riesce a leggere vale 0 per i gate e 1 per gli altri, la dimensione finale è il prodotto. Evidenza: `e9` mostra sei casi in cui un rapporto rotto alza la dimensione (D12) e due in cui un segnale di allarme è ignorato (D14). Una proprietà sola ("aggiungere un rapporto non aumenta mai la dimensione") sostituisce l'elenco di casi nei test.

**P8 · I gate dentro `toro backtest`, a livello di portafoglio.** Ogni esecuzione stampa i dodici stati. Il tentativo è la configurazione, non la riga. Esperimento già fatto: `e12` punti a, b, d.

**P9 · `check_bars` nel runner adesso.** È l'unica guardia utile sul percorso critico senza agenti: dati fermi, duplicati, prezzi incoerenti. Dopo la patch del D13, chiamarla in `toro/run.py` sulle barre arrivate dall'ultima decisione, con `market` preso da `config/broker.yaml`. Un controllo fallito diventa una riga di journal e nessun ordine.

## 6. Che cosa fare, in ordine

Si aggiunge al percorso critico della revisione precedente, senza cambiarne l'ordine.

| # | Cosa | Chi | File | Fatto quando |
|---|---|---|---|---|
| 1 | Applicare la patch del D12 e correggere `tests/test_guards.py:267` | Chi ha scritto le guardie | `toro/guards/capo.py`, `tests/test_guards.py` | `e9`: nessun APPROVE nelle prime otto righe |
| 2 | Applicare la patch del D13 | Stesso | `toro/guards/data_qa.py` | `e11`: nessun `gap` senza festività |
| 3 | P9: `check_bars` nel runner | Chi ha scritto il runner | `toro/run.py`, `tests/test_mt5_exec.py` | Un test con barre duplicate non produce ordini |
| 4 | D15: il tentativo è la configurazione | OpenCode | `toro/backtest/engine.py`, `toro/validation/trials.py` | `e12` punto b: stati identici dopo dieci esecuzioni |
| 5 | D16: i gate nel report di `toro backtest` | OpenCode | `toro/research/backtest_run.py` | `summary.md` contiene dodici righe di gate |
| 6 | Proteggere `main` (già al punto 2 della revisione precedente) | Umano | Impostazioni del repo | `gh api repos/<owner>/<repo>/branches/main --jq .protected` → `true` |

I punti 1–2 e 4–5 sono indipendenti e possono procedere in parallelo. Il punto 3 viene dopo il 2. D14 e D17 aspettano lo sblocco degli agenti (ADR-0005).

## 7. Albero dei compiti

| # | Compito | Metodo | Stato |
|---|---|---|---|
| 1 | Chi chiama il codice nuovo | `grep` sugli import | Fatto (D16) |
| 2 | Guardie contro i prompt che dichiarano di implementare | Lettura riga per riga di `capo.md`, `auditor.md`, `sentinel.md`, `data_qa.md` | Fatto (tabella §2) |
| 3 | Le guardie possono aumentare il rischio? | `e9` | Fatto (D12, D14); patch provata |
| 4 | `check_bars` su un calendario reale | `e11` con la conversione del repo | Fatto (D13); patch provata; barre del broker reale: IPOTESI |
| 5 | Filtro del testo e rilevatore | `e10` | Fatto (D17) |
| 6 | Formule statistiche | Lettura e simulazione (`e12` f) | Fatto: corrette |
| 7 | Gate sui backtest reali e semantica del trial log | `e12` a, b, d | Fatto (D15, D16) |
| 8 | Drawdown Monte-Carlo contro quello realizzato | `e12` c | Fatto: ipotesi smentita |
| 9 | Processo di unione | `gh pr view` | Fatto (verdetto, punto 9) |

## Non verificato

- Nulla su un terminale MT5 reale (sono su macOS). In particolare il calendario delle barre del broker, da cui dipende il D13.
- Nessuna chiamata a un modello: la frequenza reale con cui un agente produce rapporti malformati (D12) non è misurata. Test: 100 chiamate a `toro llm test` con il prompt di RISK e conteggio dei rapporti che `ReportModel` rifiuta.
- La frequenza dei falsi positivi di `detect_injection` su notizie vere (D17). Test: un campione di 1.000 titoli reali.

## Tentativi da aggiungere al trial log

`e12` esegue 20 backtest: la configurazione di default su BTCUSDT ed ETHUSDT, H4, 2018-01-01 → 2024-12-31, capitale 100.000, 2.190 periodi l'anno, dieci volte. È la stessa configurazione già elencata nella revisione precedente: conta come un tentativo, non venti. L'holdout dal 2025 non è stato toccato.
