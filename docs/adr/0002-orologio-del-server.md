# ADR-0002 · Orario del server: tenere la conversione in UTC, con tre garanzie

Stato: Proposta · 12 dicembre 2026 · Commit di riferimento: `abb793d` · Difetti collegati: D9 della [revisione](../reviews/2026-12-12-architecture-review.md)

## Contesto

MT5 marca ogni barra con l'ora del server del broker, all'apertura. Il look-ahead corretto in `8408077` nasceva dal mescolare date di calendario e orari UTC: 2.400 barre H4 su 3.599 usavano una D1 ancora aperta (script `e6`).

Il codice ora converte tutto in UTC con una regola (`toro/mt5/timeconv.py`): `ny_close` (ora di New York più 7 ore, cioè UTC+2 d'inverno e UTC+3 d'estate), oppure `fixed:+N`, oppure `utc`. La barra in formazione viene scartata (`toro/mt5/client.py:103`). Con indici in UTC la scelta della D1 "chiusa" è corretta: 0 barre su 3.594 (script `e6`).

Restano tre punti scoperti:

1. `ny_close` è il default (`toro/mt5/client.py:34`). Se il broker usa un altro orario, tutte le barre sono spostate in silenzio. Lo controlla solo `toro mt5 check`, con un avviso a schermo (`toro/mt5/check.py:105`).
2. Quel controllo stima l'offset da un tick vecchio fino a 6 ore (`check.py:79-80`): l'errore è pari all'età del tick.
3. Nessuno verifica che le barre D1 del broker coincidano con le H4 raggruppate per giorno. Se non coincidono (per esempio una barra corta la domenica), SMA200 e ATR giornalieri sono calcolati su qualcosa di diverso da ciò che ci si aspetta.

Avevo considerato un'alternativa più radicale: tenere l'ora del server come chiave delle barre e derivare l'UTC. La scarto: la conversione scritta è corretta e testata, e cambiarla ora costa più di quanto renda.

## Opzioni

**A. Lasciare com'è.**
- Pro: nessun lavoro.
- Contro: i tre punti sopra restano scoperti; il primo sposta tutto lo storico senza errori.

**B. Tenere la conversione in UTC e aggiungere tre garanzie.**
- Pro: poche righe; copre i tre punti; non tocca il motore.
- Contro: il runner si fermerà in qualche caso legittimo (mercato chiuso, nessun tick recente) e servirà una regola per quei casi.

**C. Ora del server come chiave, UTC derivato, D1 ricavata dall'H4.**
- Pro: H4 e D1 allineate per costruzione; il "giorno" coincide con quello del broker.
- Contro: riscrive codice appena unito e corretto; due orologi nel sistema.

## Decisione proposta

Opzione B.

1. **Verifica a ogni avvio.** Il runner e il download misurano l'offset dal tick più recente fra tutti i simboli dell'universo (arrotondato alla mezz'ora) e lo confrontano con quello che la regola prevede per quell'istante. Se differiscono, si fermano con un messaggio che indica il valore da mettere in `broker.yaml`. Se non c'è nessun tick più recente di 10 minuti (mercati chiusi), la verifica è rimandata e il runner non apre posizioni.
2. **Stima corretta.** `toro mt5 check` usa lo stesso calcolo: il tick più recente, non la moda fra tick di età diversa.
3. **D1 contro H4.** `toro mt5 check` confronta, per ogni simbolo, la D1 del broker con le H4 raggruppate per giorno del server sugli ultimi 500 giorni, e riporta il numero di giorni diversi. Se sono più di zero, per quel simbolo la D1 si ricava dall'H4.

Oltre a questo, i file salvati da `toro mt5 history` tengono anche la colonna con l'ora originale del server, così la conversione si può rifare senza riscaricare.

## Conseguenze

- Un broker con orario diverso viene scoperto al primo avvio invece che dopo un backtest.
- Nel weekend il runner gestisce solo le posizioni aperte finché non arriva un tick fresco.
- Il "giorno" del kill-switch resta quello UTC (`toro/risk/state.py:46`), come dichiara `config/risk.yaml:26`.

## Come si verifica

- Con il finto MT5 e un tick spostato di un'ora rispetto alla regola: il runner non invia ordini e scrive il motivo nel journal.
- Sul terminale: `toro mt5 check` riporta zero giorni diversi fra D1 e H4 raggruppate, oppure elenca i simboli per cui la D1 va ricavata.
- `tests/test_signals_utc.py` e `tests/test_mt5_exec.py::test_rates_drop_forming_bar_and_convert_to_utc` continuano a passare.
