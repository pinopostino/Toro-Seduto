# ADR-0005 · Gli agenti restano fermi finché il motore non supera due condizioni

Stato: Proposta · 12 dicembre 2026 · Commit di riferimento: `abb793d`

## Contesto

Il repo contiene 19 prompt, 2 schemi JSON, un knowledge graph, i provider LLM e un server MCP: 960 righe Python (`toro/kg`, `toro/llm`, `toro/mcp_server.py`). Non esiste un runtime che esegua un agente. Il motore che gli agenti dovrebbero filtrare è stato scritto oggi e non ha ancora girato su un terminale vero.

Il piano fa partire gli agenti in shadow nei giorni 31–60 (`PLAN.md:62-69`), in parallelo alla validazione della strategia.

Tre fatti:

1. **Non c'è ancora nulla da filtrare.** Gli agenti esaminano i segnali del motore. Finché il motore non fa trade in demo, girano a vuoto.
2. **I campioni non bastano.** Circa 90 trade l'anno su nove simboli (script `e2`). Un agente che blocca un trade su dieci produce 9 veti l'anno. `PLAN.md:47` dice già che dieci veti non dimostrano nulla.
3. **DERIV non si adatta all'universo.** Sette simboli su nove non hanno funding né open interest di exchange (`agents/intel/deriv.md:3`).

## Opzioni

**A. Seguire il piano:** agenti in shadow dal giorno 31.
- Pro: i dati sugli agenti cominciano ad accumularsi presto.
- Contro: sottrae tempo al percorso critico; valuta gli agenti su una strategia non ancora dimostrata; con questi numeri la valutazione non arriva a una conclusione prima di anni.

**B. Fermare gli agenti fino a due condizioni misurabili, poi partire con un solo agente e un metodo che dia abbastanza campioni.**
- Pro: tutto il lavoro va sul motore; quando gli agenti partono, c'è qualcosa da filtrare e un modo per valutarli.
- Contro: l'identità del progetto ("desk multi-agente") resta sulla carta per qualche mese.

**C. Togliere gli agenti dal progetto.**
- Pro: massima semplicità.
- Contro: butta via lavoro che può servire e l'ipotesi che il progetto vuole mettere alla prova.

## Decisione proposta

Opzione B.

**Condizioni di sblocco, entrambe:**

1. Il motore fa trade in demo da 4 settimane con parità per replay ≥ 95% (ADR-0004, affermazione 3).
2. L'affermazione 2 dell'ADR-0004 è sostenuta.

**Mentre sono fermi:**

- Nessuna modifica ad `agents/`, `schemas/`, alla sezione `pipeline` di `config/routing.yaml`, a `kg/schema.sql`.
- Nessun documento nuovo nel corpus.
- Sono ammesse solo le correzioni di sicurezza (D4 della revisione).

**Allo sblocco, in quest'ordine:**

1. Misurare la latenza: `toro llm test --tier strong` ripetuto 20 volte su un dossier di dimensione reale. Se tre agenti superano il ritardo che il backtest tollera (ADR-0003), il disegno va cambiato prima di scrivere il runtime.
2. Contare, con il backtester, i segnali al mese su un universo largo di 30–50 simboli del broker. Se sono almeno 30, costruire la valutazione su quell'universo ombra: dossier ipotetici, nessun ordine, esito misurato sulle barre successive.
3. Un solo agente, NEWS. DERIV esce dall'MVP.

## Conseguenze

- `README.md` deve dire chiaramente che oggi gli agenti non sono eseguiti.
- La roadmap di `PLAN.md` si riscrive: i giorni 31–60 diventano "prova dell'implementazione e parità in demo".
- Il server MCP e il Quant KG restano utilizzabili come strumenti per chi sviluppa. Non crescono.

## Come si verifica

- `git log --since=<data di accettazione> -- agents/ schemas/ kg/schema.sql` è vuoto fino allo sblocco.
- Le due condizioni di sblocco hanno ciascuna un report in `reports/` e una riga nel journal o nel trial log.
