# Architettura di Toro Seduto

> **Ogni trade ha una tesi. Ogni tesi ha le sue prove. Ogni prova ha un hash.**

Toro Seduto è un desk di trading organizzato come un fondo vero: un **motore deterministico** propone, **19 agenti specializzati in 9 desk** esaminano, un **capo** decide, il **codice** applica i limiti ed esegue. L'impianto riprende due sistemi agentici di pentesting:
- **ARTEX**: doppio grafo, finding legati alle prove, autonomia con freni.
- **ARTEMIS**: sotto-agenti specializzati e triage automatico dei risultati.

Lo adattiamo a un dominio in cui un errore costa soldi, non un falso positivo.

---

## 1. I tre principi

| Principio | Cosa significa | Dove vive |
|---|---|---|
| **Autorità asimmetrica** | Solo il motore crea rischio. Gli agenti possono solo togliere rischio (APPROVE · REDUCE · DELAY · VETO · EXIT) | `agents/CORE.md` legge 2 |
| **Ricevute o non è successo** | Ogni affermazione cita un `ev_id`. Ogni evidenza è salvata con hash SHA-256 e timestamp. L'AUDITOR scarta il resto | `schemas/dossier.schema.json` |
| **Doppia serratura** | I limiti di `risk.yaml` sono controllati in codice prima *e* dopo gli agenti. Un LLM non può scavalcarli | `config/risk.yaml` |

---

## 2. Livelli

| Livello | Responsabilità | Tecnologia (costo zero) |
|---|---|---|
| Ingestione | Scarica da fonti gratuite, salva il testo originale con hash SHA-256 | Terminale MT5 (pacchetto `MetaTrader5`), `ccxt`, RSS, API pubbliche ([DATA_SOURCES.md](DATA_SOURCES.md)) |
| Normalizzazione | Sanitizzazione Unicode/HTML, dedup, timestamp UTC, tier della fonte, entity linking deterministico | Python |
| Storage | Raw store, knowledge graph bitemporale, memoria episodica, trial log | DuckDB ([KNOWLEDGE_GRAPH.md](KNOWLEDGE_GRAPH.md), `kg/schema.sql`) |
| Retrieval | Lookup esatto, grafo, full-text, vettoriale; sempre filtrato per `asof` | DuckDB FTS + HNSW, embedding locali |
| Motore quant | Segnali, size e stop dalle strategie validate | Python, deterministico |
| Agenti | Analisi specialistica con tool dedicati; output JSON validato | Ollama (modelli open locali), pydantic |
| Rischio | Gate in codice prima e dopo gli agenti + agente RISK con veto | Python + LLM |
| Esecuzione | Conversione rischio → lotti, `order_check`, ordini con stop lato server; unico componente con la password di trading | MT5 Adapter, conto demo MetaTrader 5 ([MT5_INTEGRATION.md](MT5_INTEGRATION.md)) |

Il knowledge graph è il punto di incontro tra conoscenza e decisioni: gli agenti lo interrogano tramite tool deterministici (mai accesso diretto a internet), e ogni decisione vi rientra come episodio collegato agli eventi noti in quel momento.

## 3. Il desk: 19 agenti in 9 desk

```mermaid
flowchart TB
  subgraph CMD["COMMAND"]
    CAPO["CAPO<br/>orchestra e decide"]
  end
  subgraph SEC["SECURITY"]
    SENTINEL["SENTINEL<br/>injection · spoofing · integrità agenti"]
  end
  subgraph QNT["QUANT"]
    DATAQA["DATA_QA<br/>dati sporchi = no trade"]
    QUANT["QUANT<br/>è l'edge validato?"]
    STATV["STAT_VALIDATOR<br/>gate V1–V12 (offline)"]
  end
  subgraph INT["INTEL"]
    MACRO["MACRO<br/>FOMC · CPI · DXY"]
    NEWS["NEWS<br/>hack · delisting · regolatori"]
    SOCIAL["SOCIAL<br/>euforia · capitolazione"]
    ONCHAIN["ONCHAIN<br/>flussi · stablecoin"]
    DERIV["DERIV<br/>funding · OI · liquidazioni"]
  end
  subgraph MKT["MARKET"]
    REGIME["REGIME<br/>HMM · changepoint · crash"]
    MICRO["MICRO<br/>liquidità · impatto · venue"]
  end
  subgraph ADV["ADVERSARIAL"]
    RED["RED_TEAM<br/>pre-mortem"]
    AUD["AUDITOR<br/>triage delle prove"]
  end
  subgraph RSK["RISK"]
    RISK["RISK<br/>veto assoluto"]
    PORT["PORTFOLIO<br/>correlazione · HRP"]
  end
  subgraph EXE["EXECUTION"]
    EXEC["EXECUTION<br/>piano ordini"]
  end
  subgraph MEM["MEMORY"]
    JOUR["JOURNAL<br/>post-mortem"]
    RES["RESEARCHER<br/>ipotesi pre-registrate (offline)"]
  end
```

