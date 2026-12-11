# Libreria di ricerca — fonti gratuite e legali

Solo link a copie gratuite pubblicate da autori, università, NBER, arXiv, AQR o editori open. **Non** salviamo PDF nel repo (copyright + peso).
Tag = riferimento usato in `knowledge/RULES.md`. Verifica link: 2026-12-11. ⚠ = ID SSRN noto ma pagina non apribile dal nostro fetcher: ricontrollare a mano.

## 1. Validazione e overfitting (la parte più importante)
| Tag | Titolo | Autori | Link | Cosa ci prendiamo |
|---|---|---|---|---|
| DSR | The Deflated Sharpe Ratio | Bailey, López de Prado (2014) | https://papers.ssrn.com/abstract=2460551 | Sharpe corretto per numero di tentativi e non-normalità |
| PBO | The Probability of Backtest Overfitting | Bailey, Borwein, López de Prado, Zhu (2015) | https://papers.ssrn.com/abstract=2326253 | Stima PBO con CSCV prima di fidarsi del "migliore" |
| CHARLATAN | Pseudo-Mathematics and Financial Charlatanism | Bailey, Borwein, López de Prado, Zhu (2014) | ⚠ https://papers.ssrn.com/abstract=2308659 | Lunghezza minima del backtest vs numero di prove |
| 10REASONS | The 10 Reasons Most ML Funds Fail | López de Prado (2018) | ⚠ https://papers.ssrn.com/abstract=3104816 | Purged k-fold, il backtest non è uno strumento di ricerca |
| HLZ | …and the Cross-Section of Expected Returns | Harvey, Liu, Zhu (2016) | ⚠ https://papers.ssrn.com/abstract=2249314 | Soglia t-stat ≥ 3 per nuovi segnali |
| BT-HAIRCUT | Backtesting | Harvey, Liu (2015) | ⚠ https://papers.ssrn.com/abstract=2345489 | "Haircut" dello Sharpe per test multipli |

## 2. Edge documentati
| Tag | Titolo | Autori | Link | Cosa ci prendiamo |
|---|---|---|---|---|
| TSMOM | Time Series Momentum | Moskowitz, Ooi, Pedersen (2012) | https://papers.ssrn.com/abstract=2089463 | Trend scalato per volatilità, funziona su tutte le asset class |
| CENTURY | A Century of Evidence on Trend-Following Investing | Hurst, Ooi, Pedersen (2017) | https://www.aqr.com/-/media/AQR/Documents/Insights/Journal-Article/AQR-JPM-Fall-2017.pdf | Il trend regge su 100+ anni e nelle crisi |
| VALMOM | Value and Momentum Everywhere | Asness, Moskowitz, Pedersen (2013) | da verificare (sito AQR / Pedersen) | Combinare edge poco correlati |
| VOLMAN | Volatility Managed Portfolios | Moreira, Muir (2017) | https://www.nber.org/papers/w22208 | Esposizione inversa alla varianza recente → Sharpe migliore |
| TA-FOUND | Foundations of Technical Analysis | Lo, Mamaysky, Wang (2000) | https://www.nber.org/papers/w7613 | I pattern grafici danno poca informazione incrementale |
| PAIRS | Pairs Trading | Gatev, Goetzmann, Rouwenhorst (1999) | https://www.nber.org/papers/w7032 | Pairs trading; l'edge decade dopo la pubblicazione |
| STATARB | Statistical Arbitrage in the US Equities Market | Avellaneda, Lee (2010) | da verificare (pagina autore NYU) | Mean-reversion sui residui PCA, s-score |

## 3. Crypto
| Tag | Titolo | Autori | Link | Cosa ci prendiamo |
|---|---|---|---|---|
| CRYPTO-RR | Risks and Returns of Cryptocurrency | Liu, Tsyvinski (2018) | https://www.nber.org/papers/w24877 | Forte momentum time-series e effetto attenzione |
| CRYPTO-FACTORS | Common Risk Factors in Cryptocurrency | Liu, Tsyvinski, Wu (2019) | https://www.nber.org/papers/w25882 | Fattori mercato, size, momentum |
| CRYPTO-TF | A Decade of Evidence of Trend Following Investing in Cryptocurrencies | Rozario, Holt, West, Ng (2020) | https://arxiv.org/abs/2009.12155 | Trend following crypto: risultati forti ma instabili tra anni → serve walk-forward serio |

