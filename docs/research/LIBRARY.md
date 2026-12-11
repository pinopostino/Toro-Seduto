# Libreria di ricerca — fonti gratuite e legali

Solo link a copie gratuite pubblicate da autori, università, NBER, arXiv, BIS, Fed, AQR o editori open. **Non** salviamo PDF nel repo (copyright + peso).

- **Tag** = riferimento citato dagli agenti (`agents/**`) e da `knowledge/RULES.md`. `scripts/check_repo.py` fallisce se un agente cita un tag che non è qui.
- **Stato**: ✅ pagina aperta e titolo/autori verificati · 🔎 trovata via ricerca, non aperta · ⚠ da verificare a mano (SSRN blocca i fetcher automatici, o link non confermato).
- **Agente** = chi usa la fonte. Ultima verifica: 2026-12-11.

## 1. Validazione, overfitting, statistica dei backtest → STAT_VALIDATOR, QUANT
| Tag | Titolo | Autori (anno) | Link | Stato | Cosa ci prendiamo |
|---|---|---|---|---|---|
| DSR | The Deflated Sharpe Ratio | Bailey, López de Prado (2014) | https://papers.ssrn.com/abstract=2460551 | 🔎 | Sharpe corretto per numero di prove e non-normalità |
| PBO | The Probability of Backtest Overfitting | Bailey, Borwein, López de Prado, Zhu (2015) | https://papers.ssrn.com/abstract=2326253 | 🔎 | PBO via CSCV prima di promuovere il "migliore" |
| PSEUDO-MATH | Pseudo-Mathematics and Financial Charlatanism | Bailey, Borwein, López de Prado, Zhu (2014) | https://papers.ssrn.com/abstract=2308659 | ⚠ | Lunghezza minima del backtest cresce con i tentativi |
| 10REASONS | The 10 Reasons Most Machine Learning Funds Fail | López de Prado (2018) | https://papers.ssrn.com/abstract=3104816 | ⚠ | Il backtest non è uno strumento di ricerca |
| AFML-CPCV | Purged & Combinatorial Purged Cross-Validation (in *Advances in Financial ML*, libro non gratuito; concetto in 10REASONS) | López de Prado (2018) | vedi 10REASONS | ⚠ | Purging + embargo contro il leakage; distribuzione di percorsi di backtest |
| HLZ | …and the Cross-Section of Expected Returns | Harvey, Liu, Zhu (2016) | https://papers.ssrn.com/abstract=2249314 | ⚠ | Nuovi segnali: t-stat ≥ 3 |
| BT-HAIRCUT | Backtesting | Harvey, Liu (2015) | https://papers.ssrn.com/abstract=2345489 | ⚠ | Haircut dello Sharpe per test multipli |
| REALITY-CHECK-SPA | A Reality Check for Data Snooping / A Test for Superior Predictive Ability | White (2000); Hansen (2005) | pagine autori, da cercare | ⚠ | Bootstrap che corregge la scelta del best-of-N |
| ROMANO-WOLF | Stepwise Multiple Testing as Formalized Data Snooping | Romano, Wolf (2005) | pagina autori, da cercare | ⚠ | Trova tutte le strategie davvero buone, non solo la prima |
| PROFIT-MIRAGE | Profit Mirage: Revisiting Information Leakage in LLM-based Financial Agents | Li et al. (2025) | https://arxiv.org/abs/2510.07920 | 🔎 | I guadagni degli agenti LLM crollano dopo il cutoff del modello |
| LOOKAHEAD-TEST | A Test of Lookahead Bias in LLM Forecasts | Gao, Jiang, Yan (2025) | https://arxiv.org/abs/2512.23847 | ✅ | Test statistico di contaminazione da memoria |
| LA-BENCH | Look-Ahead-Bench | Benhenda (2026) | https://arxiv.org/abs/2601.13770 | ✅ | Benchmark del look-ahead nei workflow ad agenti |
| MEMGUARD | MemGuard-Alpha | Roy, Roy (2026) | https://arxiv.org/abs/2603.26797 | ✅ | Filtrare segnali memorizzati; testare solo post-cutoff |
| FINSABER | Can LLM-based Financial Investing Strategies Outperform the Market in Long Run? | Li, Kim, Cucuringu, Ma (2025) | https://arxiv.org/abs/2505.07078 | 🔎 | Su orizzonti lunghi l'edge LLM si sgonfia |
| STOCKBENCH | StockBench: Can LLM Agents Trade Stocks Profitably? | Chen, Yao et al. (2025) | https://arxiv.org/abs/2510.02209 | 🔎 | Quasi nessun agente batte il buy-and-hold |
| INVESTORBENCH | InvestorBench | Li et al. (2024) | https://arxiv.org/abs/2412.18174 | 🔎 | Protocollo di valutazione riutilizzabile |
| CRYPTO-WASH-TRADING | Crypto Wash Trading | Cong, Li, Tang, Yang (2021) | https://arxiv.org/abs/2108.10984 | ✅ | Volumi gonfiati: escludere venue non affidabili |

