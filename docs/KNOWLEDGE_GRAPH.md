# Knowledge Graph temporale

Il knowledge graph (KG) è la memoria del desk: tiene in un'unica struttura le entità del mercato, gli eventi che le riguardano, le relazioni tra loro e le decisioni prese. Gli agenti non leggono "tutto internet": interrogano il KG, che contiene solo conoscenza curata, con fonte, timestamp e affidabilità.

## 1. Requisiti

| Requisito | Perché |
|---|---|
| **Bitemporale** | Ogni fatto ha due tempi: quando è vero nel mondo (`valid_from`/`valid_to`) e quando l'abbiamo saputo (`recorded_at`). Solo così un backtest può chiedere "cosa sapevamo il 12/03 alle 16:00" senza look-ahead |
| **Append-only** | Un fatto smentito non si cancella: si chiude (`valid_to`) e si registra il fatto nuovo. La storia resta ricostruibile |
| **Provenienza** | Ogni fatto punta all'evidenza che lo prova (fonte, URL, hash SHA-256, tier di affidabilità) |
| **Confidenza** | Ogni fatto estratto ha un punteggio; sotto soglia non entra nel grafo ma resta nel livello raw |
| **Costo zero** | Embedded, nessun server a pagamento |

## 2. Modello dei dati

```mermaid
erDiagram
  ENTITY ||--o{ RELATION : "src / dst"
  ENTITY ||--o{ EVENT_ENTITY : "coinvolta in"
  EVENT ||--o{ EVENT_ENTITY : "riguarda"
  EVENT }o--|| EVIDENCE : "provato da"
  RELATION }o--|| EVIDENCE : "provato da"
  SOURCE ||--o{ EVIDENCE : "pubblica"
  EPISODE }o--o{ EVENT : "considerava"
  EPISODE ||--o{ LESSON : "insegna"
```

**Entità** (tipi chiusi): `asset`, `venue`, `issuer` (progetto/emittente), `regulator`, `person`, `stablecoin`, `macro_indicator`, `edge` (strategia).

**Relazioni** (tipi chiusi, ognuna con validità temporale): `listed_on(asset, venue)`, `issued_by(asset, issuer)`, `pegged_to(stablecoin, asset)`, `regulates(regulator, venue|issuer)`, `party_to(entity, legal_case)`, `unlock_schedule(asset, date, amount)`, `correlated_with(asset, asset, window)`.

