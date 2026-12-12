"""Download closed H4/D1 bars from MT5 into data/history/<SYMBOL>_<TF>.parquet (UTC)."""
from toro.mt5.client import MT5Client
from toro.paths import DATA

HISTORY = DATA / "history"


def download(client: MT5Client, canonicals: list[str], counts: dict[str, int]) -> list[dict]:
    import json

    HISTORY.mkdir(parents=True, exist_ok=True)
    specs_path = HISTORY / "specs.json"
    specs = json.loads(specs_path.read_text(encoding="utf-8")) if specs_path.exists() else {}
    commissions = (client.cfg.get("costs") or {}).get("commission_per_lot", {}) or {}
    out = []
    for c in canonicals:
        try:
            name = client.symbol(c)
            spec = client.spec(name)
            spec["commission_per_lot"] = float(commissions.get(c, commissions.get("default", 0.0)))
            specs[c] = spec
            specs_path.write_text(json.dumps(specs, indent=2), encoding="utf-8")
            for tf, n in counts.items():
                df = client.rates(name, tf, n)
                path = HISTORY / f"{c}_{tf}.parquet"
                df.to_parquet(path)
                out.append({"symbol": c, "tf": tf, "bars": len(df), "first": str(df.index[0]), "last": str(df.index[-1])})
        except Exception as e:
            out.append({"symbol": c, "error": f"{e.__class__.__name__}: {e}"})
    return out
