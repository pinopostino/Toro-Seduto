# Prove delle revisioni del 12 dicembre 2026

Script che riproducono i numeri citati in [`../2026-12-12-architecture-review.md`](../2026-12-12-architecture-review.md) (`e1`–`e8`) e in [`../2026-12-12-guards-validation-review.md`](../2026-12-12-guards-validation-review.md) (`e9`–`e12`). Leggono il codice del repo e non lo modificano. Dati, database temporanei e trial log di prova vanno nella cartella temporanea del sistema, mai nel repo.

## Come eseguirli

Dalla radice del repo, con l'ambiente del progetto attivo (`pip install -e ".[dev]"`):

```bash
cd docs/reviews/2026-12-12-evidence
python fetch_binance_h4.py          # una volta sola: BTC ed ETH H4, 2018-2024, API pubblica, nessuna chiave
python e1_mcp_readonly_bypass.py
python e2_backtester_real_data.py
python e3_baseline_and_power.py
python e4_config_is_prose.py
python e5_lookahead_materiality.py
python e6_lookahead_alignment.py
python e7_live_window_vs_backtest.py   # circa 3 minuti
python e8_runner_fake_mt5.py
python e9_guards_fail_open.py
python e10_sanitizer_injection.py
python e11_data_qa_calendar.py
python e12_validation_gates.py
```

`e1`, `e4`, `e6`, `e8`, `e9`, `e10` ed `e11` non hanno bisogno dei dati scaricati. Tranne `e7`, ogni script finisce in meno di un minuto.

## Che cosa dimostra ciascuno

| Script | Difetto o proposta | Che cosa stampa |
|---|---|---|
| `e1_mcp_readonly_bypass.py` | D4 | Una query "in sola lettura" legge un file locale e ne scrive uno; con le due impostazioni della patch entrambe falliscono |
| `e2_backtester_real_data.py` | D1, D2, D5, D8, D11 | Trade per anno; segnali eseguiti a 10.000 e a 100.000; capitale minimo per il lotto minimo; Sharpe con 1.512 e 2.190 barre l'anno; volatilità prodotta dal sizing; uscite a tempo seguite da rientro; costo di un finanziamento ipotetico |
| `e3_baseline_and_power.py` | D1, P1 | Strategia unita contro la canonica giornaliera; tabella della potenza statistica |
| `e4_config_is_prose.py` | D7 | Quali campi di `config/strategy.yaml` cambiano il comportamento del codice |
| `e5_lookahead_materiality.py` | D11 | Quanto il look-ahead corretto in `8408077` gonfiava i risultati |
| `e6_lookahead_alignment.py` | Verdetto, punto 2 | Barre H4 che usano una D1 ancora aperta, prima e dopo il fix |
| `e7_live_window_vs_backtest.py` | Ipotesi smentita | Il runner, che ricalcola su una finestra mobile, vede gli stessi segnali del backtester su 3.000 barre consecutive |
| `e8_runner_fake_mt5.py` | D3, D5, D7 | Un ingresso bloccato non viene riproposto; la specifica passata al backtester non ha `swap_mode`; quali chiavi di `risk.yaml` leggono live e backtest |
| `e9_guards_fail_open.py` | D12, D14 | La decisione di `audit` + `decide` per rapporti malformati, mancanti o con segnali ignorati |
| `e10_sanitizer_injection.py` | D17 | Che cosa il filtro del testo segnala e che cosa consegna all'agente, su istruzioni nascoste e su frasi normali |
| `e11_data_qa_calendar.py` | D13 | I controlli falliti di `check_bars` su un calendario forex costruito con la conversione oraria del repo |
| `e12_validation_gates.py` | D15, D16, D18 | Lo stato dei gate dopo una e dopo dieci esecuzioni identiche; drawdown simulato contro realizzato; soglie di V1 e V2 al crescere della griglia; calibrazione del DSR |

## Limiti

- I dati sono candele spot di Binance, non quelle di un broker MT5. Il contratto usato (`_common.py`, `CFD_SPEC`) è plausibile ma inventato: 1 lotto = 1 moneta, lotto minimo 0,01, nessuno swap. I numeri vanno rifatti con il report di `toro mt5 check`.
- Solo BTC ed ETH: sono i due asset dell'universo con i trend più forti del periodo e sono stati scelti col senno di poi. Nessun risultato qui è una prova del vantaggio.
- Il periodo si ferma al 31 dicembre 2024. L'holdout 2025–2026 non è stato scaricato.
- Ogni esecuzione di `e2`, `e3`, `e5` ed `e12` è un backtest e conta come tentativo. `e8` usa il finto MetaTrader dei test (`tests/fake_mt5.py`): nessun terminale, nessun conto, nessun ordine. Le configurazioni provate sono elencate in fondo alla revisione.
