"""Code-only AUDITOR: triage claims and keep only receipts that survive.

Prompt reference: ``agents/adversarial/auditor.md`` —
"1. Exists ... 3. Point-in-time ... 4. Independence ... Then per agent:
report_valid = ≥1 surviving claim supports its verdict. Invalid reports become
ABSTAIN for CAPO." ``schemas/report.schema.json`` is mirrored by the pydantic model
below; malformed reports are turned into ABSTAIN with reason ``schema``.

Pure and deterministic: no I/O, no network, no LLM. Inputs are not mutated.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

_VERDICT_PATTERN = (
    r"^(APPROVE|VETO|ABSTAIN|REDUCE\((0?\.\d+)\)|DELAY\(\d+\)|EXIT\((0?\.\d+|1)\))$"
)

_Agent = Literal[
    "CAPO", "MACRO", "NEWS", "SOCIAL", "ONCHAIN", "DERIV", "REGIME", "MICRO",
    "QUANT", "STAT_VALIDATOR", "DATA_QA", "RED_TEAM", "AUDITOR", "RISK",
    "PORTFOLIO", "EXECUTION", "JOURNAL", "RESEARCHER", "SENTINEL",
]


class ClaimModel(BaseModel):
    """One claim of schemas/report.schema.json (extra keys are allowed)."""

    model_config = ConfigDict(extra="allow")

    text: str = Field(max_length=160)
    ev: list[str] = Field(min_length=1)


class ReportModel(BaseModel):
    """Pydantic equivalent of schemas/report.schema.json."""

    model_config = ConfigDict(extra="allow")

    agent: _Agent
    dossier_id: str
    verdict: str = Field(pattern=_VERDICT_PATTERN)
    claims: list[ClaimModel]
    invalidation: str
    confidence: float = Field(ge=0.0, le=1.0)
    injection_suspected: bool


def _to_utc_dt(value: object) -> datetime:
    """Parse an ISO-8601 timestamp (or datetime) into an aware UTC datetime."""
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _agent_of(report: object) -> str:
    if isinstance(report, dict):
        return str(report.get("agent", ""))
    return ""


def audit(dossier: dict, reports: list[dict]) -> dict:
    """Validate and triage ``reports`` against ``dossier['evidence']``.

    Returns ``{"rejected", "duplicates", "invalid_reports", "reports"}``. Every
    returned report is a copy; invalid ones carry verdict ``ABSTAIN`` and a
    ``reason`` (``schema`` or ``no_valid_claims``).
    """
    if not isinstance(dossier, dict):
        raise TypeError("audit expects a dossier dict")

    evidence: dict[str, dict] = {}
    for item in dossier.get("evidence") or []:
        if isinstance(item, dict) and "ev_id" in item:
            evidence[str(item["ev_id"])] = item

    asof: datetime | None = None
    if dossier.get("asof"):
        try:
            asof = _to_utc_dt(dossier["asof"])
        except (TypeError, ValueError):
            asof = None  # no usable cutoff: point-in-time check cannot fire

    rejected: list[dict] = []
    duplicates: list[dict] = []
    invalid_reports: list[str] = []
    audited: list[dict] = []
    seen_ev: dict[str, tuple[str, int]] = {}

    for report in reports or []:
        # Structure first: a malformed report never gets its claims evaluated.
        if not isinstance(report, dict):
            audited.append({"verdict": "ABSTAIN", "reason": "schema"})
            invalid_reports.append("")
            continue
        try:
            ReportModel.model_validate(report)
        except ValidationError:
            audited.append({**report, "verdict": "ABSTAIN", "reason": "schema"})
            invalid_reports.append(_agent_of(report))
            continue

        agent = _agent_of(report)
        surviving: list[tuple[int, dict, list[str]]] = []

        for claim_idx, claim in enumerate(report.get("claims") or []):
            ev_ids = [str(ev) for ev in (claim.get("ev") or [])]
            reason: str | None = None

            # 1. Exists.
            if any(ev not in evidence for ev in ev_ids):
                reason = "missing_ev"
            # 3. Point-in-time (None = lacking a usable asof -> reject fail-safe).
            if reason is None:
                for ev in ev_ids:
                    try:
                        ts = _to_utc_dt(evidence[ev].get("ts"))
                    except (TypeError, ValueError):
                        reason = "lookahead"
                        break
                    if asof is None or ts > asof:
                        reason = "lookahead"
                        break
            # Quarantined evidence never supports a claim (SENTINEL check 1).
            if reason is None:
                if any(evidence[ev].get("quarantined") is True for ev in ev_ids):
                    reason = "quarantined"

            if reason is not None:
                rejected.append({"agent": agent, "claim_idx": claim_idx, "reason": reason})
                continue

            surviving.append((claim_idx, claim, ev_ids))

            # 4. Independence: same ev_id across different agents counts once.
            shared = [
                ev for ev in ev_ids
                if ev in seen_ev and seen_ev[ev][0] != agent
            ]
            if shared:
                first_agent, first_idx = seen_ev[shared[0]]
                duplicates.append({
                    "agent": agent,
                    "claim_idx": claim_idx,
                    "ev": shared,
                    "duplicate_of": {"agent": first_agent, "claim_idx": first_idx},
                })
            for ev in ev_ids:
                seen_ev.setdefault(ev, (agent, claim_idx))

        if surviving:
            audited.append(dict(report))
        else:
            invalid_reports.append(agent)
            audited.append({**report, "verdict": "ABSTAIN", "reason": "no_valid_claims"})

    return {
        "rejected": rejected,
        "duplicates": duplicates,
        "invalid_reports": invalid_reports,
        "reports": audited,
    }
