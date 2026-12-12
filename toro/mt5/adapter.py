"""Order execution on MT5. The ONLY module that sends trade requests.

Every order: order_check first, server-side stop loss, strategy magic number, short dossier id
in the comment. Stops only ever move in the protective direction.
"""
from __future__ import annotations

import math

from toro.mt5.client import MT5Client

DONE = {10008, 10009, 10010}       # placed, done, done partially
RETRY = {10004, 10020, 10021}      # requote, prices changed, off quotes
COMMENT_MAX = 25


class OrderError(Exception):
    pass


class ExecutionAdapter:
    def __init__(self, client: MT5Client):
        self.client = client
        self.mt5 = client.mt5
        self.orders_cfg = client.cfg.get("orders") or {}

    # -- helpers -----------------------------------------------------------------
    def filling(self, spec: dict) -> int:
        mask = spec["filling_mode"]
        for pref in self.orders_cfg.get("filling_preference", ["IOC", "FOK", "RETURN"]):
            if pref == "FOK" and mask & 1:
                return self.mt5.ORDER_FILLING_FOK
            if pref == "IOC" and mask & 2:
                return self.mt5.ORDER_FILLING_IOC
            if pref == "RETURN":
                return self.mt5.ORDER_FILLING_RETURN
        return self.mt5.ORDER_FILLING_RETURN

    @staticmethod
    def _round(price: float, spec: dict) -> float:
        step = spec["tick_size"] or spec["point"]
        return round(round(price / step) * step, spec["digits"])

    def positions(self, magics: set[int]) -> list[dict]:
        out = []
        for p in self.mt5.positions_get() or []:
            if p.magic in magics:
                out.append({"ticket": p.ticket, "symbol": p.symbol, "side": 1 if p.type == self.mt5.POSITION_TYPE_BUY else -1,
                            "volume": float(p.volume), "price_open": float(p.price_open), "sl": float(p.sl or 0.0),
                            "tp": float(p.tp or 0.0), "magic": p.magic, "comment": p.comment})
        return out

    # -- entries -----------------------------------------------------------------
    def build_entry(self, name: str, spec: dict, side: int, lots: float, sl: float, magic: int, comment: str) -> dict:
        tick = self.client.tick(name)
        return {"action": self.mt5.TRADE_ACTION_DEAL, "symbol": name, "volume": float(lots),
                "type": self.mt5.ORDER_TYPE_BUY if side > 0 else self.mt5.ORDER_TYPE_SELL,
                "price": tick["ask"] if side > 0 else tick["bid"], "sl": self._round(sl, spec), "tp": 0.0,
                "deviation": int(self.orders_cfg.get("deviation_points", 20)), "magic": int(magic),
                "comment": comment[:COMMENT_MAX], "type_time": self.mt5.ORDER_TIME_GTC,
                "type_filling": self.filling(spec)}

    def check(self, request: dict) -> dict:
        res = self.mt5.order_check(request)
        if res is None:
            raise OrderError(f"order_check returned nothing: {self.mt5.last_error()}")
        if res.retcode != 0:
            raise OrderError(f"order_check rejected: retcode {res.retcode} {getattr(res, 'comment', '')}")
        return {"margin_level": float(getattr(res, "margin_level", 0.0) or 0.0),
                "margin_free": float(getattr(res, "margin_free", 0.0) or 0.0)}

    def send(self, request: dict) -> dict:
        req = dict(request)
        for attempt in range(2):
            res = self.mt5.order_send(req)
            if res is not None and res.retcode in DONE:
                return {"retcode": res.retcode, "order": res.order, "deal": res.deal,
                        "price": float(res.price), "volume": float(res.volume)}
            if res is not None and res.retcode in RETRY and attempt == 0:
                tick = self.client.tick(req["symbol"])
                req["price"] = tick["ask"] if req["type"] == self.mt5.ORDER_TYPE_BUY else tick["bid"]
                continue
            raise OrderError(f"order_send failed: retcode {getattr(res, 'retcode', None)} {getattr(res, 'comment', '')}")
        raise OrderError("order_send failed after retry")

    # -- management ----------------------------------------------------------------
    def tighten_sl(self, pos: dict, spec: dict, new_sl: float) -> str:
        """Move the stop only in the protective direction and only if the broker allows it."""
        if new_sl is None or not math.isfinite(new_sl):
            return "no stop level"
        new_sl = self._round(new_sl, spec)
        cur = pos["sl"]
        if pos["side"] > 0 and cur and new_sl <= cur + spec["tick_size"] / 2:
            return "not tighter"
        if pos["side"] < 0 and cur and new_sl >= cur - spec["tick_size"] / 2:
            return "not tighter"
        tick = self.client.tick(pos["symbol"])
        price = tick["bid"] if pos["side"] > 0 else tick["ask"]
        distance = (price - new_sl) * pos["side"]
        min_gap = max(spec["stops_level"], spec["freeze_level"]) * spec["point"]
        if distance <= 0:
            return "stop beyond current price: close instead"
        if distance < min_gap:
            return "too close to price for broker stops/freeze level"
        req = {"action": self.mt5.TRADE_ACTION_SLTP, "position": pos["ticket"], "symbol": pos["symbol"],
               "sl": new_sl, "tp": pos["tp"], "magic": pos["magic"]}
        self.send(req)
        return f"stop moved to {new_sl}"

    def close(self, pos: dict, spec: dict, comment: str = "TS exit") -> dict:
        tick = self.client.tick(pos["symbol"])
        req = {"action": self.mt5.TRADE_ACTION_DEAL, "symbol": pos["symbol"], "volume": pos["volume"],
               "type": self.mt5.ORDER_TYPE_SELL if pos["side"] > 0 else self.mt5.ORDER_TYPE_BUY,
               "position": pos["ticket"], "price": tick["bid"] if pos["side"] > 0 else tick["ask"],
               "deviation": int(self.orders_cfg.get("deviation_points", 20)), "magic": pos["magic"],
               "comment": comment[:COMMENT_MAX], "type_time": self.mt5.ORDER_TIME_GTC,
               "type_filling": self.filling(spec)}
        return self.send(req)