## 2. Edge documentati → QUANT, RESEARCHER
| Tag | Titolo | Autori (anno) | Link | Stato | Cosa ci prendiamo |
|---|---|---|---|---|---|
| TSMOM | Time Series Momentum | Moskowitz, Ooi, Pedersen (2012) | https://papers.ssrn.com/abstract=2089463 | 🔎 | Trend scalato per volatilità su tutte le asset class |
| CENTURY | A Century of Evidence on Trend-Following Investing | Hurst, Ooi, Pedersen (2017) | https://www.aqr.com/Insights/Research/Journal-Article/A-Century-of-Evidence-on-Trend-Following-Investing | ✅ | Il trend regge in ogni decennio |
| TWO-CENTURIES | Two Centuries of Trend Following | Lempérière, Deremble, Seager, Potters, Bouchaud (2014) | https://arxiv.org/abs/1404.3274 | ✅ | Payoff a convessità positiva su 200+ anni |
| VALMOM | Value and Momentum Everywhere | Asness, Moskowitz, Pedersen (2013) | sito AQR / Pedersen | ⚠ | Combinare edge poco correlati |
| BAB | Betting Against Beta | Frazzini, Pedersen (2014) | sito AQR / NBER | ⚠ | Il vincolo di leva crea premi; rischio di funding |
| TA-FOUND | Foundations of Technical Analysis | Lo, Mamaysky, Wang (2000) | https://www.nber.org/papers/w7613 | ✅ | I pattern grafici danno poca informazione |
| PAIRS | Pairs Trading | Gatev, Goetzmann, Rouwenhorst (1999) | https://www.nber.org/papers/w7032 | ✅ | L'edge decade dopo la pubblicazione |
| CRYPTO-RR | Risks and Returns of Cryptocurrency | Liu, Tsyvinski (2018) | https://www.nber.org/papers/w24877 | ✅ | Forte momentum time-series nelle crypto |
| CRYPTO-FACTORS | Common Risk Factors in Cryptocurrency | Liu, Tsyvinski, Wu (2019) | https://www.nber.org/papers/w25882 | ✅ | Fattori mercato, size, momentum |
| CRYPTO-TF | A Decade of Evidence of Trend Following Investing in Cryptocurrencies | Rozario, Holt, West, Ng (2020) | https://arxiv.org/abs/2009.12155 | 🔎 | Risultati forti ma instabili tra anni |
| CRYPTO-CARRY | Crypto Carry (BIS WP 1087) | Schmeling, Schrimpf, Todorov (2023) | https://www.bis.org/publ/work1087.htm | ✅ | Carry grande, predice rendimenti, crolla con il deleveraging |

