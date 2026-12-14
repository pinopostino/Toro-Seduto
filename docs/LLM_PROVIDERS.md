# Modelli LLM: locali, API key, Claude Code

Ogni persona sceglie da sé come far girare gli agenti. I prompt non cambiano: cambia solo `config/routing.yaml` → `llm`.

## 1. Modelli gratuiti in cloud (default, costo zero, nessun download)
Gli agenti usano a rotazione **tutti i modelli gratuiti di OpenRouter** (quelli con id che finisce in `:free`). Se un modello è lento, saturo o non risponde, si passa al successivo; dopo `max_tries` tentativi si passa a Gemini e infine a Ollama, se installato.

```bat
toro llm set-key openrouter     :: chiave gratuita da openrouter.ai/keys (oppure OPENROUTER_API_KEY nel .env)
toro llm set-key gemini         :: facoltativa, riserva: chiave gratuita da aistudio.google.com (oppure GEMINI_API_KEY)
toro llm free-models            :: elenca i modelli gratuiti disponibili oggi
toro agents test                :: fa girare NEWS, DERIV e RISK su un dossier di prova
```

Configurazione in `config/routing.yaml`:
```yaml
llm:
  tiers:
    fast:   {provider: openrouter, model: "free:*",
             fallbacks: [{provider: gemini, model: gemini-2.5-flash-lite}, {provider: ollama, model: "qwen3:8b"}]}
  agent_routing:                  # facoltativo: un modello diverso per un agente
    NEWS: {provider: openrouter, model: "free:gemma"}   # solo i modelli gratuiti con "gemma" nel nome
```

Cose da sapere sui piani gratuiti:
- **Limiti:** OpenRouter limita le richieste ai modelli gratuiti (al minuto e al giorno). Con tre agenti e una decisione ogni 4 ore si resta molto sotto.
- **Privacy:** alcuni modelli gratuiti registrano gli input o li usano per l'addestramento. Se OpenRouter risponde "No endpoints found matching your data policy", va abilitato l'uso dei modelli gratuiti nelle impostazioni privacy dell'account OpenRouter. Per questo il dossier **non contiene mai dati del conto**: niente login, server, saldo, equity o lotti, solo percentuali (controllo in `toro/agents/dossier.py`).
- **Budget:** i modelli `:free` e i provider con `free: true` non vengono conteggiati nel tetto di spesa; qualsiasi altro modello cloud sì.

## 2. Modello locale (facoltativo)
```bat
install.bat -WithOllama      :: installa Ollama e scarica i modelli della catena
```
Funziona con Ollama e con qualsiasi server locale compatibile con le API OpenAI (LM Studio, vLLM): basta un provider `openai_compatible` con `base_url: http://localhost:...`.

## 3. API key a pagamento (facoltativo)
**Anthropic**: `ant auth login`, oppure `toro llm set-key anthropic` (la chiave va nel **Gestore credenziali di Windows**, mai in chiaro su disco). Poi in `routing.yaml`:
```yaml
    strong: {provider: anthropic, model: claude-opus-5-5, effort: medium,
             fallbacks: [{provider: openrouter, model: "free:*"}]}
```

Ogni provider con `key_name: foo` legge la chiave dal gestore credenziali (`toro llm set-key foo`) oppure dalla variabile `FOO_API_KEY` (anche nel file `.env`).

| Comando | Cosa fa |
|---|---|
| `toro llm status` | Livelli, provider, credenziali (mascherate), spesa di oggi |
| `toro llm set-key <provider>` / `delete-key` | Salva o rimuove una chiave nel gestore credenziali del sistema |
| `toro llm test [--tier strong]` | Una chiamata minima: modello, token, costo, latenza |
| `toro llm free-models [--refresh]` | Modelli gratuiti nella rotazione (cache di 24 ore in `data/`) |
| `toro agents list` / `toro agents test` | Agenti attivi e catena di modelli / prova su un dossier sintetico |

## Protezioni
- **Tetto di spesa giornaliero** (`daily_budget_usd`): raggiunto il tetto, i provider a pagamento si fermano fino al giorno dopo (UTC) e si passa al `fallback`. La spesa è registrata in `data/llm_usage.jsonl` (escluso da git).
- **Ripiego automatico** lungo la catena `fallbacks` se manca la chiave, se il budget è finito o se l'API non risponde.
- **Le chiavi non entrano mai** nel repo, nei log, nei messaggi di errore o nei prompt degli agenti. `toro doctor` avvisa se una chiave arriva da una variabile d'ambiente invece che dal gestore credenziali.
- Con i modelli Claude il prefisso comune (CORE + RULES + prompt di ruolo) è in **prompt cache**, quindi si paga per intero una volta sola; sui modelli che lo supportano è attivo il ripiego lato server in caso di rifiuto.

## 4. Claude Code e OpenCode come strumenti (MCP)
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
