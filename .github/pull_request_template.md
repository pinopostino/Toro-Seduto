## Cosa cambia

## Tipo
- [ ] Prompt agente / routing
- [ ] Edge / strategia (richiede report STAT_VALIDATOR)
- [ ] Limiti di rischio (`risk.yaml`: richiede backtest completo + 2 approvazioni)
- [ ] Infrastruttura / dati / docs

## Checklist
- [ ] `python scripts/check_repo.py` verde
- [ ] Nessun segreto, nessuna chiave, nessun dato di conto
- [ ] Se tocca un edge: trial log aggiornato (i tentativi contano tutti)
- [ ] Se tocca un prompt: testato sui casi avversari (news false, injection, dati vecchi)
