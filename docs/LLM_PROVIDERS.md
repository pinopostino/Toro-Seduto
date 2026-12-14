# Modelli LLM: locali, API key, Claude Code

Ogni persona sceglie da sé come far girare gli agenti. I prompt non cambiano: cambia solo `config/routing.yaml` → `llm`.

## 1. Più fornitori gratuiti insieme (default, costo zero, nessun download)
Nessun piano gratuito è illimitato: ognuno ha tetti al minuto e al giorno. Per non restare mai senza modello, ogni livello (`fast`, `strong`) ha un **pool** di più fornitori:

| Ordine | Fornitore | Costo | Chiave |
|---|---|---|---|
| pool | OpenRouter, tutti i modelli `:free` a rotazione | gratis | openrouter.ai/keys |
| pool | Groq, tre modelli diversi (ognuno ha la sua quota) | gratis | console.groq.com/keys |
| pool | Gemini (Google AI Studio) | gratis | aistudio.google.com |
| pool | NVIDIA API catalog, due modelli (Nemotron, Kimi) | gratis per prototipi, con limiti al minuto | build.nvidia.com |
| riserva | DeepSeek | a pagamento, pochi centesimi al giorno, fermato dal tetto `daily_budget_usd` | platform.deepseek.com |
| riserva | Ollama in locale | gratis | nessuna |

Come funziona:
- ogni agente parte da un fornitore diverso del pool, così il carico si divide;
- un fornitore o un modello che risponde 429 (quota finita), va in timeout o restituisce una risposta vuota finisce in fondo alla coda per un'ora (due per i singoli modelli OpenRouter); lo stato è in `data/llm_free_health.json`;
- un fornitore senza chiave viene saltato, quindi basta una chiave per partire; più chiavi = più capacità;
- i nomi dei modelli scritti `pick:a,b,c` vengono scelti dalla lista `/models` del fornitore (primo che contiene `a`, poi `b`...), così un modello rinominato o ritirato non blocca niente.

```bat
toro llm set-key openrouter     :: oppure OPENROUTER_API_KEY nel .env
toro llm set-key groq           :: oppure GROQ_API_KEY
toro llm set-key gemini         :: oppure GEMINI_API_KEY
toro llm set-key nvidia         :: oppure NVIDIA_API_KEY
toro llm set-key deepseek       :: facoltativa, a pagamento: oppure DEEPSEEK_API_KEY
toro llm status                 :: pool, riserve e chiavi presenti
toro agents test                :: prova completa su un dossier sintetico
```

Cose da sapere:
- **Privacy:** alcuni piani gratuiti registrano gli input o li usano per l'addestramento. Se OpenRouter risponde "No endpoints found matching your data policy", va abilitato l'uso dei modelli gratuiti nelle impostazioni privacy dell'account. Il dossier **non contiene mai dati del conto** (niente login, server, saldo, equity o lotti; controllo in `toro/agents/dossier.py`).
- **Budget:** i modelli `:free` e i provider con `free: true` non vengono conteggiati; DeepSeek sì, con un prezzo prudente in `price_per_mtok`.
- I limiti dei piani gratuiti cambiano spesso: a dicembre 2026 Cerebras e GitHub Models risultano senza piano gratuito permanente e non sono inclusi.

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
