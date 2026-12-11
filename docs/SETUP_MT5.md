# Setup MetaTrader 5 per il team

Stato attuale: il bot non è ancora implementato. Questa guida prepara l'ambiente e verifica che il conto del broker sia adatto. Nessun passaggio invia ordini.

## Requisiti
- Windows 10/11 (il pacchetto Python `MetaTrader5` funziona solo su Windows).
- MetaTrader 5 installato dal sito del broker scelto.
- Python 3.11 o 3.12, 64 bit, da python.org (spuntare "Add Python to PATH").
- Git.

## 1. Conto demo
1. In MetaTrader 5: *File → Apri un conto* → scegliere il broker → **conto demo**.
2. Tipo di conto: se possibile **hedging**; annotare la valuta del conto e la leva.
3. Non usare un conto reale in questa fase.

## 2. Abilitare il trading algoritmico
1. *Strumenti → Opzioni → Expert Advisor*: spuntare "Consenti trading algoritmico".
2. Pulsante **Algo Trading** in alto: deve essere verde.

## 3. Scaricare il progetto e le dipendenze
```bash
git clone https://github.com/pinopostino/Toro-Seduto.git
cd Toro-Seduto
python -m venv .venv
.venv\Scripts\activate
pip install MetaTrader5 pyyaml
```

## 4. Diagnostica (sola lettura)
Con MetaTrader 5 aperto e collegato al conto demo:
```bash
python scripts/mt5_check.py
```
Lo script:
- verifica la connessione al terminale, il tipo di conto (demo/reale) e la modalità hedging/netting;
- per ogni simbolo di `config/broker.yaml` trova il nome usato dal broker e legge spread, lotto minimo, valore del tick, livello minimo degli stop, swap, filling e profondità dello storico H4;
- stima lo scarto tra l'orario del server e UTC;
- salva un report in `reports/` (escluso da git).

Se un simbolo risulta `NOT FOUND`, lo script mostra i nomi simili trovati presso il broker (es. `XAUUSD.r`, `GOLD`): vanno inseriti in `config/broker.yaml`.

## 5. Cosa rimandare al team
- Nome del broker e del server demo.
- Il file JSON in `reports/` (non contiene password né numero di conto).
- Eventuali simboli mancanti.

Con queste informazioni si completano `config/broker.yaml` e il modello di costi del backtest (Fase 1 del [PLAN](../PLAN.md)).
