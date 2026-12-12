"""Download closed H4/D1 bars from MT5 into data/history/<SYMBOL>_<TF>.parquet (UTC)."""
from toro.mt5.client import MT5Client
from toro.paths import DATA

HISTORY = DATA / "history"


def download(client: MT5Client, canonicals: list[str], counts: dict[str, int]) -> list[dict]:
    HISTORY.mkdir(parents=True, exist_ok=True)
    out = []
    for c in canonicals:
        try:
            name = client.symbol(c)
            for tf, n in counts.items():
                df = client.rates(name, tf, n)
                path = HISTORY / f"{c}_{tf}.parquet"
                df.to_parquet(path)
                out.append({"symbol": c, "tf": tf, "bars": len(df), "first": str(df.index[0]), "last": str(df.index[-1])})
        except Exception as e:
            out.append({"symbol": c, "error": f"{e.__class__.__name__}: {e}"})
    return out
