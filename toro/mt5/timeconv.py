"""Broker server time -> UTC.

MT5 returns bar and tick times as the broker's wall clock encoded like a UTC epoch. Most MT5
FX/CFD brokers run on "New York close" time: server = New York local time + 7h, i.e. UTC+2 in
winter and UTC+3 during US daylight saving. A single fixed offset would shift history by one
hour for half of every year, so the conversion follows the DST calendar.

Modes (config/broker.yaml -> time.server_time): "ny_close" | "fixed:+2" | "utc".
Verify yours with `toro mt5 check` (estimated offset) before trusting history.
"""
import numpy as np
import pandas as pd


def server_to_utc(index: pd.DatetimeIndex, mode: str) -> pd.DatetimeIndex:
    index = pd.DatetimeIndex(index)
    if index.tz is not None:
        raise ValueError("expected naive server-time timestamps")
    if mode == "utc":
        return index
    if mode.startswith("fixed:"):
        return index - pd.Timedelta(hours=float(mode.split(":", 1)[1]))
    if mode == "ny_close":
        ny = (index - pd.Timedelta(hours=7)).tz_localize(
            "America/New_York", ambiguous=np.zeros(len(index), dtype=bool), nonexistent="shift_forward")
        return ny.tz_convert("UTC").tz_localize(None)
    raise ValueError(f"unknown server_time mode {mode!r}")


def offset_hours(server_naive: pd.Timestamp, mode: str) -> float:
    utc = server_to_utc(pd.DatetimeIndex([server_naive]), mode)[0]
    return (server_naive - utc) / pd.Timedelta(hours=1)