## 3. Derivati, microstruttura, esecuzione → DERIV, MICRO, EXECUTION
| Tag | Titolo | Autori (anno) | Link | Stato | Cosa ci prendiamo |
|---|---|---|---|---|---|
| PERP-FUNDAMENTALS | Fundamentals of Perpetual Futures | He, Manela, Ross, von Wachter (2022) | https://arxiv.org/abs/2212.06888 | ✅ | Funding "giusto" e deviazioni da no-arbitrage |
| PERP-DEX-DESIGN | How DEX Designs Shape Traders' Behavior on Perpetual Futures | Chen, Ma, Nie (2024) | https://arxiv.org/abs/2402.03953 | ✅ | Rischio specifico della venue (margini, liquidazioni) |
| LIQ-CASCADE-EWS | Early-warning signals across seven crypto-perpetual liquidation cascades | Garcia Seuma (2026) | https://arxiv.org/abs/2607.27070 | ✅ | Nessun indicatore universale di cascata |
| OB-EVENT-IMPACT | The Price Impact of Order Book Events | Cont, Kukanov, Stoikov (2014) | https://arxiv.org/abs/1011.6402 | ✅ | Order-flow imbalance spiega il prezzo a breve |
| SQRT-IMPACT | Anomalous price impact and the critical nature of liquidity | Tóth et al. (2011) | https://arxiv.org/abs/1105.1694 | ✅ | Legge della radice quadrata = modello base di slippage |
| BTC-METAORDER-IMPACT | A Million Metaorder Analysis of Market Impact on the Bitcoin | Donier, Bonart (2014) | https://arxiv.org/abs/1412.4503 | ✅ | Impatto concavo anche su BTC |
| AS-MARKET-MAKING | High-frequency trading in a limit order book | Avellaneda, Stoikov (2008) | https://math.nyu.edu/~avellane/HighFrequencyTrading.pdf | 🔎 | Quote passive e gestione dell'inventario |
| ALMGREN-CHRISS | Optimal Execution of Portfolio Transactions | Almgren, Chriss (2001) | https://www.courant.nyu.edu/~almgren/papers/optliq.pdf | ⚠ | Impatto vs rischio di timing nello slicing |
| DEEPLOB | DeepLOB | Zhang, Zohren, Roberts (2018) | https://arxiv.org/abs/1808.03668 | ✅ | Segnale a brevissimo dal book (attenzione a overfit e costi) |
| CRYPTO-ARBITRAGE | Trading and Arbitrage in Cryptocurrency Markets | Makarov, Schoar (2020) | https://eprints.lse.ac.uk/100409 | ✅ | Gap di prezzo tra exchange persistenti |
| STATARB | Statistical Arbitrage in the US Equities Market | Avellaneda, Lee (2010) | pagina autore NYU | ⚠ | Mean-reversion sui residui, s-score |

