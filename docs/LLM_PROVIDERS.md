# Modelli LLM: locali, API key, Claude Code

Ogni persona sceglie da sé come far girare gli agenti. I prompt non cambiano: cambia solo `config/routing.yaml` → `llm`.

## 1. Modello locale (default, costo zero)
```bat
install.bat -WithOllama      :: installa Ollama e scarica i modelli di config/routing.yaml
toro llm test                :: una chiamata di prova
```
Funziona con Ollama e con qualsiasi server locale compatibile con le API OpenAI (LM Studio, vLLM): basta un provider `openai_compatible` con `base_url: http://localhost:...`.

## 2. API key (opzionale, a pagamento)
**Anthropic**, in ordine di preferenza:
1. `ant auth login`: accesso dal browser con un account della Claude Console, nessuna chiave da copiare; il pacchetto `anthropic` la usa in automatico.
2. `toro llm set-key anthropic`: incolli la chiave senza vederla a schermo; viene salvata nel **Gestore credenziali di Windows** (o nel Portachiavi su macOS), mai in chiaro su disco.

**Altri provider** (OpenRouter, Groq, Gemini in modalità OpenAI, …): `toro llm set-key openai_compat` e imposta `base_url` nel provider `openai_compat`.

Poi assegna il provider a un livello in `config/routing.yaml`:
```yaml
llm:
  daily_budget_usd: 1.00
  tiers:
    fast:   {provider: ollama, model: "qwen3:8b"}
    strong: {provider: anthropic, model: claude-opus-5-5, effort: medium,
             fallback: {provider: ollama, model: "qwen3:14b"}}
```

| Comando | Cosa fa |
|---|---|
| `toro llm status` | Livelli, provider, credenziali (mascherate), spesa di oggi |
| `toro llm set-key <provider>` / `delete-key` | Salva o rimuove una chiave nel gestore credenziali del sistema |
| `toro llm test [--tier strong]` | Una chiamata minima: modello, token, costo, latenza |

## Protezioni
- **Tetto di spesa giornaliero** (`daily_budget_usd`): raggiunto il tetto, i provider a pagamento si fermano fino al giorno dopo (UTC) e si passa al `fallback`. La spesa è registrata in `data/llm_usage.jsonl` (escluso da git).
- **Ripiego automatico** sul modello locale se manca la chiave, se il budget è finito o se l'API non risponde.
- **Le chiavi non entrano mai** nel repo, nei log, nei messaggi di errore o nei prompt degli agenti. `toro doctor` avvisa se una chiave arriva da una variabile d'ambiente invece che dal gestore credenziali.
- Con i modelli Claude il prefisso comune (CORE + RULES + prompt di ruolo) è in **prompt cache**, quindi si paga per intero una volta sola; sui modelli che lo supportano è attivo il ripiego lato server in caso di rifiuto.

## 3. Claude Code e OpenCode come strumenti (MCP)
L'abbonamento Claude (Pro/Max) **non** può fare da motore degli agenti: Anthropic chiede che i prodotti distribuiti ad altri usino una API key e non il login di claude.ai ([documentazione dell'Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview)).

Claude Code e OpenCode possono invece **usare Toro Seduto come strumento** tramite il server MCP incluso:
```bat
claude mcp add toro -- .venv\Scripts\python.exe -m toro mcp
```
Il file `.mcp.json` nella radice del repo lo registra già per il progetto (Claude Code chiede conferma al primo avvio).

| Strumento MCP | Cosa fa |
|---|---|
| `doctor`, `kg_stats`, `corpus_manifest`, `mt5_latest_report` | Stato dell'ambiente, del grafo, del corpus, ultimo report MT5 |
| `kg_query` | Query SQL in sola lettura sul knowledge graph |
| `search_chunks` | Ricerca per parole chiave nei libri e paper convertiti |
| `get_method` | Scheda di un metodo con citazioni (fonte e pagina) |
| `review_queue`, `review_node` | Revisione umana dei nodi: accettati diventano **gold** |

Nessuno strumento MCP invia ordini. L'unico che scrive è `review_node`, da usare solo con l'approvazione esplicita di una persona.