**Eventi** (tassonomia chiusa, la stessa dell'agente NEWS): `EXPLOIT`, `INSOLVENCY`, `DELIST`, `LIST`, `REGULATORY`, `ETF_FLOW`, `UNLOCK`, `OUTAGE`, `FORK`, `MACRO_RELEASE`, `DEPEG`. Ogni evento ha `event_time`, `recorded_at`, entità coinvolte, severità, direzione attesa ed evidenze.

**Episodi**: un episodio è una decisione del desk (un dossier). È collegato agli eventi che erano noti in quel momento, ai verdetti degli agenti e all'esito. È la memoria episodica.

## 3. Pipeline di ingestione

```mermaid
flowchart LR
  A["Fonti gratuite<br/>(RSS, API pubbliche)"] --> B["Raw store<br/>testo originale + hash"]
  B --> C["Sanitizzazione<br/>Unicode, HTML, injection"]
  C --> D["Normalizzazione<br/>dedup, timestamp UTC, tier fonte"]
  D --> E["Entity linking<br/>deterministico: dizionari di ticker,<br/>registro venue, alias"]
  E --> F["Estrazione eventi<br/>LLM locale → JSON tipizzato<br/>validato da schema"]
  F --> G{"confidenza ≥ soglia<br/>e fonte ≥ T3?"}
  G -- sì --> H["KG: event, relation"]
  G -- no --> I["Resta solo nel raw store"]
  H --> J["Indici: full-text,<br/>vettoriale, grafo"]
```

Regole:
1. **Il deterministico prima dell'LLM.** Ticker, venue e date si riconoscono con dizionari e regex. L'LLM estrae solo il *tipo di evento* e i suoi attributi, in un JSON validato da schema.
2. **Una storia = un evento.** Articoli diversi sulla stessa notizia vengono fusi in un unico evento con più evidenze (dedup su entità + tipo + finestra temporale + similarità del testo).
3. **I fatti strutturali hanno fonti strutturali.** Listing, sblocchi e peg arrivano da API (exchange, DefiLlama), non da articoli di giornale.
4. **Contraddizioni.** Un fatto nuovo che smentisce uno vecchio chiude il vecchio (`valid_to`) e non lo sovrascrive.

## 4. Retrieval ibrido

Ogni agente interroga il KG con un tool deterministico, che restituisce evidenze con `ev_id` già pronte per il dossier.

| Modalità | Quando | Implementazione |
|---|---|---|
| **Lookup esatto** | "Eventi di tipo UNLOCK per SOL nei prossimi 7 giorni" | SQL sulle tabelle |
| **Grafo** | "Exchange su cui è quotato l'asset X ed eventi su quegli exchange" | Join ricorsive (vicinato a 1–2 salti) |
| **Keyword** | Nomi propri, codici, termini esatti | Indice full-text (BM25) di DuckDB |
| **Vettoriale** | "Notizie simili a questa", "episodi simili a questo" | Embedding locali + indice HNSW di DuckDB |

Tutte le query hanno un parametro obbligatorio `asof`: si vede solo ciò che era `recorded_at ≤ asof`. I risultati delle quattro modalità vengono fusi (reciprocal rank fusion) e tagliati a un budget di token per agente.

## 5. Memoria episodica

- **Livello 1: episodio.** Ogni dossier diventa un episodio con un riassunto di 100 parole, i verdetti, l'esito in R e gli eventi noti in quel momento.
- **Livello 2: settimana.** Il JOURNAL riassume gli episodi della settimana: errori ricorrenti, precisione dei veti.
- **Livello 3: regime.** Un riassunto per ogni fase di mercato (trend, laterale, crisi): cosa ha funzionato e cosa no.

Recupero: per un nuovo dossier si cercano i k episodi più simili (stesso asset o cluster, stesso regime, embedding del contesto). Agli agenti va solo il riassunto, mai il replay integrale. Con pochi trade all'anno le analogie sono fragili: un episodio simile è un indizio, non una regola.

## 6. Tecnologia

**Scelta: grafo bitemporale su DuckDB** (`kg/schema.sql`): un solo file locale, SQL per le query point-in-time, estensioni full-text e vettoriale, costo zero, nessun server.

Alternativa valutata: Graphiti (open source, bitemporale) con FalkorDB o Neo4j. È più potente sull'estrazione automatica, ma richiede un database server e usa l'LLM su ogni documento, il che costa troppo in calcolo con modelli locali. Lo riconsideriamo se il volume di entità cresce oltre quello che DuckDB gestisce bene.

---

# Quant Knowledge Graph

Secondo livello dello stesso database: non *cosa succede nel mercato*, ma *come si fa analisi quantitativa*. Contiene concetti, metodi (con formula, parametri, ipotesi ed errori tipici), fenomeni, risultati empirici, errori metodologici e competenze, ognuno collegato alla pagina esatta della fonte. Schema: `kg/quant_schema.sql`.

## Nodi e relazioni

| Nodo | Esempio | Scheda |
|---|---|---|
| `concept` | Clustering della volatilità | Definizione |
| `method` | HAR-RV, Deflated Sharpe, HRP | Formula LaTeX, parametri, input/output, ipotesi, failure mode, funzione che lo implementa |
| `phenomenon` | Momentum time-series | Descrizione, classi di asset |
| `claim` | "TSMOM ha Sharpe positivo su 58 futures, 1985–2009" | Effetto, campione, periodo, frequenza, replicato sì/no |
| `pitfall` | Look-ahead bias | Come si rileva, come si mitiga |
| `skill` | Econometria delle serie storiche | Livello, quante volte è richiesta negli annunci ([SKILLS.md](research/SKILLS.md)) |

Relazioni: `estimates`, `assumes`, `extends`, `alternative_to`, `special_case_of`, `supports`, `contradicts`, `replicates`, `requires_skill`, `prerequisite_of`, `affects`, `mitigates`, `used_by_agent`, `implemented_in`.

## Umano + AI: livelli di fiducia

| Livello | Chi lo produce | Chi lo usa |
|---|---|---|
| **gold** | Estratto dall'AI e verificato da un umano (coda `q_review`) | Agenti, documentazione, codice |
| **silver** | Estratto dall'AI con citazione e confidenza ≥ soglia | Agenti (citando la fonte) |
| **bronze** | Proposto, non ancora controllato | Nessuno |

## Pipeline

1. **Selezione**: `kg/corpus_manifest.yaml`, solo fonti gratuite e legali, guidata dalle competenze richieste.
2. **Download** in `corpus/` (escluso da git; i file non vengono ridistribuiti).
3. **Conversione**, scegliendo la via più fedele:
   - arXiv: versione HTML o sorgente LaTeX, formule esatte, nessun OCR;
   - libri online: HTML;
   - PDF nativi: Docling in locale (testo, tabelle, formule);
   - scansioni: OCR in locale.
4. **Controllo qualità**: pagine, quota di testo corrotto, resa delle formule.
5. **Chunking per struttura**: sezione, definizione, teorema, equazione, tabella, con pagina di origine.
6. **Estrazione** in JSON tipizzato, validato da schema; deduplica dei sinonimi; le contraddizioni restano entrambe con il loro contesto.
7. **Revisione umana** dei nodi principali (gold).
8. **Indici**: full-text, vettoriale, grafo.
9. **Benchmark** (`q_benchmark`): domande con risposta e pagina verificate, per misurare se le risposte migliorano con il grafo.

## Conversione veloce, poi profonda

| Passata | Strumento | Velocità | Cosa estrae | Quando |
|---|---|---|---|---|
| **Fast** (`toro kg convert`) | pypdfium2 (testo dei PDF), parser HTML della libreria standard | Secondi per un libro di 800 pagine | Testo con numeri di pagina | Sempre, subito: tutto il corpus diventa cercabile |
| **Deep** (`toro kg convert --deep`) | Docling in locale | Minuti per libro su CPU | Struttura, titoli, tabelle; formule con `--formulas` | Dopo, in background, in parallelo (`--workers`), riprende da dove si era fermata |

Ottimizzazioni: OCR acceso solo dove il controllo qualità segnala testo mancante (`needs_ocr`), documenti già convertiti saltati, un documento difettoso non blocca il lotto, `ingest` usa la versione deep quando esiste. Per i paper arXiv viene scaricato anche il sorgente LaTeX, per avere le formule esatte nella fase di estrazione.

## Vista grafica
`toro kg viz` genera `data/kg_view.html` e lo apre nel browser: nodi colorati per tipo (fonti, competenze, metodi, concetti, risultati, errori metodologici), bordo spesso per i nodi gold, ricerca, scheda completa al clic. Finché l'estrazione non ha prodotto nodi, mostra fonti e competenze.

## Interfacce
- **Claude Code / OpenCode**: server MCP (`toro mcp`) con ricerca, schede e revisione dei nodi, vedi [LLM_PROVIDERS.md](LLM_PROVIDERS.md).
- **Agenti**: tool come `get_method("har_rv")` restituiscono una scheda compatta (formula, ipotesi, errori, fonti) invece di testo grezzo.
- **Umani**: una pagina wiki per metodo generata dal grafo e un percorso di studio ordinato per prerequisiti.
