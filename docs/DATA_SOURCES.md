# Fonti dati — solo gratuite

Vincolo di progetto: **costo zero**. Ogni fonte qui sotto è gratuita alla data di verifica. I termini dei piani gratuiti cambiano: rileggerli prima di ogni nuova integrazione e registrare la data di verifica.

Ultima revisione: 2026-12-11.

## Piattaforma di trading
| Fonte | Cosa fornisce | Chiave | Agente / modulo | Note |
|---|---|---|---|---|
| **MetaTrader 5 + conto demo** (pacchetto Python `MetaTrader5`) | Barre e tick con spread reale del broker, specifiche dei simboli, swap, conto, posizioni, storico dei deal, esecuzione | Login demo gratuito | ENGINE, EXECUTION, RISK, MICRO, DATA_QA | Solo Windows; il terminale deve essere aperto. Dettagli in [MT5_INTEGRATION.md](MT5_INTEGRATION.md) |
| Calendario economico MT5 (script MQL5 → CSV) | Eventi macro con previsione, precedente, effettivo | No | MACRO, knowledge graph | Non disponibile nello Strategy Tester: si esporta dal terminale live |

## Dati di mercato di contesto
| Fonte | Cosa fornisce | Chiave | Agente / modulo | Note |
|---|---|---|---|---|
| CFTC Commitments of Traders | Posizionamento netto settimanale su futures (valute, indici, oro, petrolio, bitcoin) | No | DERIV (per i simboli non crypto) | Pubblicato il venerdì con dati del martedì: usare la data di pubblicazione come `recorded_at` |
| API pubbliche degli exchange via `ccxt` (Binance, Bybit, OKX) | Funding rate, open interest, order book delle crypto | No per i dati pubblici | DERIV, DATA_QA (seconda fonte di prezzo per i CFD crypto) | Solo contesto: l'esecuzione avviene su MT5 |
| Deribit API pubblica | Volatilità implicita (DVOL), skew delle opzioni | No | DERIV | |
| CoinGecko (piano Demo gratuito) | Capitalizzazioni, universo, metadati degli asset | Sì, gratuita | Universo, KG (entità) | Limiti mensili di chiamate |

## Macro e calendario
| Fonte | Cosa fornisce | Chiave | Agente / modulo | Note |
|---|---|---|---|---|
| FRED (St. Louis Fed) | Serie macro: tassi, dollaro, inflazione | Sì, gratuita | MACRO, REGIME | |
| ALFRED (St. Louis Fed) | **Vintage** dei dati macro: il valore com'era noto a ogni data | Sì, gratuita | KG, backtest | Essenziale per backtest senza look-ahead |
| Federal Reserve (calendario e comunicati, RSS) | Date FOMC, comunicati | No | Calendario eventi | |
| BLS / BEA (calendari ufficiali) | Date di CPI, NFP, PCE, PIL | No | Calendario eventi | |

## Notizie ed eventi
| Fonte | Cosa fornisce | Chiave | Agente / modulo | Note |
|---|---|---|---|---|
| RSS degli annunci degli exchange | Listing, delisting, manutenzioni, sospensioni | No | NEWS (fonte T1) | Fonte primaria, massima affidabilità |
| RSS/pagine di regolatori (SEC, CFTC, ESMA) | Azioni legali, decisioni | No | NEWS (fonte T1) | |
| SEC EDGAR | Filing ufficiali (es. ETF, società crypto quotate) | No (richiede User-Agent dichiarato) | NEWS (T1) | Rispettare il fair-access di EDGAR |
| GDELT | Eventi globali e tono delle notizie | No | MACRO, NEWS (contesto) | Volume alto: filtrare per entità |
| CryptoPanic (piano free) | Aggregatore di notizie crypto | Sì, gratuita | NEWS (fonte T3) | Piano free senza metadati; richiede link di attribuzione |
| Blog e status page dei progetti (RSS) | Exploit, upgrade, incidenti | No | NEWS (T1 per il proprio progetto) | |

## On-chain
| Fonte | Cosa fornisce | Chiave | Agente / modulo | Note |
|---|---|---|---|---|
| DefiLlama | Supply e peg delle stablecoin, TVL, sblocchi | No | ONCHAIN, KG | |
| mempool.space | Dati della rete Bitcoin | No | ONCHAIN | |
| Etherscan (piano free) | Transazioni ed exchange flow su Ethereum | Sì, gratuita | ONCHAIN | Limiti di chiamate |

## Social (fase 2, non nell'MVP)
| Fonte | Stato | Note |
|---|---|---|
| Reddit Data API | Da valutare | Gratis solo per uso non commerciale e previa approvazione; i termini sono in evoluzione. Verificare con la documentazione ufficiale prima di usarla |
| Bluesky API pubblica | Da valutare | Gratuita, volume crypto limitato |
| X / Twitter | **Escluso** | La lettura dei dati non è gratuita |

## Modelli LLM (costo zero)
| Opzione | Costo | Note |
|---|---|---|
| **Ollama + modelli open in locale** (default) | Zero | Gira sul nostro hardware; la qualità dipende dalla dimensione del modello e dalla GPU disponibile |
| Embedding locali (sentence-transformers) | Zero | Per la ricerca vettoriale nel knowledge graph |
| FinBERT locale | Zero | Sentiment ad alto volume senza LLM |
| Piani gratuiti di API cloud | Zero con limiti | Facoltativi. Spesso usano i dati inviati per addestrare i modelli e cambiano termini senza preavviso: mai inviare dati di conto |

## Storage e calcolo
DuckDB (file locale, con estensioni full-text e vettoriale), Python, Docker, GitHub Actions per la CI. Tutto gratuito.
