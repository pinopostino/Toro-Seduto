# Contribuire

## Flusso
1. Branch da `main` (`feat/…`, `edge/…`, `agent/…`, `fix/…`).
2. `python scripts/check_repo.py` deve essere verde.
3. PR con il template; almeno 1 review (2 se tocca `risk.yaml`).

## Regole d'oro
- **I numeri li calcola il codice, non gli LLM.**
- **Un prompt nuovo o cambiato** segue lo schema: riga di intestazione (`tier · trigger · budget`), Mission, Inputs, Playbook con soglie, Don't, Output JSON. Ogni affermazione di dominio cita un tag di `LIBRARY.md`.
- **Una fonte nuova** entra in `docs/research/LIBRARY.md` solo con link gratuito e legale, stato di verifica e "cosa ci prendiamo".
- **Un edge nuovo** nasce come ipotesi pre-registrata (RESEARCHER), entra nel trial log e passa i gate V1–V12 prima del paper trading.
- **Mai** riottimizzare guardando il P&L live, mai modificare limiti durante un drawdown.
