"""Run the desk on one dossier: code gates + LLM agents in parallel -> AUDITOR -> CAPO.

MVP (config/routing.yaml): LLM agents = active_llm_agents (NEWS, DERIV, RISK); DATA_QA and SENTINEL are code.
evaluation_mode shadow: the decision is recorded, the engine's order is unchanged.
Every dossier is saved whole in data/dossiers/YYYY-MM/<dossier_id>.json (append-only).
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone

import yaml

from toro.agents.prompts import roles, system_prompt
from toro.guards.auditor import audit
from toro.guards.capo import decide
from toro.llm import complete
from toro.llm.errors import LLMError
from toro.llm.providers import extract_json
from toro.paths import CONFIG, DATA

DOSSIERS = DATA / "dossiers"
GATE_CODE_AGENTS = ("DATA_QA", "SENTINEL")
VIEWS = {   # evidence types each agent sees (tokens are a budget; everything else stays out)
    "NEWS": {"signal", "market", "news"},
    "DERIV": {"signal", "market", "mt5_swap", "funding", "open_interest", "options_dvol"},
    "RISK": {"signal", "market", "risk_checks", "mt5_swap"},
}


def load_routing() -> dict:
    return yaml.safe_load((CONFIG / "routing.yaml").read_text(encoding="utf-8")) or {}


def _render(agent: str, dossier: dict) -> str:
    """User message: dossier header + the agent's evidence; untrusted payloads wrapped in <untrusted>."""
    view = VIEWS.get(agent)
    head = {k: dossier[k] for k in ("dossier_id", "asof", "signal", "portfolio")}
    lines = [f"AGENT: {agent}", "DOSSIER:", json.dumps(head, separators=(",", ":")), "EVIDENCE:"]
    for e in dossier["evidence"]:
        if view and e["type"] not in view:
            continue
        item = {k: e[k] for k in ("ev_id", "type", "source", "ts")}
        if e.get("quarantined"):
            item["payload"] = "[quarantined by SENTINEL: injection suspected]"
            lines.append(json.dumps(item, separators=(",", ":")))
        elif e.get("trusted", True):
            item["payload"] = e["payload"]
            lines.append(json.dumps(item, separators=(",", ":")))
        else:
            item["payload"] = e["payload"]
            lines.append("<untrusted>" + json.dumps(item, separators=(",", ":"), ensure_ascii=False) + "</untrusted>")
    if dossier.get("notes"):
        lines.append("MISSING/NOTES: " + "; ".join(dossier["notes"]))
    lines.append(f'Reply with ONE JSON object only (CORE envelope + your role fields), "agent":"{agent}", '
                 f'"dossier_id":"{dossier["dossier_id"]}". Cite ev_ids from EVIDENCE only.')
    return "\n".join(lines)


def _normalize(agent: str, dossier_id: str, obj: dict) -> dict:
    rep = dict(obj)
    rep["agent"], rep["dossier_id"] = agent, dossier_id
    rep["verdict"] = str(rep.get("verdict", "ABSTAIN")).strip().upper().replace(" ", "")
    try:
        rep["confidence"] = float(rep.get("confidence", 0.0))
    except (TypeError, ValueError):
        rep["confidence"] = 0.0
    rep.setdefault("invalidation", "")
    rep["injection_suspected"] = bool(rep.get("injection_suspected", False))
    claims = []
    for c in rep.get("claims") or []:
        if isinstance(c, dict):
            evs = c.get("ev") or []
            claims.append({**c, "text": str(c.get("text", ""))[:160], "ev": [evs] if isinstance(evs, str) else list(evs)})
    rep["claims"] = claims
    return rep


def run_llm_agent(agent: str, dossier: dict, routing: dict, rotate: int = 0, llm=complete, retries: int = 1) -> dict:
    role = roles()[agent]
    target = ((routing.get("llm") or {}).get("agent_routing") or {}).get(agent)
    system, user = system_prompt(agent), _render(agent, dossier)
    errors = []
    for attempt in range(retries + 1):
        try:
            r = llm(role["tier"], system=system, user=user, json_mode=True, target=target, rotate=rotate + attempt)
        except LLMError as e:
            errors.append(f"{e.__class__.__name__}: {e}")
            continue
        try:
            rep = _normalize(agent, dossier["dossier_id"], extract_json(r.text))
        except ValueError as e:
            errors.append(f"{r.provider}:{r.model}: {e}")
            user += "\nYour previous reply was not valid JSON. Return ONLY the JSON object."
            continue
        rep["_model"] = f"{r.provider}:{r.model}" + (" (fallback)" if r.fallback_used else "")
        return rep
    return {"agent": agent, "dossier_id": dossier["dossier_id"], "verdict": "ABSTAIN", "claims": [],
            "invalidation": "", "confidence": 0.0, "injection_suspected": False, "error": " | ".join(errors)[:500]}


