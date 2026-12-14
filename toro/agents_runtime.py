from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

from toro import journal
from toro.guards.auditor import audit
from toro.guards.capo import decide
from toro.llm.client import complete
from toro.paths import ROOT

ROLE_PROMPTS = {
    "NEWS": "agents/intel/news.md",
    "DERIV": "agents/intel/deriv.md",
    "RISK": "agents/risk/risk.md",
}
_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def routing() -> dict:
    return yaml.safe_load(_read("config/routing.yaml"))


def active_roles(cfg: dict | None = None) -> list[str]:
    cfg = cfg or routing()
    return [r for r in (cfg.get("active_llm_agents") or []) if r in ROLE_PROMPTS]


def mode(cfg: dict | None = None) -> str:
    cfg = cfg or routing()
    return str(cfg.get("evaluation_mode", "shadow"))


def tier_for(role: str, cfg: dict | None = None) -> str:
    cfg = cfg or routing()
    tiers = cfg.get("tiers") or {}
    return str(tiers.get(role) or tiers.get("default") or "fast")


def _num(value) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def build_dossier(*, symbol: str, bar: str, now_utc: datetime, side: int, entry: float | None,
                  stop: float | None, lots: float, risk_pct: float, equity: float,
                  open_risk_pct: float, margin_level: float | None, spread_points: float,
                  median_spread: float | None, gate=None, h4=None, spec: dict | None = None,
                  edge_id: str = "TSMOM_VT_v0") -> dict:
    asof = (now_utc.replace(tzinfo=timezone.utc) if now_utc.tzinfo is None
            else now_utc.astimezone(timezone.utc)).isoformat()
    spec = spec or {}
    closes = h4["close"].tail(21) if h4 is not None and "close" in h4 else None
    vol = _num(closes.pct_change().std()) if closes is not None else None
    trend = _num(closes.iloc[-1] / closes.iloc[0] - 1) if closes is not None and len(closes) > 1 else None
    reasons = list(getattr(gate, "reasons", []) or [])
    gate_allowed = bool(getattr(gate, "allowed", True))

    def ev(ev_id: str, kind: str, source: str, payload: dict) -> dict:
        return {"ev_id": ev_id, "type": kind, "source": source, "ts": asof, "payload": payload}

    evidence = [
        ev("ev_signal", "signal", "engine", {
            "symbol": symbol, "bar": bar, "edge_id": edge_id, "side": side,
            "entry": _num(entry), "stop": _num(stop), "volume_lots": _num(lots),
            "risk_pct_equity": _num(risk_pct),
        }),
        ev("ev_price", "price", "MT5", {
            "symbol": symbol, "spread_points": _num(spread_points),
            "median_spread_points": _num(median_spread),
            "h4_20bar_vol": vol, "h4_20bar_return": trend,
        }),
        ev("ev_account", "account", "MT5", {
            "equity": _num(equity), "open_risk_pct": _num(open_risk_pct),
            "margin_level": _num(margin_level),
        }),
        ev("ev_code_gate", "risk_gate", "code", {
            "allowed": gate_allowed, "reasons": reasons,
            "hard_limits_enforced": True,
        }),
        ev("ev_carry", "carry", "MT5", {
            "swap_long": _num(spec.get("swap_long")), "swap_short": _num(spec.get("swap_short")),
            "swap_triple_day": _num(spec.get("swap_triple_day")),
            "funding": None, "open_interest": None,
        }),
        ev("ev_news", "news", "none", {"items": [], "note": "no live news feed configured"}),
    ]
    return {
        "dossier_id": f"{symbol}-{bar}",
        "asof": asof,
        "signal": evidence[0]["payload"],
        "portfolio": evidence[2]["payload"],
        "evidence": evidence,
        "prior_reports": [],
    }


def _parse(text: str) -> dict:
    match = _JSON_BLOCK.search(text or "")
    if not match:
        raise ValueError("no JSON object in reply")
    return json.loads(match.group(0))


def evaluate(dossier: dict, cfg: dict | None = None, roles: list[str] | None = None,
             call=complete) -> dict:
    cfg = cfg or routing()
    roles = roles if roles is not None else active_roles(cfg)
    system_base = _read("agents/CORE.md") + "\n\n" + _read("knowledge/RULES.md")
    reports: list[dict] = []
    errors: list[dict] = []

    retry_tiers = []
    llm_tiers = (cfg.get("llm") or {}).get("tiers") or {}
    if "nvidia" in llm_tiers:
        retry_tiers.append("nvidia")

    for role in roles:
        system = (
            system_base + "\n\n" + _read(ROLE_PROMPTS[role]) + "\n\n"
            + "Return only one JSON object matching the envelope. "
            + "dossier_id must be " + dossier["dossier_id"] + ". "
            + "Each claim must be an object with text and ev. "
            + "Cite only ev_id values present in the dossier evidence. "
            + "If data for your domain is missing, output ABSTAIN."
        )
        user = json.dumps(dossier, default=str)
        report = None
        last_error = None
        for tier in [tier_for(role, cfg)] + retry_tiers:
            try:
                result = call(tier, system=system, user=user, json_mode=True)
                report = _parse(result.text)
                if not isinstance(report, dict):
                    raise ValueError("reply is not a JSON object")
                claims = report.get("claims")
                if not isinstance(claims, list) or any(not isinstance(c, dict) for c in claims):
                    raise ValueError("claims must be objects")
                report.setdefault("agent", role)
                report.setdefault("dossier_id", dossier["dossier_id"])
                report.setdefault("invalidation", "")
                report.setdefault("confidence", 0.5)
                report.setdefault("injection_suspected", False)
                break
            except Exception as e:
                last_error = e
                report = None
        if report is None:
            errors.append({"agent": role, "error": f"{type(last_error).__name__}: {str(last_error)[:200]}"})
            report = {
                "agent": role, "dossier_id": dossier["dossier_id"], "verdict": "ABSTAIN",
                "claims": [], "invalidation": "agent unavailable", "confidence": 0.0,
                "injection_suspected": False,
            }
        reports.append(report)

    audited = audit(dossier, reports)
    usable = [r for r in audited["reports"] if not r.get("reason") and not r.get("invalidated")]
    decision = decide(usable, engine_size=1.0, required_agents=[])
    return {
        "reports": reports,
        "audit": {k: v for k, v in audited.items() if k != "reports"},
        "decision": decision,
        "errors": errors,
        "mode": mode(cfg),
        "verdict": decision["verdict"],
        "factor": decision["final_size"],
    }


def journal_decision(dossier: dict, result: dict) -> dict:
    return journal.write({
        "action": "agents",
        "dossier_id": dossier["dossier_id"],
        "symbol": dossier["signal"].get("symbol", ""),
        "mode": result["mode"],
        "verdict": result["verdict"],
        "factor": round(result["factor"], 4),
        "decision_path": result["decision"].get("decision_path", []),
        "errors": result["errors"],
        "reports": [
            {"agent": r.get("agent"), "verdict": r.get("verdict"),
             "confidence": r.get("confidence"), "invalidated": bool(r.get("invalidated")) or r.get("reason")}
            for r in result["reports"]
        ],
    })
