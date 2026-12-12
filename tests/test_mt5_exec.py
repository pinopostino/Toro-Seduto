from datetime import datetime
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd
import pytest

from tests.fake_mt5 import FakeMT5
from toro import journal, run
from toro.mt5.adapter import ExecutionAdapter, OrderError
from toro.mt5.client import MT5Client
from toro.risk import state as state_mod
from toro.risk.gate import check_entry, kill_switch, update_from_deals
from toro.risk.state import RiskState

RISK = {"per_trade": {"max_risk_pct_equity": 0.5}, "portfolio": {"max_open_risk_pct": 3.0, "max_positions": 6},
        "kill_switch": {"daily_loss_pct": 2.0, "weekly_loss_pct": 5.0, "max_drawdown_pct": 15.0,
                        "max_consecutive_api_errors": 3},
        "governor": {"max_new_trades_per_day": 3, "cooldown_after_stop_hours": 12, "cooldown_after_3_losses_hours": 48},
        "mt5": {"max_spread_multiple": 2.0, "min_margin_level_pct": 500}}
STRATEGY = {"universes": {"u": ["SYM"]}, "active_universe": "u",
            "edges": [{"id": "TSMOM_VT_v0", "universe": "active_universe", "signal": {"lookbacks_days": [20, 60, 120]}}]}
BROKER = {"time": {"server_time": "fixed:+2"}, "magic_numbers": {"TSMOM_VT_v0": 710001}, "symbols": {"SYM": "SYM"},
          "orders": {"filling_preference": ["IOC", "FOK", "RETURN"], "deviation_points": 20}}
NOW = datetime(2026, 1, 1, 12, 0)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(journal, "JOURNAL", tmp_path / "journal")
    monkeypatch.setattr(state_mod, "STATE_FILE", tmp_path / "state.json")


def client(**kw):
    return MT5Client(mt5=FakeMT5(**kw), broker_cfg=BROKER)


def signals(side=1, entry=100.0, stop=98.0, trailing=97.5, exit_reason=None, size=1.0):
    def fn(h4, d1, params):
        idx = h4.index[-3:]
        return pd.DataFrame({"side": [0, 0, side], "entry": [np.nan, np.nan, entry], "stop": [np.nan, np.nan, stop],
                             "trailing_stop": [np.nan, np.nan, trailing], "exit_reason": [None, None, exit_reason],
                             "size_multiplier": [0.0, 0.0, size]}, index=idx)
    return fn


# --- client / time -------------------------------------------------------------
def test_rates_drop_forming_bar_and_convert_to_utc():
    c = client()
    df = c.rates("SYM", "H4", 50)
    assert len(df) == 49                                   # forming bar removed
    last_server = pd.Timestamp(c.mt5.now - 4 * 3600 + 4 * 3600 - 4 * 3600, unit="s")
    assert df.index[-1] == last_server - pd.Timedelta(hours=2)


# --- adapter -------------------------------------------------------------------
def test_filling_prefers_ioc_then_fok():
    assert ExecutionAdapter(client(filling_mode=2)).filling({"filling_mode": 2}) == 1
    assert ExecutionAdapter(client(filling_mode=1)).filling({"filling_mode": 1}) == 0


def test_check_rejection_blocks_and_send_retries_on_requote():
    c = client()
    a = ExecutionAdapter(c)
    spec = c.spec("SYM")
    req = a.build_entry("SYM", spec, 1, 0.5, 98.0, 710001, "TS-a-very-long-comment-over-25-chars")
    assert len(req["comment"]) <= 25 and req["sl"] == 98.0 and req["magic"] == 710001
    c.mt5.check_retcode = 10019
    with pytest.raises(OrderError):
        a.check(req)
    c.mt5.send_retcodes = [10004, 10009]
    assert a.send(req)["retcode"] == 10009 and len(c.mt5.sent) == 2


def test_stop_only_tightens_and_respects_stops_level():
    c = client(stops_level=10)
    a = ExecutionAdapter(c)
    spec = c.spec("SYM")
    pos = {"ticket": 7, "symbol": "SYM", "side": 1, "volume": 1.0, "price_open": 99.0, "sl": 98.0, "tp": 0.0, "magic": 1}
    assert a.tighten_sl(pos, spec, 97.0) == "not tighter"
    assert "too close" in a.tighten_sl(pos, spec, 99.95)      # 5 pts from bid, broker needs 10
    assert a.tighten_sl(pos, spec, 99.0).startswith("stop moved") and c.mt5.sent[-1]["action"] == 6


