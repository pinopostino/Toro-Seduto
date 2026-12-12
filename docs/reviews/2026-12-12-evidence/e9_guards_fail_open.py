"""E9 - toro/guards: what audit() + decide() return for malformed or edge-case agent reports.

Shows: a veto from a gate agent (RISK, DATA_QA) is discarded when the report is malformed, while a missing
report vetoes; a dossier without `asof` cancels every veto; decide() returns a non-zero final_size on VETO;
unknown verdict strings approve; injection flags and RED_TEAM's `strongest` attack are not read.
Pure functions only: no network, no LLM, no files.
"""
import sys

sys.dont_write_bytecode = True
import _common  # noqa: F401  (puts the repository on sys.path)
from toro.guards import audit, decide

REQUIRED = ["DATA_QA", "SENTINEL", "NEWS", "DERIV", "RISK"]
DOSSIER = {"dossier_id": "D1", "asof": "2026-12-10T12:00:00Z",
           "evidence": [{"ev_id": "e1", "ts": "2026-12-10T08:00:00Z"}]}


def rep(agent, verdict="APPROVE", conf=0.8, text="ok", evs=("e1",), **extra):
    return {"agent": agent, "dossier_id": "D1", "verdict": verdict, "claims": [{"text": text, "ev": list(evs)}],
            "invalidation": "x", "confidence": conf, "injection_suspected": False, **extra}


def others():
    return [rep("DATA_QA"), rep("SENTINEL"), rep("NEWS"), rep("DERIV")]


def run(label, reports, dossier=DOSSIER, required=REQUIRED, size=1.0, audited=True):
    result = audit(dossier, reports) if audited else {"reports": reports, "invalid_reports": []}
    out = decide(result["reports"], size, required)
    print(f"  {label:58s} -> {out['verdict']:11s} final_size={out['final_size']:.3f} path={out['decision_path']}"
          f"{' invalidated=' + str(result['invalid_reports']) if result['invalid_reports'] else ''}")


print("audit() then decide(), engine_size 1.0:")
run("RISK VETO, well-formed", others() + [rep("RISK", "VETO", 0.9)])
run("RISK report missing", others())
run("RISK VETO, claim text of 161 characters", others() + [rep("RISK", "VETO", 0.9, text="x" * 161)])
run("RISK VETO, confidence written as 85", others() + [rep("RISK", "VETO", 85)])
run("RISK verdict 'VETO.' (trailing dot)", others() + [rep("RISK", "VETO.", 0.9)])
run("RISK VETO citing an ev_id that is not in the dossier", others() + [rep("RISK", "VETO", 0.9, evs=("e9",))])
run("DATA_QA VETO with no claims (a code check has no ev_id)",
    [{**rep("DATA_QA", "VETO", 1.0), "claims": []}, rep("SENTINEL"), rep("NEWS"), rep("DERIV"), rep("RISK")])
run("dossier without `asof`, RISK VETO and NEWS VETO",
    [rep("DATA_QA"), rep("SENTINEL"), rep("NEWS", "VETO", 0.9), rep("DERIV"), rep("RISK", "VETO", 0.9)],
    dossier={k: v for k, v in DOSSIER.items() if k != "asof"})
run("RISK report written for another dossier_id", others() + [{**rep("RISK"), "dossier_id": "OTHER"}])
run("NEWS and DERIV both set injection_suspected",
    [rep("DATA_QA"), rep("SENTINEL"), rep("NEWS", injection_suspected=True), rep("DERIV", injection_suspected=True),
     rep("RISK")])

print("decide() alone:")
run("RISK verdict 'veto' (lower case)", others() + [rep("RISK", "veto")], audited=False)
run("no reports, required_agents=[]", [], required=[], audited=False)
run("RISK VETO, engine_size 2.0", others() + [rep("RISK", "VETO", 0.9)], size=2.0, audited=False)
run("RISK DELAY(3), engine_size 2.0", others() + [rep("RISK", "DELAY(3)")], size=2.0, audited=False)
run("RISK missing, engine_size 2.0", others(), size=2.0, audited=False)
run("NEWS VETO at confidence 0.4 plus three REDUCE(0.5)",
    [rep("DATA_QA", "REDUCE(0.5)"), rep("SENTINEL", "REDUCE(0.5)"), rep("NEWS", "VETO", 0.4),
     rep("DERIV", "REDUCE(0.5)"), rep("RISK")], audited=False)
attacks = [{"class": 4, "claim": "c", "ev": ["e1"], "p": 0.1, "loss_R": 1.0},
           {"class": 2, "claim": "c", "ev": ["e1"], "p": 0.9, "loss_R": 2.0}]
run("RED_TEAM: strongest attack is the second one, p*loss_R=1.8",
    others() + [rep("RISK"), {**rep("RED_TEAM"), "attacks": attacks, "strongest": 1}], audited=False)
