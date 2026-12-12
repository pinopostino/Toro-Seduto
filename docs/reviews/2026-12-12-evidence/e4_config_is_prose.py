"""E4 - which fields of config/strategy.yaml actually reach the signal code."""
import sys

sys.dont_write_bytecode = True
import copy

import yaml

from _common import ROOT
from toro.quant.signals import _resolve_params

edge = yaml.safe_load((ROOT / "config/strategy.yaml").read_text(encoding="utf-8"))["edges"][0]
base = _resolve_params(edge)
print("params resolved from strategy.yaml == hard-coded DEFAULT_PARAMS:", base == _resolve_params(None))

ignored = copy.deepcopy(edge)
ignored["exits"]["initial_stop"] = "9.9 * ATR(50, D1)"
ignored["exits"]["trailing"] = "chandelier 1 * ATR"
ignored["signal"]["entry_trigger"] = "donchian_breakout_55d_confirmed_on_close"
ignored["signal"]["regime_filter"] = "none"
ignored["timeframe"] = "H1"
print("edit initial_stop, trailing, entry_trigger, regime_filter, timeframe -> behaviour changes:",
      _resolve_params(ignored) != base)

read = copy.deepcopy(edge)
read["exits"]["time_stop_bars"] = 60
read["signal"]["lookbacks_days"] = [10, 30]
print("edit time_stop_bars, lookbacks_days                               -> behaviour changes:",
      _resolve_params(read) != base)