## 4. Regimi, volatilità, rischio, portafoglio → REGIME, RISK, PORTFOLIO
| Tag | Titolo | Autori (anno) | Link | Stato | Cosa ci prendiamo |
|---|---|---|---|---|---|
| BOCPD | Bayesian Online Changepoint Detection | Adams, MacKay (2007) | https://arxiv.org/abs/0710.3742 | ✅ | Probabilità di rottura di regime in streaming |
| AT-REGIME | Regime Changes and Financial Markets | Ang, Timmermann (2012) | NBER / SSRN | ⚠ | I regimi persistono, ma rilevarli costa ritardo |
| CRYPTO-PERIODICITY | Periodicity in Cryptocurrency Volatility and Liquidity | Hansen, Kim, Kimbrough (2021) | https://arxiv.org/abs/2109.12142 | ✅ | Stagionalità intraday/settimanale |
| BTC-HAR-JUMPS | Risk of Bitcoin Market: Volatility, Jumps, and Forecasts | Hu, Härdle, Kuo (2019) | https://arxiv.org/abs/1912.05228 | ✅ | HAR-RV come previsione di vol |
| BTC-VOL-ORDERS | Bitcoin Volatility Forecasting with a Glimpse into Buy and Sell Orders | Guo, Bifet, Antulov-Fantulin (2018) | https://arxiv.org/abs/1802.04065 | ✅ | Il book migliora la previsione di vol |
| MOMENTUM-CRASHES | Momentum Crashes | Daniel, Moskowitz (2014) | https://www.nber.org/papers/w20439 | ✅ | Il momentum crolla nei rimbalzi dopo i bear market |
| VOLMAN | Volatility Managed Portfolios | Moreira, Muir (2017) | https://www.nber.org/papers/w22208 | ✅ | Esposizione inversa alla varianza recente |
| HRP | Building Diversified Portfolios that Outperform Out-of-Sample | López de Prado (2016) | https://papers.ssrn.com/abstract=2708678 | ⚠ | Allocazione gerarchica, stabile out-of-sample |
| MULTIPERIOD-CVX | Multi-Period Trading via Convex Optimization | Boyd et al. (2017) | https://arxiv.org/abs/1705.00109 | ✅ | Costi + rischio + vincoli in un unico problema |
| CVAR | Optimization of Conditional Value-at-Risk | Rockafellar, Uryasev (2000) | pagina autori | ⚠ | CVaR convesso come vincolo di coda |
| KELLY | The Kelly Criterion in Blackjack, Sports Betting and the Stock Market | Thorp (2006) | https://sites.oxy.edu/lengyel/M330/thorp/paper.htm | 🔎 | Kelly frazionario, mai pieno |
| STOPLOSS | When Do Stop-Loss Rules Stop Losses? | Kaminski, Lo (2014) | SSRN / MIT | ⚠ | Gli stop aiutano solo con autocorrelazione |
| FTX-FRAGILITY | FTX's downfall and Binance's consolidation | Vidal-Tomás, Briola, Aste (2023) | https://arxiv.org/abs/2302.11371 | ✅ | Rischio controparte: cap per exchange |
| BIS-STABLECOIN-RUNS | Public information and stablecoin runs (BIS WP 1164) | Ahmed, Aldasoro, Duley (2024) | https://www.bis.org/publ/work1164.htm | ✅ | Depeg come trigger di regime |

## 5. Intelligence: macro, news, social, on-chain → MACRO, NEWS, SOCIAL, ONCHAIN
| Tag | Titolo | Autori (anno) | Link | Stato | Cosa ci prendiamo |
|---|---|---|---|---|---|
| PRE-FOMC | The Pre-FOMC Announcement Drift | Lucca, Moench (2015) | https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr512.pdf | 🔎 | Drift prima del FOMC, dipende dal contesto |
| BTC-INFLATION | Bitcoin Does Not Hedge Inflation | Pinchuk (2023) | https://arxiv.org/abs/2301.10117 | 🔎 | BTC reagisce male alle sorprese CPI |
| BTC-MACRO-NEWS | The impact of macroeconomic news on Bitcoin returns | Corbet et al. (2020) | https://econpapers.repec.org/RePEc:taf:eurjfi:v:26:y:2020:i:14:p:1396-1416 | 🔎 | Evidenza macro→BTC mista |
| LOPEZLIRA-CHATGPT | Can ChatGPT Forecast Stock Price Movements? | Lopez-Lira, Tang (2023) | https://arxiv.org/abs/2304.07619 | ✅ | Predittività delle news via LLM reale ma in calo |
| TETLOCK-2007 | Giving Content to Investor Sentiment | Tetlock (2007) | https://www.columbia.edu/~pt2238/papers/Tetlock_Media_Sentiment_JF.pdf | 🔎 | Il pessimismo dei media fa pressione breve, poi reverte |
| FINBERT | FinBERT | Araci (2019) | https://arxiv.org/abs/1908.10063 | ✅ | Sentiment locale, economico, deterministico |
| LEXICON | Loughran-McDonald Master Dictionary | Loughran, McDonald | https://sraf.nd.edu | ⚠ | Lessico finanziario deterministico |
| BARBER-ODEAN | All That Glitters: Attention and News on Buying Behavior | Barber, Odean (2008) | pagina autori | ⚠ | Chi compra l'attenzione sottoperforma |
| ALTCOIN-TWITTER | Predicting altcoin returns using social media | Steinert, Herff (2018) | https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6279012/ | 🔎 | Predittività social debole e in calo |
| CRYPTO-ATTENTION | Twitter attention and the crypto cross-section (CFR WP 25-02) | autori da verificare | https://www.cfr-cologne.de/download/workingpaper/cfr-25-02.pdf | ⚠ | Effetto attenzione piccolo e di breve durata |
| GDELT | GDELT: Global Data on Events, Location and Tone | Leetaru, Schrodt (2013) | https://www.gdeltproject.org | ⚠ | Feed gratuito di eventi geopolitici |
| TERRA-RUN | Anatomy of a Run: The Terra Luna Crash | Liu, Makarov, Schoar (2023) | https://www.nber.org/papers/w31160 | ✅ | La corsa agli sportelli è visibile on-chain prima |
| TETHER-UNTETHERED | Is Bitcoin Really Un-Tethered? | Griffin, Shams (2020) | https://papers.ssrn.com/abstract=3195066 | 🔎 | Flussi di stablecoin come rischio (tesi contestata) |
| WHALE-VOL-SPIKES | Forecasting Bitcoin volatility spikes from whale transactions | Herremans, Low (2022) | https://arxiv.org/abs/2211.08281 | ✅ | On-chain prevede la vol, non la direzione |

