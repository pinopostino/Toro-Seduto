import json
from datetime import datetime, timezone

import pandas as pd

from toro import agents_runtime as ar


def _dossier():
    h4 = pd.DataFrame({"close": [100.0 + i for i in range(21)],
                       "spread": [2.0] * 21})
    return ar.build_dossier(
        symbol="BTCUSD", bar="2026-12-14T08:00", now_utc=datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc),
        side=1, entry=120.0, stop=115.0, lots=0.01, risk_pct=0.5, equity=10000.0,
        open_risk_pct=0.0, margin_level=5000.0, spread_points=2.0, median_spread=2.0,
        gate=None, h4=h4, spec={"swap_long": 0.1, "swap_short": -0.1, "swap_triple_day": 0.3})


class _Reply:
    def __init__(self, text):
        self.text = text


def _report(agent, verdict, ev="ev_signal"):
    return {"agent": agent, "dossier_id": "BTCUSD-2026-12-14T08:00", "verdict": verdict,
            "claims": [{"text": "code says trend is up", "ev": [ev]}],
            "invalidation": "trend reverses", "confidence": 0.6, "injection_suspected": False}


def _call(reports):
    def fake(tier, system, user, json_mode):
        agent = "NEWS" if "NEWS —" in system else "DERIV" if "DERIV —" in system else "RISK"
        return _Reply(json.dumps(reports[agent]))
    return fake


def test_dossier_evidence_is_point_in_time():
    d = _dossier()
    assert d["asof"] == "2026-12-14T10:00:00+00:00"
    assert len({e["ev_id"] for e in d["evidence"]}) == len(d["evidence"])
    assert all(e["ts"] <= d["asof"] for e in d["evidence"])


def test_tier_mapping():
    assert ar.tier_for("NEWS") == "fast"
    assert ar.tier_for("DERIV") == "fast"
    assert ar.tier_for("RISK") == "strong"


def test_reports_can_only_reduce_size():
    reports = {"NEWS": _report("NEWS", "APPROVE"),
               "DERIV": _report("DERIV", "REDUCE(0.5)", "ev_carry"),
               "RISK": _report("RISK", "APPROVE", "ev_account")}
    result = ar.evaluate(_dossier(), call=_call(reports))
    assert result["errors"] == []
    assert result["verdict"] == "APPROVE"
    assert 0 < result["factor"] <= 0.5


def test_risk_veto_blocks_trade():
    reports = {"NEWS": _report("NEWS", "APPROVE"),
               "DERIV": _report("DERIV", "APPROVE", "ev_carry"),
               "RISK": _report("RISK", "VETO", "ev_code_gate")}
    result = ar.evaluate(_dossier(), call=_call(reports))
    assert result["verdict"] == "VETO"
    assert result["factor"] == 0.0


def test_unavailable_agent_is_recorded_and_abstains():
    reports = {"NEWS": "not json",
               "DERIV": _report("DERIV", "APPROVE", "ev_carry"),
               "RISK": _report("RISK", "APPROVE", "ev_account")}
    result = ar.evaluate(_dossier(), call=_call(reports))
    assert len(result["errors"]) == 1
    assert result["errors"][0]["agent"] == "NEWS"
    assert result["factor"] == 1.0
