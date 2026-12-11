<div align="center">

# 🐂 Toro Seduto

**Trading autonomo che tiene le ricevute.**

Desk multi-agente: un motore quantitativo propone, 19 agenti specializzati esaminano, il codice protegge il capitale.
Entra raramente. Entra bene. Sopravvive sempre.

[![CI](https://github.com/pinopostino/Toro-Seduto/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/pinopostino/Toro-Seduto/actions/workflows/ci.yml)
![Status](https://img.shields.io/badge/fase-0%20fondamenta-8a6d3b)
![Mode](https://img.shields.io/badge/mode-paper-2f6f4e)
![Agents](https://img.shields.io/badge/agenti-19-5b4b8a)
![Sources](https://img.shields.io/badge/fonti-90%2B-3b6e8a)

[Architettura](docs/ARCHITECTURE.md) · [Agenti](agents/) · [Regole](knowledge/RULES.md) · [Libreria](docs/research/LIBRARY.md) · [Piano](PLAN.md) · [Sicurezza](SECURITY.md)

</div>

---

Toro Seduto non è un chatbot che indovina il prezzo. È un desk di trading sistematico organizzato come un fondo:

- **Il motore propone, gli agenti filtrano.** Un motore deterministico genera segnali solo da edge validati statisticamente. Gli agenti LLM possono approvare, ridurre, rinviare o bloccare un trade. Non possono crearne uno né aumentare la size.
- **Ricevute per ogni decisione.** Ogni affermazione di un agente cita un'evidenza con hash e timestamp. L'AUDITOR scarta tutto ciò che non ha prove. Ogni decisione si può rieseguire identica.
- **Autonomia con freni.** Limiti di rischio nel codice (non nei prompt), kill-switch, governor contro l'overtrading, budget per dossier, approvazione umana sopra una soglia di rischio.
- **Statistica onesta.** Deflated Sharpe, probabilità di overfitting del backtest, CV purgata, trial log obbligatorio, costi reali. Lo strato LLM si valida solo in avanti, perché un LLM ricorda il passato.
- **Sicuro per costruzione.** Gli LLM non hanno chiavi né accesso a internet. Il testo esterno è sempre trattato come dato non fidato e un agente dedicato (SENTINEL) caccia prompt injection e news false.

## Il desk

| Desk | Agenti |
|---|---|
| 🎖️ Command | **CAPO**: orchestra e decide |
| 🛡️ Security | **SENTINEL**: injection, spoofing, integrità degli agenti |
| 📐 Quant | **DATA_QA** · **QUANT** · **STAT_VALIDATOR** |
| 📡 Intel | **MACRO** · **NEWS** · **SOCIAL** · **ONCHAIN** · **DERIV** |
| 🌡️ Market | **REGIME** · **MICRO** |
| ⚔️ Adversarial | **RED_TEAM** (pre-mortem) · **AUDITOR** (triage delle prove) |
| 🧱 Risk | **RISK** (veto assoluto) · **PORTFOLIO** |
| ⚡ Execution | **EXECUTION** |
| 🧠 Memory | **JOURNAL** · **RESEARCHER** |

```mermaid
flowchart LR
  ENG["⚙️ ENGINE<br/>segnale validato"] --> GATE1["🔒 risk.yaml<br/>pre-check"]
  GATE1 --> G["DATA_QA<br/>SENTINEL"]
  G --> I["Intel · Market · Quant<br/>(in parallelo)"]
  I --> RT["RED_TEAM"]
  RT --> AU["AUDITOR"]
  AU --> RK["PORTFOLIO<br/>RISK"]
  RK --> C["CAPO"]
  C --> GATE2["🔒 risk.yaml<br/>post-check"]
  GATE2 --> EX["EXECUTION<br/>→ exchange"]
  EX --> J["JOURNAL<br/>memoria"]
```

Dettagli: doppio grafo, ciclo di decisione e freni in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Struttura

```
agents/
  CORE.md              leggi condivise da tutti gli agenti (in prompt cache)
  command/ intel/ market/ quant/ adversarial/ risk/ execution/ memory/ security/
knowledge/RULES.md     regole distillate dalla letteratura, ognuna con le sue fonti
config/
  risk.yaml            limiti rigidi, kill-switch, governor, human-in-the-loop
  routing.yaml         chi gira quando, su quale modello, con quale budget
  strategy.yaml        registro degli edge (research → paper → live → retired)
schemas/               JSON schema di dossier e report degli agenti
docs/
  ARCHITECTURE.md      architettura completa con diagrammi
  research/LIBRARY.md  90+ paper e libri gratuiti, ciascuno legato all'agente che lo usa
scripts/check_repo.py  verifica di integrità (citazioni, prompt, routing, schemi), eseguita in CI
PLAN.md                roadmap a fasi con cancelli di qualità
```

## Strategia iniziale
`TSMOM_VT_v0`: momentum time-series multi-orizzonte su crypto liquide, timeframe 4h, volatility targeting, filtro di regime, stop ATR, Kelly frazionario. È l'edge con più evidenza in letteratura ([E1–E3](knowledge/RULES.md)). Stato: **ricerca**. Diventa operativo solo dopo aver passato i gate V1–V12.

## Stato
**Fase 0: fondamenta.** Vedi [PLAN.md](PLAN.md).

```bash
python scripts/check_repo.py   # verifica di integrità del repo
```

## ⚠️ Disclaimer
Progetto di ricerca. Il trading comporta il rischio di perdere tutto il capitale investito. Nessun risultato passato o simulato garantisce risultati futuri. Non è consulenza finanziaria.