## 6. Agenti LLM, decisione, memoria → CAPO, RED_TEAM, AUDITOR, JOURNAL, RESEARCHER
| Tag | Titolo | Autori (anno) | Link | Stato | Cosa ci prendiamo |
|---|---|---|---|---|---|
| TRADINGAGENTS | TradingAgents: Multi-Agents LLM Financial Trading Framework | Xiao et al. (2024) | https://arxiv.org/abs/2412.20138 · https://github.com/TauricResearch/TradingAgents | ✅ | Ruoli + dibattito + risk team |
| FINCON | FinCon: Synthesized LLM Multi-Agent System | Yu et al. (2024) | https://arxiv.org/abs/2407.06567 | 🔎 | Gerarchia manager-analisti + autocritica dopo il rischio |
| HEDGEAGENTS | HedgeAgents | Li et al. (2025) | https://arxiv.org/abs/2502.13165 | 🔎 | Esperti per asset class + hedging |
| CRYPTOTRADE | CryptoTrade: A Reflective LLM-based Agent for Crypto Trading | Li et al. (2024) | https://arxiv.org/abs/2407.09546 | 🔎 | On-chain + news + riflessione; pari al MACD → umiltà |
| AMA-LIVE | When Agents Trade: Live Multi-Market Trading Benchmark | (2025) | https://arxiv.org/abs/2510.11695 | 🔎 | L'architettura conta più del modello |
| FINMEM | FinMem: LLM Trading Agent with Layered Memory | Yu et al. (2023) | https://arxiv.org/abs/2311.13743 | ✅ | Memoria a strati |
| FINAGENT | A Multimodal Foundation Agent for Financial Trading | Zhang et al. (2024) | https://arxiv.org/abs/2402.18485 | ✅ | Agente con tool e riflessione |
| FINAGENTBENCH | FinAgentBench: Agentic Retrieval in Financial QA | Choi et al. (2025) | https://arxiv.org/abs/2508.14052 | 🔎 | Il retrieval è il punto debole: testare NEWS |
| FINROBOT | FinRobot | Yang et al. (2024) | https://arxiv.org/abs/2405.14767 | ✅ | Riferimento di tooling |
| FINGPT | FinGPT | Yang, Liu, Wang (2023) | https://arxiv.org/abs/2306.06031 | ✅ | Modelli open per sentiment |
| MAD-DEBATE | Improving Factuality and Reasoning through Multiagent Debate | Du et al. (2023) | https://arxiv.org/abs/2305.14325 | 🔎 | Il dibattito riduce le allucinazioni |
| REFLEXION | Reflexion: Language Agents with Verbal Reinforcement Learning | Shinn et al. (2023) | https://arxiv.org/abs/2303.11366 | 🔎 | Post-mortem verbali come memoria |
| KALSHIBENCH | Do LLMs Know What They Don't Know? (KalshiBench) | (2025) | https://arxiv.org/abs/2512.16030 | 🔎 | Gli LLM sono sovra-confidenti: ricalibrare |

