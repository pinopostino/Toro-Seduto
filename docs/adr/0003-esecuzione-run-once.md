# ADR-0003 · Un passaggio per volta, lanciato dal sistema, con sei garanzie in più

Stato: Proposta · 12 dicembre 2026 · Commit di riferimento: `abb793d` · Difetti collegati: D6 della [revisione](../reviews/2026-12-12-architecture-review.md)

## Contesto

Il runner esiste (`toro/run.py`). `run_once` fa un passaggio; `run_loop` lo ripete ogni minuto. Fa già bene le cose principali:

- rilegge le posizioni dal broker a ogni passaggio, quindi dopo un riavvio riparte dalla verità (`run.py:84`);
- elabora ogni barra chiusa una volta sola per simbolo (`run.py:113-116`);
- rifiuta i conti non demo (`run.py:71-72`);
- ogni ordine parte con lo stop sul server, che viene solo stretto (`toro/mt5/adapter.py:87-108`);
- ogni decisione va nel journal.

Il sistema gira su un PC Windows che può essere spento, riavviato o disconnesso. Sei casi non sono coperti (tabella del D6 nella revisione): due processi insieme, eccezione a metà passaggio, file di stato corrotto o cancellato, ingresso in ritardo, tre ordini rifiutati che chiudono tutto, cooldown che partono dal momento in cui il deal viene visto.

Resta da decidere *come* il runner viene tenuto in vita.

## Opzioni

**A. `toro run --demo --loop`**, un processo sempre acceso.
- Pro: esiste già; reagisce entro un minuto.
- Contro: se il processo muore nessuno lo riavvia; il ciclo ingoia ogni eccezione e riprova all'infinito (`run.py:208-209`); dopo un riavvio del PC va rilanciato a mano.

**B. `toro run --demo` senza `--loop`**, lanciato ogni 5 minuti dall'Utilità di pianificazione di Windows.
- Pro: esiste già; nessuno stato in memoria; il riavvio del PC non richiede nulla; ogni passaggio è indipendente e il suo codice d'uscita è visibile al sistema.
- Contro: fino a 5 minuti di ritardo dopo la chiusura della barra; serve un blocco contro i passaggi sovrapposti.

**C. Expert Advisor dentro MT5** che chiama Python.
- Pro: scatta esattamente alla nuova barra.
- Contro: un secondo linguaggio e un canale di comunicazione da mantenere.

## Decisione proposta

Opzione B come modo normale di esercizio. `--loop` resta per le prove a mano.

Sei garanzie da aggiungere al runner:

1. **Una sola istanza.** Un file di lock preso all'inizio di `run_once` e rilasciato alla fine. Un secondo processo esce subito con un codice d'uscita diverso da zero. Un lock più vecchio di 10 minuti viene segnalato nel journal e sostituito.
2. **Stato salvato dopo ogni simbolo, in modo atomico.** Scrittura su file temporaneo e `os.replace`. Un'eccezione sul simbolo N non fa perdere ciò che è stato deciso sui precedenti e non impedisce di elaborare i successivi.
3. **Lo stato non è l'unica memoria del kill-switch.** Ogni attivazione e ogni `risk-reset` vanno nel journal. All'avvio, se `state.json` manca o è illeggibile, il runner ricostruisce dal journal l'ultimo kill attivo e il picco dell'equity; se non ci riesce, parte con il kill attivo e chiede `toro risk-reset`.
4. **Limite sull'età della barra.** Un ingresso parte solo se la barra si è chiusa da meno di 15 minuti (valore in `broker.yaml`). Oltre, il runner gestisce uscite e stop e registra `skip: stale bar`. Il lunedì la prima barra dopo il weekend non è "vecchia": l'età si conta dal primo tick dopo la riapertura.
5. **Prima le uscite, poi gli ingressi.** Due giri sull'universo, così una posizione chiusa libera il suo posto prima che il gate conti le posizioni.
6. **Rifiuti e guasti sono cose diverse.** Un `order_send` rifiutato dal broker (mercato chiuso, stop non valido, requote ripetuto) è registrato e non conta verso `max_consecutive_api_errors`. Contano solo le chiamate che non ricevono risposta. Al raggiungimento della soglia il runner smette di aprire posizioni e scrive un allarme. Non chiude tutto: se l'API non risponde non può farlo, e le posizioni sono protette dallo stop sul server. `config/risk.yaml:29` va riscritto di conseguenza.

In più, per `update_from_deals` (`toro/risk/gate.py:68-83`): i cooldown partono dall'orario del deal convertito in UTC, non dal momento in cui il runner lo vede. Il parametro `server_to_utc`, oggi inutilizzato, serve a questo.

## Conseguenze

- Con il PC spento le posizioni sono protette solo dallo stop sul server. Uscita a tempo e uscita per inversione del voto scattano al riavvio. Il journal mostra il buco, e la parità per replay (ADR-0004) esclude quelle barre.
- Il ritardo fra chiusura della barra e ordine è al massimo di 5 minuti più il tempo di calcolo. Va misurato dal journal e inserito nel backtest come slittamento.
- Nessun servizio da installare: basta un'attività pianificata. Il comando esatto va in `docs/SETUP_MT5.md`.

## Come si verifica

Tutti con `tests/fake_mt5.py`, in CI:

- Due `run_once` concorrenti: la seconda esce senza chiamare `order_send`.
- Finto MT5 che fallisce sul secondo simbolo: il primo risulta elaborato e salvato; il terzo viene elaborato.
- `state.json` troncato: il runner riparte dal journal, o con il kill attivo.
- Barra chiusa da 3 ore: nessun ingresso; stop aggiornati.
- Tre rifiuti consecutivi: nessuna chiamata a `close`, nessun kill.
- Tre chiamate senza risposta: nessun nuovo ingresso, allarme nel journal, nessuna chiamata a `close`.
- Deal di stop di 3 giorni prima: nessun cooldown attivo.
