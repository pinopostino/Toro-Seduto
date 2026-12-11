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
