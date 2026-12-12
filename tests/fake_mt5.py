"""Minimal fake of the MetaTrader5 module for tests (only what Toro Seduto uses)."""
from types import SimpleNamespace as NS

import numpy as np

TIMEFRAME_H4, TIMEFRAME_D1 = 16388, 16408
TRADE_ACTION_DEAL, TRADE_ACTION_SLTP = 1, 6
ORDER_TYPE_BUY, ORDER_TYPE_SELL = 0, 1
ORDER_TIME_GTC = 0
ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN = 0, 1, 2
POSITION_TYPE_BUY, POSITION_TYPE_SELL = 0, 1
DEAL_ENTRY_OUT, DEAL_REASON_SL = 1, 4


class FakeMT5:
    """Instance behaves like the module: attributes = constants + functions."""

    def __init__(self, *, trade_mode=0, equity=10_000.0, filling_mode=2, stops_level=10, now_epoch=None):
        for k, v in globals().items():
            if k.isupper():
                setattr(self, k, v)
        self.trade_mode, self.equity = trade_mode, equity
        self.filling_mode, self.stops_level = filling_mode, stops_level
        self.now = now_epoch or 1_767_225_600 + 3600 * 10   # 2026-01-01 10:00 "server"
        self.sent, self.checked, self.positions = [], [], []
        self.check_retcode, self.send_retcodes = 0, []
        self.deals = []
        self.bid, self.ask = 100.0, 100.02

    # connection
    def initialize(self, **kw):
        self.init_kwargs = kw
        return True

    def shutdown(self):
        pass

    def last_error(self):
        return (1, "fake")

    def account_info(self):
        return NS(login=1, server="Fake-Demo", currency="EUR", equity=self.equity, balance=self.equity,
                  margin_level=0.0, trade_mode=self.trade_mode, trade_allowed=True)

    def terminal_info(self):
        return NS(trade_allowed=True)

    # symbols
    def symbol_info(self, name):
        if name == "MISSING":
            return None
        return NS(point=0.01, digits=2, trade_tick_size=0.01, trade_tick_value=0.01, trade_tick_value_loss=0.01,
                  volume_min=0.01, volume_step=0.01, volume_max=100.0, trade_contract_size=1.0,
                  trade_stops_level=self.stops_level, trade_freeze_level=0, filling_mode=self.filling_mode,
                  swap_long=-1.0, swap_short=-1.0, swap_rollover3days=3, trade_mode=4)

    def symbol_select(self, name, enable):
        return True

    def symbol_info_tick(self, name):
        return NS(bid=self.bid, ask=self.ask, time=self.now)

    def copy_rates_from_pos(self, name, tf, start, count):
        step = 4 * 3600 if tf == TIMEFRAME_H4 else 86400
        n = min(count, 50)
        times = self.now - step * np.arange(n, 0, -1) + step  # last bar still forming
        arr = np.zeros(n, dtype=[("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8"),
                                 ("tick_volume", "i8"), ("spread", "i4"), ("real_volume", "i8")])
        arr["time"] = times
        arr["open"] = arr["close"] = 100.0
        arr["high"], arr["low"], arr["spread"] = 100.5, 99.5, 2
        return arr

    # trading
    def positions_get(self, **kw):
        return self.positions

    def order_check(self, req):
        self.checked.append(req)
        return NS(retcode=self.check_retcode, comment="fake check", margin_level=2000.0, margin_free=9000.0)

    def order_send(self, req):
        self.sent.append(dict(req))
        code = self.send_retcodes.pop(0) if self.send_retcodes else 10009
        return NS(retcode=code, order=1000 + len(self.sent), deal=2000 + len(self.sent),
                  price=req.get("price", 0.0), volume=req.get("volume", 0.0), comment="fake")

    def history_deals_get(self, start, end):
        return self.deals
