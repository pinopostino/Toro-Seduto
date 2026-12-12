"""E8 - the live runner (toro/run.py) driven by the repository's fake MetaTrader module (tests/fake_mt5.py).

No terminal, no account, no orders: journal and state are redirected to a temporary folder.
(a) an entry blocked by the risk gate is never proposed again while the strategy stays "in position";
(b) the broker spec handed to the backtester carries the raw MT5 swap value and no swap_mode;
(c) how many keys of config/risk.yaml the live gate and the backtester each read.
"""
import sys

sys.dont_write_bytecode = True
import re
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from _common import ROOT
from tests.fake_mt5 import FakeMT5
from toro import journal, run
from toro.mt5.client import MT5Client
from toro.risk import state as state_mod
from toro.risk.state import RiskState

tmp = Path(tempfile.mkdtemp())
journal.JOURNAL = tmp / "journal"
state_mod.STATE_FILE = tmp / "state.json"
risk = yaml.safe_load((ROOT / "config/risk.yaml").read_text(encoding="utf-8"))
STRATEGY = {"universes": {"u": ["SYM"]}, "active_universe": "u",
            "edges": [{"id": "TSMOM_VT_v0", "universe": "active_universe", "signal": {"lookbacks_days": [20, 60, 120]}}]}
BROKER = {"time": {"server_time": "fixed:+2"}, "magic_numbers": {"TSMOM_VT_v0": 710001}, "symbols": {"SYM": "SYM"},
          "orders": {"filling_preference": ["IOC", "FOK", "RETURN"], "deviation_points": 20}}


def strategy_says(entry_on_last_bar: bool):
    """Strategy output whose last row is 'long'; with or without the entry flag."""
    def fn(h4, d1, params):
        idx = h4.index[-3:]
        entry = 100.0 if entry_on_last_bar else np.nan
        return pd.DataFrame({"side": [0, 1, 1], "entry": [np.nan, np.nan, entry], "stop": [np.nan, 98.0, 98.0],
                             "trailing_stop": [np.nan, 97.5, 97.5], "exit_reason": [None, None, None],
                             "size_multiplier": [0.0, 1.0, 1.0]}, index=idx)
    return fn


print("(a) blocked entry, then the following bars")
fake = FakeMT5(equity=100_000)
client = MT5Client(mt5=fake, broker_cfg=BROKER)
now = datetime(2026, 1, 1, 12, 0)
state = RiskState(day=now.date().isoformat(), day_start_equity=100_000, week="2026-W01", week_start_equity=100_000,
                  peak_equity=100_000, trades_today=3)                      # governor: 3 trades already today
d = run.run_once(client, "demo", now, state, (risk, STRATEGY, BROKER), strategy_says(True))
print("   bar 1:", d[-1]["action"], d[-1].get("reasons"), "| orders sent:", len(fake.sent))
for k in (1, 2, 3):
    fake.now += 4 * 3600                                                     # a new H4 bar closes
    state.trades_today = 0                                                   # the block is gone
    d = run.run_once(client, "demo", now + timedelta(hours=4 * k), state, (risk, STRATEGY, BROKER), strategy_says(False))
    print(f"   bar {k + 1}:", d[-1]["action"], "strategy side", d[-1].get("side"), "| positions at the broker:",
          len(fake.positions), "| orders sent:", len(fake.sent))

print("\n(b) spec that `toro mt5 history` saves and `toro backtest` passes to the engine")
spec = client.spec("SYM")
print("   swap_long =", spec["swap_long"], "(raw symbol_info value) | has swap_mode:", "swap_mode" in spec,
      "| engine docstring:", re.search(r"Swap rates are[^.]*\.", (ROOT / "toro/backtest/engine.py").read_text()).group(0).replace("\n", " ").replace("        ", ""))


def leaves(node, prefix=""):
    if isinstance(node, dict):
        return [x for k, v in node.items() for x in leaves(v, f"{prefix}{k}.")]
    return [prefix[:-1]]


print("\n(c) config/risk.yaml keys and who reads them")
keys = leaves(risk)
SKIP = {"mode"}   # the word appears in the code for other reasons; risk.yaml `mode` itself is never read
src_live = (ROOT / "toro/risk/gate.py").read_text() + (ROOT / "toro/run.py").read_text()
src_bt = (ROOT / "toro/backtest/engine.py").read_text()
live = [k for k in keys if k not in SKIP and re.search(rf"[\"']{k.split('.')[-1]}[\"']", src_live)]
bt = [k for k in keys if re.search(rf"\.{k.split('.')[-1]}\b|[\"']{k.split('.')[-1]}[\"']", src_bt)]
print(f"   total {len(keys)} | read by the live gate/runner {len(live)} | read by the backtester {len(bt)}")
print("   read live, not in the backtest:", sorted(k.split(".")[-1] for k in set(live) - set(bt)))
print("   read by nobody:", sorted(k.split(".")[-1] for k in set(keys) - set(live) - set(bt)))
