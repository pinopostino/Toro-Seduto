# Toro Seduto

**Desk di trading multi-agente in cui ogni decisione conserva le sue prove.**

[![CI](https://github.com/pinopostino/Toro-Seduto/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/pinopostino/Toro-Seduto/actions/workflows/ci.yml)
![Phase](https://img.shields.io/badge/phase-MVP%20design-555)
![Mode](https://img.shields.io/badge/mode-paper%20%2F%20shadow-555)
![Cost](https://img.shields.io/badge/running%20cost-zero-555)

[Architettura](docs/ARCHITECTURE.md) · [Knowledge Graph](docs/KNOWLEDGE_GRAPH.md) · [Agenti](agents/) · [Regole](knowledge/RULES.md) · [MetaTrader 5](docs/MT5_INTEGRATION.md) · [Setup MT5](docs/SETUP_MT5.md) · [Modelli LLM](docs/LLM_PROVIDERS.md) · [Fonti dati](docs/DATA_SOURCES.md) · [Libreria di ricerca](docs/research/LIBRARY.md) · [Piano](PLAN.md) · [Sicurezza](SECURITY.md)

---

## Cos'è

Toro Seduto è un sistema di trading sistematico per **MetaTrader 5** in cui un **motore quantitativo deterministico** genera segnali da strategie validate statisticamente, e un gruppo di **agenti LLM specializzati** li esamina prima che diventino ordini.

Gli agenti non generano trade e non possono aumentare l'esposizione: possono solo approvare, ridurre, rinviare o bloccare. Il rischio è governato da limiti scritti nel codice, non nei prompt.

## Principi di progettazione

| Principio | Implementazione |
|---|---|
| Il motore propone, gli agenti filtrano | Autorità asimmetrica: solo il motore crea rischio; gli agenti possono solo ridurlo (`agents/CORE.md`) |
| Ogni affermazione ha una prova | Ogni claim cita un'evidenza con hash e timestamp; le affermazioni senza prova vengono scartate (AUDITOR) |
| Conoscenza curata, non "tutto internet" | Knowledge graph temporale con provenienza, affidabilità della fonte e query point-in-time |
| L'LLM orchestra, il codice calcola | Ogni numero rilevante viene da tool deterministici; gli output degli agenti sono JSON validati da schema |
| Doppia serratura sul rischio | `config/risk.yaml` controllato prima e dopo gli agenti; kill-switch, governor, approvazione umana sopra soglia |
| Valutazione onesta | Gate statistici sulle strategie (Deflated Sharpe, PBO, CV purgata); shadow mode e ablation sugli agenti contro una baseline solo quant |
| Tutto provato su MetaTrader 5 | Backtest con i costi reali del broker, test di parità nello Strategy Tester, conto demo prima del reale |
| Costo zero di default | API gratuite, modelli open in locale (Ollama), storage embedded (DuckDB); API key a pagamento opzionali, con tetto di spesa |

## Architettura

```mermaid
flowchart LR
  SRC["Fonti gratuite<br/>mercato · macro · news · on-chain"] --> ING["Ingestione<br/>sanitizzazione · dedup · hash"]
  ING --> KG["Knowledge Graph<br/>temporale"]
  SRC --> ENG["Motore quant"]
  ENG --> G1["Risk gate<br/>(codice)"]
  G1 --> AG["Agenti specializzati"]
  KG --> AG
  AG --> AUD["Audit delle prove"]
  AUD --> RISK["RISK<br/>veto assoluto"]
  RISK --> DEC["Decisione"]
  DEC --> G2["Risk gate<br/>(codice)"]
  G2 --> EXE["MT5 Adapter<br/>conto demo"]
  EXE --> MEM["Memoria episodica"]
  MEM --> KG
```

Il dettaglio dei livelli, del doppio grafo e del ciclo di decisione è in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Agenti

L'architettura completa prevede 19 agenti in 9 desk. L'MVP ne attiva 3; gli altri entrano uno alla volta, ciascuno solo dopo aver dimostrato in shadow mode di aggiungere valore.

| Desk | Agenti | Stato |
|---|---|---|
| Intel | NEWS | **MVP** |
| Intel | DERIV | **MVP** |
| Risk | RISK | **MVP** |
| Command | CAPO | MVP, come regole in codice |
| Adversarial | AUDITOR | MVP, come regole in codice |
| Quant | DATA_QA | MVP, come regole in codice |
| Security | SENTINEL | MVP, come regole in codice |
| Intel | MACRO, SOCIAL, ONCHAIN | Pianificato |
| Market | REGIME, MICRO | Pianificato |
| Quant | QUANT, STAT_VALIDATOR | Pianificato |
| Adversarial | RED_TEAM | Pianificato |
| Risk | PORTFOLIO | Pianificato |
| Execution | EXECUTION | Pianificato |
| Memory | JOURNAL, RESEARCHER | Pianificato |

Ogni prompt segue lo stesso formato: missione, input, playbook con soglie numeriche, fonti in letteratura, errori da evitare, output JSON tipizzato.

## Struttura del repository

```
agents/                 prompt degli agenti: CORE.md condiviso + un file per ruolo, per desk
knowledge/RULES.md      regole distillate dalla letteratura, ciascuna con le sue fonti
kg/schema.sql           knowledge graph di mercato, temporale (DuckDB)
kg/quant_schema.sql     knowledge graph quantitativo: concetti, metodi, evidenze, competenze
kg/corpus_manifest.yaml libri e paper gratuiti da convertire (lotto 1)
toro/                   pacchetto Python e CLI `toro`
config/
  risk.yaml             limiti di rischio, kill-switch, governor, human-in-the-loop
  routing.yaml          agenti attivi, pipeline, modelli, budget
  broker.yaml           connessione MT5, simboli, magic number, ordini
  strategy.yaml         registro delle strategie (research → paper → live → retired)
schemas/                JSON schema di dossier e report degli agenti
docs/
  ARCHITECTURE.md       architettura a livelli
  KNOWLEDGE_GRAPH.md    modello dei dati, ingestione, retrieval ibrido, memoria episodica
  MT5_INTEGRATION.md    collegamento a MetaTrader 5, modalità di test, rischio → lotti
  LLM_PROVIDERS.md      modelli locali, API key, tetto di spesa, server MCP
  DATA_SOURCES.md       fonti dati gratuite e loro utilizzo
  research/LIBRARY.md   93 paper e libri gratuiti, ciascuno collegato all'agente che lo usa
  research/SKILLS.md    competenze richieste dalle società quantitative (18 annunci)
install.bat, install.ps1, install.sh   installazione con un comando
PLAN.md                 MVP, valutazione degli agenti, roadmap 30/60/90 giorni
```

## Installazione

Windows (necessario per MetaTrader 5):

```bat
git clone https://github.com/pinopostino/Toro-Seduto.git
cd Toro-Seduto
install.bat                          :: base + MetaTrader 5
install.bat -WithKG -WithOllama      :: + conversione PDF, embedding e modelli locali
.venv\Scripts\activate
toro doctor
```

Linux/macOS (solo ricerca e knowledge graph): `./install.sh --with-kg --with-ollama`.

| Comando | Cosa fa |
|---|---|
| `toro doctor [--mt5]` | Controlla Python, pacchetti, configurazione, MetaTrader 5, Ollama, knowledge graph |
| `toro mt5 check` | Diagnostica in sola lettura del conto e dei simboli MT5 |
| `toro mt5 history` | Scarica lo storico H4/D1 chiuso da MT5 (orari convertiti in UTC) |
| `toro run` | Motore in prova: decide e registra, **non invia ordini** |
| `toro run --demo [--loop]` | Motore su conto **demo**: invia ordini con stop lato server (rifiuta i conti reali) |
| `toro journal` | Ultime decisioni del motore |
| `toro risk-reset` | Riattiva il trading dopo un kill-switch (decisione umana) |
| `toro kg init` / `toro kg stats` | Crea il knowledge graph / mostra il numero di righe per tabella |
| `toro models pull` | Scarica i modelli locali indicati in `config/routing.yaml` |
| `toro llm status` / `set-key` / `test` | Provider LLM, chiavi nel gestore credenziali del sistema, chiamata di prova |
| `toro kg fetch` / `convert` / `ingest` | Scarica libri e paper gratuiti, li converte in Markdown, li carica nel grafo |
| `toro kg sources` / `toro kg search "testo"` | Documenti caricati / ricerca nei libri e paper con fonte e pagina |
| `toro kg viz` | Vista interattiva del knowledge graph nel browser |
| `toro mcp` | Server MCP per Claude Code e OpenCode (vedi [LLM_PROVIDERS.md](docs/LLM_PROVIDERS.md)) |
| `toro repo check` | Verifica citazioni, prompt, routing e schemi |

## Strategia iniziale

`TSMOM_VT_v0`: momentum time-series multi-orizzonte su un universo multi-asset di MetaTrader 5 (crypto, indici, oro, petrolio, forex), timeframe H4, volatility targeting, filtro di regime, stop basati su ATR, Kelly frazionario. È la strategia con più evidenza in letteratura (regole E1–E3 in [RULES.md](knowledge/RULES.md)). Stato: ricerca. Passa a paper trading solo dopo aver superato i gate di validazione V1–V12.

## Stato del progetto

MVP del motore pronto per il **test su conto demo** (agenti spenti): segnali, sizing, limiti di rischio, kill-switch, adapter degli ordini e runner, verificati con un MetaTrader simulato nei test. Da fare: backtest e gate statistici della strategia, primo collaudo su un terminale MT5 reale, agenti in shadow mode. Roadmap in [PLAN.md](PLAN.md).

```bash
python scripts/check_repo.py   # verifica citazioni, prompt, routing e schemi
```

## Disclaimer

Progetto di ricerca. Il trading comporta il rischio di perdere l'intero capitale investito. Risultati passati o simulati non garantiscono risultati futuri. Questo repository non costituisce consulenza finanziaria.
