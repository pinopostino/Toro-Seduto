"""Evidence items for the dossier, from free sources only (no API key needed).

Every item: {ev_id, type, source, ts, sha256, trusted, quarantined, payload}.
Untrusted text (news) is sanitized and scanned for prompt injection; suspicious items are quarantined.
Every fetcher fails soft: it returns [] and a note, never raises, so a dead source never stops the engine.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

from toro.guards.injection import detect_injection
from toro.guards.sanitize import sanitize_text
from toro.llm.errors import ProviderUnavailable
from toro.llm.providers import _get_json

CRYPTO_BASE = {"BTCUSD": "BTC", "ETHUSD": "ETH"}
NEWS_QUERIES = {   # GDELT DOC 2.0 syntax; override in config/routing.yaml agents.news_queries
    "BTCUSD": '(bitcoin OR "crypto market")',
    "ETHUSD": '(ethereum OR "crypto market")',
    "XAUUSD": '("gold price" OR "gold prices")',
    "US500": '("S&P 500" OR "Wall Street")',
    "NAS100": '(Nasdaq OR "tech stocks")',
    "GER40": '(DAX OR "German stocks")',
    "EURUSD": '(euro OR ECB)',
    "USDJPY": '(yen OR "Bank of Japan")',
    "WTI": '("oil prices" OR OPEC)',
}


def iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def make(type_: str, source: str, ts: datetime, payload, trusted: bool = True) -> dict:
    blob = json.dumps(payload, sort_keys=True, default=str)
    sha = hashlib.sha256(f"{type_}|{source}|{blob}".encode()).hexdigest()
    item = {"ev_id": f"{type_}-{sha[:8]}", "type": type_, "source": source, "ts": iso(ts), "sha256": sha,
            "trusted": trusted, "quarantined": False, "payload": payload}
    if not trusted:
        texts = [v for v in (payload.values() if isinstance(payload, dict) else [payload]) if isinstance(v, str)]
        hits = [detect_injection(t) for t in texts]
        if any(h["suspected"] for h in hits):
            item["quarantined"] = True
            item["injection"] = sorted({m for h in hits for m in h["matches"]})[:5]
    return item


def _pct_rank(values: list[float], x: float) -> float:
    return round(100.0 * sum(v <= x for v in values) / len(values), 1) if values else float("nan")


# ---------------------------------------------------------------- news (GDELT, no key)

def news_gdelt(symbol: str, asof: datetime, hours: int = 48, max_items: int = 15,
               queries: dict | None = None, get=_get_json, retries: int = 2,
               retry_wait_s: float = 6.0) -> tuple[list[dict], list[str]]:
    query = (queries or {}).get(symbol) or NEWS_QUERIES.get(symbol)
    if not query:
        return [], [f"news: no query configured for {symbol}"]
    start = asof - timedelta(hours=hours)
    params = {"query": f"{query} sourcelang:english", "mode": "artlist", "format": "json",
              "maxrecords": str(max_items), "sort": "datedesc",
              "startdatetime": start.strftime("%Y%m%d%H%M%S"), "enddatetime": asof.strftime("%Y%m%d%H%M%S")}
    url = "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(params)
    data = None
    for attempt in range(retries + 1):
        try:
            data = get(url)
            break
        except ProviderUnavailable as e:
            if "429" not in str(e) or attempt == retries:
                return [], [f"news: GDELT unavailable ({e})"]
            time.sleep(retry_wait_s)  # GDELT asks for at most one request every 5 seconds
    items, seen = [], set()
    for a in (data or {}).get("articles") or []:
        title, _ = sanitize_text(str(a.get("title", "")))
        key = title.lower()[:80]
        if not title or key in seen:
            continue
        seen.add(key)
        try:
            ts = datetime.strptime(a.get("seendate", ""), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if ts > asof:
            continue  # point-in-time
        items.append(make("news", "gdelt", ts, {"headline": title[:300], "domain": a.get("domain", ""),
                                                 "url": a.get("url", ""), "ts_first_seen": iso(ts)}, trusted=False))
    return items, ([] if items else [f"news: no articles for {symbol} in the last {hours}h"])


# ---------------------------------------------------------------- derivatives (crypto, no key)

def _funding_binance(pair: str, get) -> list[tuple[int, float]]:
    rows = get(f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={pair}&limit=1000")
    return [(int(r["fundingTime"]), float(r["fundingRate"])) for r in rows]


def _funding_bybit(pair: str, get) -> list[tuple[int, float]]:
    rows = get(f"https://api.bybit.com/v5/market/funding/history?category=linear&symbol={pair}&limit=200")
    return sorted((int(r["fundingRateTimestamp"]), float(r["fundingRate"])) for r in rows["result"]["list"])


def _oi_binance(pair: str, get) -> list[tuple[int, float]]:
    rows = get(f"https://fapi.binance.com/futures/data/openInterestHist?symbol={pair}&period=1d&limit=30")
    return [(int(r["timestamp"]), float(r["sumOpenInterest"])) for r in rows]


def _oi_bybit(pair: str, get) -> list[tuple[int, float]]:
    rows = get(f"https://api.bybit.com/v5/market/open-interest?category=linear&symbol={pair}&intervalTime=1d&limit=30")
    return sorted((int(r["timestamp"]), float(r["openInterest"])) for r in rows["result"]["list"])


def _first_ok(fns, pair, get):
    errors = []
    for name, fn in fns:
        try:
            rows = fn(pair, get)
            if rows:
                return name, rows, errors
        except (ProviderUnavailable, KeyError, TypeError, ValueError) as e:
            errors.append(f"{name}: {e}")
    return None, [], errors


def deriv_crypto(symbol: str, asof: datetime, get=_get_json) -> tuple[list[dict], list[str]]:
    base = CRYPTO_BASE.get(symbol)
    if not base:
        return [], []
    cut = int(asof.timestamp() * 1000)
    items, notes, pair = [], [], f"{base}USDT"

    venue, rows, errs = _first_ok([("binance", _funding_binance), ("bybit", _funding_bybit)], pair, get)
    rows = [r for r in rows if r[0] <= cut]
    if rows:
        rates = [r for _, r in rows]
        per_day = 3  # 8h funding
        last_7d = rates[-7 * per_day:]
        items.append(make("funding", f"{venue}:{pair}", datetime.fromtimestamp(rows[-1][0] / 1000, timezone.utc), {
            "current": rates[-1], "7d_avg": round(sum(last_7d) / len(last_7d), 8),
            "annualized_pct": round(rates[-1] * per_day * 365 * 100, 2),
            "pct_rank_hist": _pct_rank(rates, rates[-1]), "history_days": round(len(rates) / per_day),
            "note": "perp funding on a crypto exchange: crowding context, not our cost"}))
    else:
        notes.append("deriv: funding unavailable " + "; ".join(errs))

    venue, rows, errs = _first_ok([("binance", _oi_binance), ("bybit", _oi_bybit)], pair, get)
    rows = [r for r in rows if r[0] <= cut]
    if len(rows) >= 8:
        oi = [v for _, v in rows]
        items.append(make("open_interest", f"{venue}:{pair}", datetime.fromtimestamp(rows[-1][0] / 1000, timezone.utc), {
            "level": oi[-1], "chg_24h_pct": round((oi[-1] / oi[-2] - 1) * 100, 2),
            "chg_7d_pct": round((oi[-1] / oi[-8] - 1) * 100, 2), "unit": "contracts (base asset)"}))
    else:
        notes.append("deriv: open interest unavailable " + "; ".join(errs))

    end = cut
    start = int((asof - timedelta(days=365)).timestamp() * 1000)
    try:
        data = get("https://www.deribit.com/api/v2/public/get_volatility_index_data?"
                   f"currency={base}&start_timestamp={start}&end_timestamp={end}&resolution=1D")
        rows = [r for r in (data.get("result") or {}).get("data") or [] if r[0] <= cut]
        if rows:
            closes = [float(r[4]) for r in rows]
            items.append(make("options_dvol", f"deribit:{base}", datetime.fromtimestamp(rows[-1][0] / 1000, timezone.utc), {
                "dvol": closes[-1], "pct_rank_1y": _pct_rank(closes, closes[-1])}))
    except (ProviderUnavailable, KeyError, TypeError, ValueError, IndexError) as e:
        notes.append(f"deriv: Deribit DVOL unavailable ({e})")
    return items, notes


# ---------------------------------------------------------------- broker / engine (trusted, from code)

def swap(spec: dict, asof: datetime) -> dict:
    return make("mt5_swap", "mt5:symbol_info", asof, {
        "swap_long": spec.get("swap_long"), "swap_short": spec.get("swap_short"),
        "triple_swap_weekday": spec.get("swap_triple_day"),
        "note": "broker units per lot per night (MT5 swap_mode); our carry cost"})