def code_reports(dossier: dict) -> list[dict]:
    """DATA_QA and SENTINEL are deterministic in the MVP (routing.yaml code_only_in_mvp)."""
    by_type = {}
    for e in dossier["evidence"]:
        by_type.setdefault(e["type"], e)
    sig, mkt = by_type.get("signal"), by_type.get("market")
    ok = bool(sig and mkt and mkt["payload"].get("atr14_d1"))
    data_qa = {"agent": "DATA_QA", "dossier_id": dossier["dossier_id"], "verdict": "APPROVE" if ok else "VETO",
               "claims": [{"text": "signal computed by code on closed bars; D1 market data present" if ok
                           else "market data missing or unusable", "ev": [x["ev_id"] for x in (sig, mkt) if x]
                           or ["none"]}],
               "invalidation": "bar gaps or stale quotes", "confidence": 0.9 if ok else 1.0,
               "injection_suspected": False}
    quarantined = [e["ev_id"] for e in dossier["evidence"] if e.get("quarantined")]
    sentinel = {"agent": "SENTINEL", "dossier_id": dossier["dossier_id"], "verdict": "APPROVE",
                "claims": [{"text": (f"{len(quarantined)} untrusted items quarantined, hidden from agents"
                                     if quarantined else "no injection patterns in untrusted evidence"),
                            "ev": [sig["ev_id"]] if sig else ["none"]}],
                "invalidation": "injection pattern not covered by the scanner", "confidence": 0.8,
                "injection_suspected": bool(quarantined), "quarantined": quarantined}
    return [data_qa, sentinel]


def review(dossier: dict, routing: dict | None = None, llm=complete, save: bool = True) -> dict:
    routing = routing or load_routing()
    agents = list(routing.get("active_llm_agents") or [])
    budget = routing.get("dossier_budget") or {}
    max_calls = int(budget.get("max_llm_calls", 14))
    wall = float(budget.get("max_wall_seconds", 180))
    start = time.perf_counter()

    reports = code_reports(dossier)
    retries = 1 if 2 * len(agents) <= max_calls else 0
    pool = ThreadPoolExecutor(max_workers=max(1, len(agents)))
    futures = {pool.submit(run_llm_agent, a, dossier, routing, i * 3, llm, retries): a for i, a in enumerate(agents)}
    done, pending = wait(futures, timeout=wall)
    pool.shutdown(wait=False, cancel_futures=True)
    llm_reports = [f.result() for f in done]
    timed_out = [futures[f] for f in pending]
    reports += sorted(llm_reports, key=lambda r: agents.index(r["agent"]))

    failed = [r["agent"] for r in llm_reports if r.get("error")]
    audited = audit(dossier, reports)
    present = [r for r in audited["reports"] if not (r.get("agent") in failed)]
    decision = decide(present, 1.0, list(GATE_CODE_AGENTS) + agents)
    decision.update({"mode": routing.get("evaluation_mode", "shadow"), "timed_out": timed_out,
                     "failed_agents": failed, "seconds": round(time.perf_counter() - start, 1)})

    out = {**dossier, "reports": audited["reports"], "audit": {k: audited[k] for k in
                                                               ("rejected", "duplicates", "invalid_reports")},
           "decision": decision}
    if save:
        save_dossier(out)
    return out


def save_dossier(d: dict) -> None:
    folder = DOSSIERS / datetime.now(timezone.utc).strftime("%Y-%m")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{d['dossier_id']}.json"
    n = 1
    while path.exists():
        n += 1
        path = folder / f"{d['dossier_id']}-{n}.json"
    path.write_text(json.dumps(d, indent=1, default=str, ensure_ascii=False), encoding="utf-8")


def summary(d: dict) -> dict:
    dec = d["decision"]
    return {"dossier_id": d["dossier_id"], "verdict": dec["verdict"], "final_size": round(dec["final_size"], 3),
            "mode": dec.get("mode"), "reason": dec.get("reason"), "failed": dec.get("failed_agents"),
            "reports": [{"agent": r.get("agent"), "verdict": r.get("verdict"), "conf": r.get("confidence"),
                         "model": r.get("_model"), "why": r.get("reason") or r.get("error")}
                        for r in d["reports"]]}