## 7. Sicurezza degli agenti → SENTINEL, AUDITOR
| Tag | Titolo | Autori (anno) | Link | Stato | Cosa ci prendiamo |
|---|---|---|---|---|---|
| INDIRECT-INJECTION | Not what you've signed up for: Indirect Prompt Injection | Greshake et al. (2023) | https://arxiv.org/abs/2302.12173 | 🔎 | Il testo recuperato può contenere istruzioni |
| OWASP-LLM-2025 | OWASP Top 10 for LLM Applications 2025 | OWASP GenAI | https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/ | 🔎 | Prompt injection ed "excessive agency" |
| ADV-NEWS | Adversarial News and Lost Profits | Rizvani, Apruzzese, Laskov (2026) | https://arxiv.org/abs/2601.13082 | 🔎 | Omoglifi e testo nascosto ingannano FinBERT e LLM |
| FAKE-NEWS-CRASH | Fake News, Real Crashes: Information Injection Attacks on LLM Trading Agents | da verificare | https://arxiv.org/abs/2610.26438 | ⚠ | Provenienza + cap di size come difesa |
| POISON-ALPHA | Poisoning Agentic Alpha: Adversarial Vulnerabilities in Multi-Agent Trading Systems | da verificare | https://arxiv.org/abs/2608.24069 | ⚠ | Ogni ruolo ha la sua superficie d'attacco |

## 8. Architettura (fuori dal trading)
| Tag | Titolo | Link | Stato | Cosa ci prendiamo |
|---|---|---|---|---|
| ARTEMIS | Comparing AI Agents to Cybersecurity Professionals in Real-World Penetration Testing (Stanford, 2025) | https://arxiv.org/abs/2512.09882 | ✅ | Sotto-agenti dinamici + triage automatico dei risultati → AUDITOR |
| ARTEX | ARTEX: autonomous penetration testing that keeps its receipts | https://github.com/BaaRai/ARTEX | ✅ | Doppio grafo, findings con evidenze, autonomia con freni |

## 9. Libri gratuiti ufficiali
| Tag | Titolo | Autori | Link | Uso |
|---|---|---|---|---|
| FPP3 | Forecasting: Principles and Practice (3a ed.) | Hyndman, Athanasopoulos | https://otexts.com/fpp3/ | Baseline serie storiche |
| ISL | An Introduction to Statistical Learning (R/Python) | James, Witten, Hastie, Tibshirani | https://www.statlearning.com/ | ML e cross-validation |
| ESL | The Elements of Statistical Learning | Hastie, Tibshirani, Friedman | https://hastie.su.domains/ElemStatLearn/ | Riferimento avanzato |
| PML | Probabilistic Machine Learning: An Introduction | Murphy | https://probml.github.io/pml-book/book1.html | Incertezza e modelli probabilistici |
| CVXBOOK | Convex Optimization | Boyd, Vandenberghe | https://web.stanford.edu/~boyd/cvxbook/ | Ottimizzazione di portafoglio |
| QUANTECON | QuantEcon lectures | Sargent, Stachurski | https://quantecon.org | Markov chain, filtri, programmazione dinamica |