| Desk | Agenti | Modello | Domanda a cui rispondono |
|---|---|---|---|
| Command | CAPO | forte | Entriamo, con quanto e come? |
| Security | SENTINEL | veloce | Qualcuno sta manipolando i nostri input? |
| Quant | DATA_QA, QUANT, STAT_VALIDATOR | veloce / forte | I dati sono puliti? È davvero l'edge validato? L'edge è reale? |
| Intel | MACRO, NEWS, SOCIAL, ONCHAIN, DERIV | veloce | Cosa sta per succedere che il grafico non mostra? |
| Market | REGIME, MICRO | veloce | Il mercato è quello per cui l'edge è stato costruito? Possiamo entrare e uscire al prezzo previsto? |
| Adversarial | RED_TEAM, AUDITOR | forte | Perché questo trade perderà? Le prove degli altri reggono? |
| Risk | RISK, PORTFOLIO | forte / veloce | Sopravviviamo allo scenario peggiore? È una scommessa nuova o la stessa di prima? |
| Execution | EXECUTION | veloce | Qual è l'ordine più economico e sicuro? |
| Memory | JOURNAL, RESEARCHER | veloce / forte | Cosa abbiamo imparato? Qual è il prossimo edge? |

---

## 4. Doppio grafo: cosa sappiamo e cosa abbiamo deciso

Come ARTEX separa *cosa esiste* da *cosa è stato provato*, Toro Seduto separa il **mondo** dalle **decisioni**.

```mermaid
flowchart LR
  subgraph DG["Decision Graph (uno per segnale, append-only)"]
    direction TB
    S["signal<br/>(ENGINE)"]
    D["dossier"]
    R["report<br/>(per agente)"]
    C["claim"]
    V["verdict"]
    O["order"]
    F["fill"]
    X["outcome"]
    L["lesson"]
    S -->|opens| D
    D -->|dispatches| R
    R -->|asserts| C
    C -->|audited into| V
    V -->|becomes| O
    O -->|yields| F
    F -->|closes as| X
    X -->|teaches| L
  end
  subgraph MG["Market Graph (condiviso, fonte di verità)"]
    direction TB
    A["asset"]
    VN["venue"]
    E["event"]
    RG["regime"]
    ED["edge"]
    EV["evidence<br/>(sha256)"]
    A --- VN
    A --- E
    A --- RG
    ED --- RG
  end
  C -. cites .-> EV
  S -. instance of .-> ED
  R -. about .-> A
  L -. updates stats of .-> ED
```

- **Market Graph**: asset, venue, eventi, regimi, edge e il loro stato (`research → paper → live → retired`), evidenze con hash. Le relazioni e la deduplica le calcola il codice; gli agenti inviano solo osservazioni.
- **Decision Graph**: la catena completa `signal → dossier → report → claim → verdict → order → fill → outcome → lesson`. Non si cancella e non si riscrive.
- **Ancore**: ogni claim punta alle evidenze che cita, ogni segnale al suo edge, ogni lezione aggiorna le statistiche live dell'edge. Da qui il **replay**: qualsiasi decisione passata si può rieseguire esattamente con gli stessi input.

---

## 5. Il ciclo di decisione

