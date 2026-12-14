"""Thin, testable wrapper around the MetaTrader5 package (pass a fake module in tests)."""
from __future__ import annotations

import os
from types import ModuleType

import pandas as pd
import yaml

from toro.mt5.timeconv import server_to_utc
from toro.paths import CONFIG, load_env

TRADE_MODES = {0: "DEMO", 1: "CONTEST", 2: "REAL"}
TF_DELTA = {"H4": pd.Timedelta(hours=4), "D1": pd.Timedelta(days=1)}


class MT5Error(Exception):
    pass


def load_broker_cfg() -> dict:
    return yaml.safe_load((CONFIG / "broker.yaml").read_text(encoding="utf-8"))


class MT5Client:
    def __init__(self, mt5: ModuleType | None = None, broker_cfg: dict | None = None):
        if mt5 is None:
            try:
                import MetaTrader5 as mt5  # noqa: N813
            except ImportError as e:
                raise MT5Error("MetaTrader5 package not installed (Windows only): pip install -e .[mt5]") from e
        self.mt5 = mt5
        self.cfg = broker_cfg or load_broker_cfg()
        self.time_mode = (self.cfg.get("time") or {}).get("server_time", "ny_close")

    # -- connection ---------------------------------------------------------------
    def connect(self, trading: bool = False) -> None:
        load_env()
        term = self.cfg.get("terminal") or {}
        kwargs = {}
        if os.environ.get(term.get("path_env", "MT5_TERMINAL_PATH")):
            kwargs["path"] = os.environ[term.get("path_env", "MT5_TERMINAL_PATH")]
        login = os.environ.get(term.get("login_env", "MT5_LOGIN"))
        if login:
            pw_env = term.get("password_env", "MT5_PASSWORD") if trading else \
                term.get("investor_password_env", "MT5_INVESTOR_PASSWORD")
            kwargs.update(login=int(login), password=os.environ.get(pw_env, ""),
                          server=os.environ.get(term.get("server_env", "MT5_SERVER"), ""))
        if not self.mt5.initialize(**kwargs):
            raise MT5Error(f"cannot connect to MetaTrader 5: {self.mt5.last_error()}")

    def shutdown(self) -> None:
        self.mt5.shutdown()

    # -- account and symbols --------------------------------------------------------
    def account(self) -> dict:
        a = self.mt5.account_info()
        if a is None:
            raise MT5Error("no account logged in")
        term = self.mt5.terminal_info()
        return {"login": a.login, "server": a.server, "currency": a.currency, "equity": float(a.equity),
                "balance": float(a.balance), "margin_level": float(a.margin_level or 0.0),
                "mode": TRADE_MODES.get(a.trade_mode, str(a.trade_mode)),
                "trade_allowed": bool(getattr(term, "trade_allowed", True)) and bool(getattr(a, "trade_allowed", True))}

    def symbol(self, canonical: str) -> str:
        name = (self.cfg.get("symbols") or {}).get(canonical, canonical)
        if self.mt5.symbol_info(name) is None:
            raise MT5Error(f"symbol {name} ({canonical}) not offered by this broker: fix config/broker.yaml")
        self.mt5.symbol_select(name, True)
        return name

    def spec(self, name: str) -> dict:
        s = self.mt5.symbol_info(name)
        tick_value = float(s.trade_tick_value)
        return {"name": name, "point": float(s.point), "digits": int(s.digits),
                "tick_size": float(s.trade_tick_size), "tick_value": tick_value,
                # conservative for cross-currency symbols: value of a tick when the trade loses
                "tick_value_loss": float(getattr(s, "trade_tick_value_loss", 0.0) or tick_value),
                "volume_min": float(s.volume_min), "volume_step": float(s.volume_step),
                "volume_max": float(s.volume_max), "contract_size": float(s.trade_contract_size),
                "stops_level": int(s.trade_stops_level), "freeze_level": int(s.trade_freeze_level),
                "filling_mode": int(s.filling_mode), "swap_long": float(s.swap_long),
                "swap_short": float(s.swap_short), "swap_triple_day": int(s.swap_rollover3days),
                "trade_mode": int(s.trade_mode)}

    def tick(self, name: str) -> dict:
        t = self.mt5.symbol_info_tick(name)
        if t is None:
            raise MT5Error(f"no tick for {name}")
        return {"bid": float(t.bid), "ask": float(t.ask), "server_time": pd.Timestamp(int(t.time), unit="s")}

    # -- history --------------------------------------------------------------------
    def rates(self, name: str, timeframe: str, count: int) -> pd.DataFrame:
        """Closed bars only, index = bar OPEN time in UTC."""
        tf = {"H4": self.mt5.TIMEFRAME_H4, "D1": self.mt5.TIMEFRAME_D1}[timeframe]
        raw = self.mt5.copy_rates_from_pos(name, tf, 0, count)
        if raw is None or len(raw) == 0:
            raise MT5Error(f"no {timeframe} history for {name}: {self.mt5.last_error()}")
        df = pd.DataFrame(raw)
        server_open = pd.to_datetime(df["time"], unit="s")
        now_server = self.tick(name)["server_time"]
        df = df[(server_open + TF_DELTA[timeframe]) <= now_server].copy()  # drop the bar still forming
        df.index = server_to_utc(pd.DatetimeIndex(pd.to_datetime(df["time"], unit="s")), self.time_mode)
        df.index.name = "time_utc"
        return df[["open", "high", "low", "close", "tick_volume", "spread", "real_volume"]].astype(float)

    def deals(self, since_server, until_server) -> list:
        since = since_server.to_pydatetime() if hasattr(since_server, "to_pydatetime") else since_server
        until = until_server.to_pydatetime() if hasattr(until_server, "to_pydatetime") else until_server
        out = self.mt5.history_deals_get(since, until)
        return list(out) if out else []
