"""Code-only CAPO decision: the numbered rules of ``agents/command/capo.md`` §2.

"2. Decide (strict order — first match wins)" is implemented literally, in the
same order. A missing required agent is the dispatch-time override from §1 line 7
("VETO 'incomplete dossier'"). Pure and deterministic; no I/O and no LLM.
"""

from __future__ import annotations

import re

_REDUCE_RE = re.compile(r"^REDUCE\((0?\.\d+)\)$")
_DELAY_RE = re.compile(r"^DELAY\((\d+)\)$")
_GATE_AGENTS = ("DATA_QA", "SENTINEL", "RISK")
_KNOWN_VERDICT_RE = re.compile(
    r"^(APPROVE|VETO|ABSTAIN|REDUCE\((0?\.\d+)\)|DELAY\(\d+\)|EXIT\((0?\.\d+|1)\))$"
)


def _verdict(report: dict) -> str:
    return str(report.get("verdict", "ABSTAIN"))


def _confidence(report: dict) -> float:
    try:
        return float(report.get("confidence", 0.0))
    except (TypeError, ValueError):
        return 0.0


def _is_invalidated(report: dict) -> bool:
    """Auditor-invalidated reports carry one of its two reasons (or a flag)."""
    return bool(report.get("invalidated")) or report.get("reason") in ("schema", "no_valid_claims")


def _reduce_factor(verdict: str) -> float | None:
    match = _REDUCE_RE.fullmatch(verdict)
    if not match:
        return None
    try:
        return min(1.0, max(0.0, float(match.group(1))))
    except ValueError:
        return 0.0


def _delay_bars(verdict: str) -> int | None:
    match = _DELAY_RE.fullmatch(verdict)
    return int(match.group(1)) if match else None


def _attack_risk(report: dict) -> float:
    """p × loss_R of RED_TEAM's top attack, or 0 when absent/refuted."""
    if report.get("attack_refuted") is True:
        return 0.0
    attack = report.get("top_attack") or report.get("attack")
    if attack is None:
        attacks = report.get("attacks") or []
        attack = attacks[0] if attacks else None
    if attack is None:
        attack = report  # some reports put p/loss_R directly in the envelope
    if not isinstance(attack, dict) or attack.get("refuted") is True:
        return 0.0

    def number(*keys: str) -> float:
        for key in keys:
            if key in attack:
                try:
                    return float(attack[key])
                except (TypeError, ValueError):
                    return 0.0
        return 0.0

    return number("p", "probability", "prob") * number("loss_R", "loss_r", "loss", "lossR")


def decide(audited_reports: list[dict], engine_size: float, required_agents: list[str]) -> dict:
    """Apply CAPO §2 rules 1-7 in order and return the single final decision.

    Returns ``{"verdict", "final_size", "decision_path"}`` (plus ``reason`` for
    an incomplete dossier). ``final_size`` is never greater than ``engine_size``.
    """
    engine = max(0.0, float(engine_size))
    reports = [r for r in (audited_reports or []) if isinstance(r, dict)]

    # Rule 2 (preprocessing): auditor-invalidated verdicts become ABSTAIN.
    effective: list[dict] = []
    rule_two = False
    for report in reports:
        if _is_invalidated(report):
            rule_two = True
            copy = dict(report)
            copy["verdict"] = "ABSTAIN"
            effective.append(copy)
        else:
            effective.append(report)

    # final_size = engine_size × Π(REDUCE factors) — rule 4's computation.
    product = 1.0
    for report in effective:
        factor = _reduce_factor(_verdict(report))
        if factor is not None:
            product *= factor
    final_size = min(engine, max(0.0, engine * product))

    # §1 line 7: missing required agent vetoes before any §2 rule applies.
    present = {str(report.get("agent", "")) for report in effective}
    missing = [agent for agent in (required_agents or []) if agent not in present]
    # A gate agent whose report was invalidated, or whose verdict is not in the schema, is an unreadable
    # gate: treat it like a missing one. Uses the reports as received, before rule 2 rewrites them.
    broken = [
        r for r in reports
        if str(r.get("agent", "")) in _GATE_AGENTS
        and (_is_invalidated(r) or not _KNOWN_VERDICT_RE.fullmatch(_verdict(r)))
    ]
    if missing or broken:
        return {
            "verdict": "VETO",
            "final_size": 0.0,
            "decision_path": [],
            "reason": "incomplete dossier",
        }

    path = [2] if rule_two else []
    verdict: str | None = None

    # Rules 1, 3, 4, 5, 6, 7 — strict order, first decisive match wins.
    if any(_verdict(r) == "VETO" and str(r.get("agent", "")) in _GATE_AGENTS for r in effective):
        verdict = "VETO"
        path.append(1)
    else:
        other_vetos = [
            r for r in effective
            if _verdict(r) == "VETO" and str(r.get("agent", "")) not in _GATE_AGENTS
        ]
        if other_vetos:
            path.append(3)
            verdict = "VETO" if any(_confidence(r) >= 0.6 for r in other_vetos) else "REDUCE(0.5)"
        # Inclusive floor: two REDUCE(0.5) give exactly 0.25 x engine_size and
        # must still VETO (per the MVP test spec), so this is <=, not <.
        elif final_size <= 0.25 * engine:
            verdict = "VETO"
            path.append(4)
        else:
            delays = [_delay_bars(_verdict(r)) for r in effective]
            delays = [d for d in delays if d is not None]
            if delays:
                verdict = f"DELAY({max(delays)})"
                path.append(5)
            elif any(
                str(r.get("agent", "")) == "RED_TEAM" and _attack_risk(r) >= 0.5
                for r in effective
            ):
                verdict = "REDUCE(0.5)"
                path.append(6)
            else:
                verdict = "APPROVE"
                path.append(7)

    # A REDUCE(0.5) verdict from rule 3/6 means "at most half of engine_size".
    if verdict == "REDUCE(0.5)":
        final_size = min(final_size, 0.5 * engine)
    # No order is sent on VETO or DELAY: the size returned must say so.
    if verdict == "VETO" or verdict.startswith("DELAY("):
        final_size = 0.0

    return {
        "verdict": verdict,
        "final_size": final_size,
        "decision_path": path,
    }