# --- gate ----------------------------------------------------------------------
def gate(**over):
    base = dict(symbol="SYM", risk_cash=50.0, equity=10_000.0, open_risk_cash=0.0, n_positions=0, spread_points=2,
                median_spread_points=2, margin_level_after=2000.0, trade_allowed=True, state=RiskState(), cfg=RISK,
                now_utc=NOW)
    base.update(over)
    return check_entry(**base)


def test_gate_limits():
    assert gate().allowed
    assert not gate(risk_cash=80.0).allowed                         # 0.8% > 0.5%
    assert not gate(spread_points=5).allowed                        # > 2x median
    assert not gate(n_positions=6).allowed
    s = RiskState(last_stop={"SYM": datetime(2026, 1, 1, 6, 0).isoformat()})
    assert not gate(state=s).allowed                                # cooldown after stop


def test_three_losses_halve_size_and_stop_sets_cooldown():
    s = RiskState()
    deals = [NS(ticket=i, time=i, magic=1, entry=1, profit=-10.0, swap=0.0, commission=0.0,
                reason=4 if i == 3 else 0, symbol="SYM") for i in (1, 2, 3)]
    update_from_deals(s, deals, {1}, FakeMT5(), RISK, NOW)
    assert s.consecutive_losses == 3 and gate(state=s).size_multiplier == 0.5 and "SYM" in s.last_stop


def test_kill_switch_daily_and_drawdown():
    s = RiskState(day_start_equity=10_000, week_start_equity=10_000, peak_equity=10_000)
    assert kill_switch(s, 9_850, RISK) is None
    assert kill_switch(s, 9_790, RISK) == "daily"
    assert kill_switch(RiskState(peak_equity=12_000), 10_100, RISK) == "drawdown"


# --- runner --------------------------------------------------------------------
def test_dry_run_decides_but_sends_nothing():
    c = client()
    d = run.run_once(c, "dry-run", NOW, RiskState(), (RISK, STRATEGY, BROKER), signals())
    assert d[-1]["action"] == "would_enter" and c.mt5.sent == []


def test_demo_enters_once_per_bar_with_server_side_stop():
    c, s = client(), RiskState()
    d = run.run_once(c, "demo", NOW, s, (RISK, STRATEGY, BROKER), signals())
    assert d[-1]["action"] == "enter" and len(c.mt5.sent) == 1
    order = c.mt5.sent[0]
    assert order["sl"] == 98.0 and order["magic"] == 710001 and order["type"] == 0
    risk_pct = d[-1]["risk_pct"]
    assert 0 < risk_pct <= 0.5
    run.run_once(c, "demo", NOW, s, (RISK, STRATEGY, BROKER), signals())   # same closed bar again
    assert len(c.mt5.sent) == 1


def test_refuses_real_account():
    with pytest.raises(run.RefuseToTrade):
        run.run_once(client(trade_mode=2), "demo", NOW, RiskState(), (RISK, STRATEGY, BROKER), signals())


def test_exit_when_strategy_flat():
    c = client()
    c.mt5.positions = [NS(ticket=5, symbol="SYM", type=0, volume=0.3, price_open=99.0, sl=98.0, tp=0.0,
                          magic=710001, comment="TS")]
    d = run.run_once(c, "demo", NOW, RiskState(), (RISK, STRATEGY, BROKER), signals(side=0, entry=np.nan,
                                                                                        exit_reason="signal_flip"))
    assert d[-1]["action"] == "exit" and c.mt5.sent[-1]["position"] == 5 and c.mt5.sent[-1]["type"] == 1


def test_kill_switch_flattens_in_demo():
    c = client(equity=9_700)
    c.mt5.positions = [NS(ticket=5, symbol="SYM", type=0, volume=0.3, price_open=99.0, sl=98.0, tp=0.0,
                          magic=710001, comment="TS")]
    s = RiskState(day=NOW.date().isoformat(), day_start_equity=10_000, week="2026-W01", week_start_equity=10_000,
                  peak_equity=10_000)
    d = run.run_once(c, "demo", NOW, s, (RISK, STRATEGY, BROKER), signals())
    assert d[-1]["action"] == "kill" and c.mt5.sent[-1]["position"] == 5 and s.kill == "daily"