```mermaid
sequenceDiagram
  autonumber
  participant ENG as ENGINE (codice)
  participant GATE as RISK GATE (codice)
  participant G as DATA_QA + SENTINEL
  participant I as Intel + Market + QUANT
  participant RT as RED_TEAM
  participant AU as AUDITOR
  participant RK as PORTFOLIO + RISK
  participant C as CAPO
  participant EX as EXECUTION → MT5 Adapter
  ENG->>GATE: segnale (chiusura barra 4h)
  GATE-->>ENG: pre-check risk.yaml (fallisce → stop)
  GATE->>G: apre il dossier + evidenze con hash
  G-->>C: VETO su dati sporchi / injection → stop
  G->>I: evidenze pulite (in parallelo)
  I->>RT: report
  RT->>AU: attacchi + report
  AU->>RK: solo claim con prove valide
  RK->>C: limiti, ES, stress, correlazione
  C->>GATE: decisione + size finale
  GATE-->>C: post-check risk.yaml
  C->>EX: piano ordini
  EX-->>ENG: deal MT5 → JOURNAL
```

**Trigger del ciclo** (event-driven, come il planner di ARTEX):
- `bar_close`: nuovo segnale del motore → dossier completo.
- `high_impact_news` su un simbolo in posizione → rivalutazione della posizione (solo EXIT o hold).
- `risk_event`: limite vicino, venue degradata, depeg → RISK e CAPO.
- `schedule`: JOURNAL giornaliero e settimanale, RESEARCHER settimanale.

---

## 6. Autonomia con freni

| Freno | Effetto | Config |
|---|---|---|
| Kill-switch | -2% al giorno → flat; -5% a settimana → review; -15% dal massimo → sistema OFF | `risk.yaml` |
| Governor | Max 3 nuovi trade al giorno, cooldown dopo uno stop, size dimezzata dopo 3 perdite | `risk.yaml` |
| Budget per dossier | Timeout di 180 s, max 14 chiamate LLM; oltre il budget → VETO | `routing.yaml` |
| Human-in-the-loop | Primo trade live di ogni edge e ordini oltre l'1% di rischio aspettano un umano | `risk.yaml` |
| Isolamento | Gli LLM non hanno chiavi né internet. Ricevono solo evidenze curate. Solo l'executor ha chiavi solo-trading, senza prelievo | `SECURITY.md` |
| Framing dei dati esterni | Testo esterno in `<untrusted>` + sanitizzazione Unicode/HTML + quarantena SENTINEL | `CORE.md` legge 5 |

---

## 7. Efficienza dei token

- **Prefisso in cache**: `CORE.md` + `RULES.md` sono identici per tutti gli agenti, quindi si pagano una volta e poi vengono riletti dalla cache.
- **Ruoli corti**: 200–350 token per prompt di ruolo, con soglie numeriche invece di prosa.
- **Output solo JSON**, con budget di token per ruolo.
- **Routing condizionale**: MACRO, ONCHAIN, SOCIAL e MICRO girano solo quando servono.
- **Gate economici prima**: DATA_QA e SENTINEL fermano i dossier inutili prima delle chiamate costose.
- **Bassa frequenza**: timeframe 4h, quindi gli agenti lavorano poche volte a settimana, non a ogni tick.
- **Modello giusto per il ruolo**: modello locale piccolo per i ruoli stretti, il più grande disponibile solo per i ruoli di giudizio.

---

## 8. Stack previsto
Python 3.12 su Windows, MetaTrader 5 (pacchetto `MetaTrader5` per dati ed esecuzione, MQL5 per l'Expert Advisor di parità e l'export del calendario), `ccxt` (solo dati di contesto crypto), `polars`, backtester event-driven proprio, `pydantic` (validazione degli output degli agenti), DuckDB (knowledge graph, memoria episodica, trial log), Ollama con modelli open in locale, sentence-transformers e FinBERT in locale, Docker per isolare esecutore e agenti. Nessun servizio a pagamento.

Nell'MVP sono attivi come LLM solo NEWS, DERIV e RISK; CAPO, AUDITOR, DATA_QA e SENTINEL sono implementati come regole in codice. Vedi [PLAN.md](../PLAN.md).
