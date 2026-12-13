# ADR-0006 · La decisione finale è una funzione che non può salire

Stato: Proposta · 12 dicembre 2026 · Commit di riferimento: `519da51` · Difetti collegati: D12 e D14 della [revisione di guardie e validazione](../reviews/2026-12-12-guards-validation-review.md)

## Contesto

Il principio del progetto è che gli agenti possono solo ridurre il rischio. `toro/guards/capo.py` lo realizza con sette regole applicate in ordine, prese da `agents/command/capo.md:10-16`, dopo che `toro/guards/auditor.py` ha trasformato in astensione i rapporti non validi.

Lo script `e9` mostra che il principio non regge:

- un veto di RISK con un claim di 161 caratteri, con la confidenza scritta `85` o con il verdetto `VETO.` diventa astensione, e la decisione è APPROVE a dimensione piena;
- un rapporto di RISK assente dà invece VETO;
- un dossier senza `asof` annulla tutti i veti;
- un verdetto non riconosciuto vale come approvazione;
- VETO e DELAY sono restituiti insieme a una `final_size` positiva.

La causa comune è il modo in cui la regola è scritta: un elenco ordinato di casi, dove tutto ciò che non corrisponde a un caso scende fino all'ultima riga, "altrimenti APPROVE". Ogni caso dimenticato è un'apertura.

## Opzioni

**A. Correggere i casi uno per uno.** È la patch del D12: i gate con rapporto non valido o verdetto sconosciuto valgono come mancanti; VETO e DELAY restituiscono dimensione zero.
- Pro: una quindicina di righe, già provata su una copia, un solo test da aggiornare.
- Contro: la forma resta un elenco di casi. Il prossimo caso dimenticato torna ad aprire.

**B. Riscrivere la decisione come funzione monotòna.** Ogni rapporto diventa un fattore fra 0 e 1. La dimensione finale è `engine_size` per il prodotto dei fattori. Non esiste una riga "altrimenti".
- Pro: la proprietà "aggiungere un rapporto, o rompere quello di un gate, non aumenta mai la dimensione" vale per costruzione e si verifica con un solo test su rapporti generati a caso.
- Contro: cambia il significato di due regole di `capo.md` (la 3 e la 6), che oggi fissano la dimensione a metà invece di moltiplicarla. Il prompt va riscritto di conseguenza.

**C. Lasciare tutto com'è finché gli agenti restano fermi (ADR-0005).**
- Pro: nessun lavoro adesso.
- Contro: il codice è su `main` con 35 test verdi e sembra pronto. Chi lo collegherà erediterà il difetto senza saperlo.

## Decisione proposta

Opzione A subito, opzione B prima di collegare `decide` a un ordine.

**Tabella dei fattori dell'opzione B:**

| Rapporto | Agente gate (DATA_QA, SENTINEL, RISK) | Altro agente |
|---|---|---|
| APPROVE, ABSTAIN | 1 | 1 |
| REDUCE(x) | x | x |
| VETO | 0 | 0 se confidenza ≥ 0,6, altrimenti 0,5 |
| DELAY(n) | 0 per n barre | 0 per n barre |
| assente, non valido per l'auditor, verdetto sconosciuto | 0 | 1 |
| RED_TEAM con attacco più forte p × perdita ≥ 0,5 non confutato | — | 0,5 |

Regole di contorno:

1. Se il prodotto è sotto 0,25 la dimensione è 0 (soglia dei costi, come oggi).
2. `decide` restituisce `final_size` 0 ogni volta che non va inviato un ordine.
3. L'auditor non sovrascrive il verdetto: aggiunge `invalidated: true` e lascia a `decide` la scelta del fattore.
4. Senza `asof` nel dossier `audit` solleva un errore: è un difetto di chi costruisce il dossier, non dei rapporti.
5. L'attacco di RED_TEAM si legge da `attacks[strongest]`, come dice `agents/adversarial/red_team.md`.

## Conseguenze

- `agents/command/capo.md` §2 si riscrive come tabella dei fattori. È una modifica ad `agents/`, quindi segue le condizioni di sblocco dell'ADR-0005.
- I test "caso per caso" di `tests/test_guards.py` restano come esempi; la garanzia la dà il test di proprietà.
- Un agente gate che sbaglia formato blocca il trade. Con un modello locale piccolo può succedere spesso: il numero va misurato prima dello sblocco (vedi "Non verificato" nella revisione), perché un RISK che blocca il 30% dei trade per errori di formato cancella il vantaggio che dovrebbe proteggere.

## Come si verifica

- Subito: `python docs/reviews/2026-12-12-evidence/e9_guards_fail_open.py` non stampa APPROVE nelle prime otto righe.
- Dopo l'opzione B: un test che genera 10.000 insiemi di rapporti a caso (verdetti validi, non validi, mancanti) e controlla due proprietà. La prima: `final_size > 0` solo con verdetto APPROVE o REDUCE. La seconda: per ogni insieme, aggiungere un rapporto qualsiasi, o rendere non valido il rapporto di un agente gate, dà una `final_size` minore o uguale. Per gli altri agenti un rapporto non valido vale 1 per scelta: scartare un veto senza prove è il compito dell'auditor.