## 4. Rischio, sizing, esecuzione
| Tag | Titolo | Autori | Link | Cosa ci prendiamo |
|---|---|---|---|---|
| KELLY | The Kelly Criterion in Blackjack, Sports Betting and the Stock Market | Thorp (2006) | https://sites.oxy.edu/lengyel/M330/thorp/paper.htm | Kelly frazionario, mai pieno |
| STOPLOSS | When Do Stop-Loss Rules Stop Losses? | Kaminski, Lo (2014) | da verificare (SSRN / MIT) | Gli stop aiutano solo con autocorrelazione (trend) |
| EXEC | Optimal Execution of Portfolio Transactions | Almgren, Chriss (2000) | da verificare (pagina autore) | Trade-off impatto vs rischio nello spezzare gli ordini |

## 5. LLM e agenti di trading
| Tag | Titolo | Autori | Link | Cosa ci prendiamo |
|---|---|---|---|---|
| TRADINGAGENTS | TradingAgents: Multi-Agents LLM Financial Trading Framework | Xiao et al. (2024) | https://arxiv.org/abs/2412.20138 · codice: https://github.com/TauricResearch/TradingAgents | Ruoli specializzati + dibattito + risk team; backtest breve, non fidarsi dei numeri |
| FINMEM | FinMem: LLM Trading Agent with Layered Memory | Yu et al. (2023) | https://arxiv.org/abs/2311.13743 | Memoria a strati per l'agente JOURNAL |
| FINAGENT | A Multimodal Foundation Agent for Financial Trading | Zhang et al. (2024) | https://arxiv.org/abs/2402.18485 | Agente con tool, riflessione sulle decisioni passate |
| FINROBOT | FinRobot: Open-Source AI Agent Platform for Finance | Yang et al. (2024) | https://arxiv.org/abs/2405.14767 | Riferimento per tooling |
| FINGPT | FinGPT: Open-Source Financial LLMs | Yang, Liu, Wang (2023) | https://arxiv.org/abs/2306.06031 | Modelli open per sentiment a basso costo |
| FINBERT | FinBERT | Araci (2019) | https://arxiv.org/abs/1908.10063 | Baseline di sentiment locale, gratuita, deterministica |
| LLM-PRED | Can ChatGPT Forecast Stock Price Movements? | Lopez-Lira, Tang (2023) | https://arxiv.org/abs/2304.07619 | Predittività delle news via LLM reale ma in calo |
| LOOKAHEAD | Detecting Lookahead Bias in LLM Forecasts | Gao, Jiang, Yan (2025) | https://arxiv.org/abs/2512.23847 | La memorizzazione gonfia i backtest con LLM |
| LA-BENCH | Look-Ahead-Bench | Benhenda (2026) | https://arxiv.org/abs/2601.13770 | Benchmark del look-ahead bias nei workflow ad agenti |
| MEMGUARD | MemGuard-Alpha | Roy, Roy (2026) | https://arxiv.org/abs/2603.26797 | Testare solo dopo il cutoff del modello |
| LEXICON | Loughran-McDonald Master Dictionary | Loughran, McDonald | https://sraf.nd.edu (sezione dictionaries) | Lessico finanziario deterministico |

## 6. Libri gratuiti (ufficiali)
| Titolo | Autori | Link | Uso |
|---|---|---|---|
| Forecasting: Principles and Practice (3a ed.) | Hyndman, Athanasopoulos | https://otexts.com/fpp3/ | Baseline per serie storiche e valutazione |
| An Introduction to Statistical Learning (R e Python) | James, Witten, Hastie, Tibshirani | https://www.statlearning.com/ | Fondamenti di ML e cross-validation |
| The Elements of Statistical Learning | Hastie, Tibshirani, Friedman | https://hastie.su.domains/ElemStatLearn/ | Riferimento avanzato |
| Probabilistic Machine Learning: An Introduction | Murphy | https://probml.github.io/pml-book/book1.html | Incertezza e modelli probabilistici |

## 7. Ispirazione architetturale (fuori dal trading)
| Titolo | Link | Cosa ci prendiamo |
|---|---|---|
| ARTEMIS: Comparing AI Agents to Cybersecurity Professionals in Real-World Penetration Testing (Stanford, 2025) | https://arxiv.org/abs/2512.09882 | Supervisore + sub-agenti specializzati + triage automatico dei risultati → da noi CAPO + agenti + RED_TEAM/RISK come filtro |
