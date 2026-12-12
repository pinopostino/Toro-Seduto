"""Download public Binance spot H4 candles for BTCUSDT and ETHUSDT, 2018-01-01 .. 2024-12-31.

The 2025-2026 holdout (PLAN.md:57) is deliberately NOT downloaded. No API key, no account data.
Files go to the system temp folder, never into the repository.
"""
import sys

sys.dont_write_bytecode = True
import json
import time
import urllib.request

import pandas as pd
import truststore

from _common import WORK

truststore.inject_into_ssl()
START, END = 1514764800000, 1735689599000   # 2018-01-01 00:00 UTC .. 2024-12-31 23:59:59 UTC
for sym in ("BTCUSDT", "ETHUSDT"):
    rows, t = [], START
    while t < END:
        url = f"https://api.binance.com/api/v3/klines?symbol={sym}&interval=4h&limit=1000&startTime={t}&endTime={END}"
        req = urllib.request.Request(url, headers={"User-Agent": "research-client"})
        data = json.load(urllib.request.urlopen(req, timeout=30))
        if not data:
            break
        rows += data
        t = data[-1][0] + 1
        time.sleep(0.3)
    df = pd.DataFrame(rows).iloc[:, :6]
    df.columns = ["time", "open", "high", "low", "close", "volume"]
    df["time"] = pd.to_datetime(df["time"], unit="ms")
    df = df.set_index("time").astype(float)
    df = df[~df.index.duplicated()]
    df.to_csv(WORK / f"{sym}_4h.csv")
    print(sym, len(df), "bars", df.index[0], "->", df.index[-1], "saved in", WORK)
