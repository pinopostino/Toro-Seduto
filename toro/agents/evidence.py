"""Evidence items for the dossier, from free sources only (no API key needed).

Every item: {ev_id, type, source, ts, sha256, trusted, quarantined, payload}.
Untrusted text (news) is sanitized and scanned for prompt injection; suspicious items are quarantined.
Every fetcher fails soft: it returns [] and a note, never raises, so a dead source never stops the engine.
Network goes through toro.net: cache, per-site pacing, retries, last good copy if a site blocks us.
Several independent sources per need, so one site blocking us costs one source, not the evidence:
news = central-bank RSS + media RSS + Google News RSS + GDELT; derivatives = Binance -> Bybit -> OKX.
"""
from __future__ import annotations

import email.utils
import hashlib
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from toro import net
from toro.guards.injection import detect_injection
from toro.guards.sanitize import sanitize_text

CRYPTO_BASE = {"BTCUSD": "BTC", "ETHUSD": "ETH"}
FEEDS = {   # name: (url, source tier) — free RSS, checked 2026-12-14
    "fed": ("https://www.federalreserve.gov/feeds/press_all.xml", "T1"),
    "ecb": ("https://www.ecb.europa.eu/rss/press.html", "T1"),
    "boj": ("https://www.boj.or.jp/en/rss/whatsnew.xml", "T1"),
    "coindesk": ("https://www.coindesk.com/arc/outboundfeeds/rss/", "T3"),
    "cointelegraph": ("https://cointelegraph.com/rss", "T3"),
    "decrypt": ("https://decrypt.co/feed", "T3"),
    "fxstreet": ("https://www.fxstreet.com/rss/news", "T3"),
    "oilprice": ("https://oilprice.com/rss/main", "T3"),
    "marketwatch": ("https://feeds.content.dowjones.io/public/rss/mw_topstories", "T3"),
    "cnbc": ("https://www.cnbc.com/id/100003114/device/rss/rss.html", "T3"),
}
T1_FEEDS = {"fed", "ecb", "boj"}   # few items, all relevant: no keyword filter
NEWS = {   # per canonical symbol: feeds, keywords (filter for media feeds), Google News / GDELT query
    "BTCUSD": {"feeds": ["fed", "coindesk", "cointelegraph", "decrypt"], "keywords": ["bitcoin", "btc", "crypto"],
               "query": '(bitcoin OR "crypto market")'},
    "ETHUSD": {"feeds": ["fed", "coindesk", "cointelegraph", "decrypt"], "keywords": ["ethereum", "ether", "eth", "crypto"],
               "query": '(ethereum OR "crypto market")'},
    "XAUUSD": {"feeds": ["fed", "fxstreet", "marketwatch", "cnbc"], "keywords": ["gold", "bullion", "xau"],
               "query": '("gold price" OR "gold prices")'},
    "US500": {"feeds": ["fed", "marketwatch", "cnbc"], "keywords": ["s&p", "stocks", "wall street", "equities"],
              "query": '("S&P 500" OR "Wall Street")'},
    "NAS100": {"feeds": ["fed", "marketwatch", "cnbc"], "keywords": ["nasdaq", "tech stocks", "nvidia", "chip"],
               "query": '(Nasdaq OR "tech stocks")'},
    "GER40": {"feeds": ["ecb", "fxstreet", "marketwatch"], "keywords": ["dax", "german", "germany", "eurozone", "euro zone"],
              "query": '(DAX OR "German stocks")'},
    "EURUSD": {"feeds": ["fed", "ecb", "fxstreet"], "keywords": ["eur/usd", "euro", "eurozone"],
               "query": '("EUR/USD" OR euro dollar)'},
    "USDJPY": {"feeds": ["fed", "boj", "fxstreet"], "keywords": ["usd/jpy", "yen", "bank of japan", "boj", "japan"],
               "query": '(yen OR "Bank of Japan")'},
    "WTI": {"feeds": ["oilprice", "marketwatch", "cnbc"], "keywords": ["oil", "crude", "opec", "wti", "brent"],
            "query": '("oil prices" OR OPEC)'},
}
T1_DOMAINS = (".gov", "federalreserve.gov", "ecb.europa.eu", "boj.or.jp", "bis.org", "imf.org", "europa.eu",
              "binance.com", "coinbase.com", "kraken.com", "cmegroup.com", "opec.org")
T2_DOMAINS = ("reuters.com", "bloomberg.com", "apnews.com", "wsj.com", "ft.com", "nikkei.com", "afp.com")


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


# ---------------------------------------------------------------- news (several free sources, no key)

def _tier(domain: str, default: str = "T3") -> str:
    d = (domain or "").lower()
    if any(d == x.lstrip(".") or d.endswith(x if x.startswith(".") else "." + x) or d == x for x in T1_DOMAINS):
        return "T1"
    if any(d == x or d.endswith("." + x) for x in T2_DOMAINS):
        return "T2"
    return default


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _when(text: str | None) -> datetime | None:
    if not text:
        return None
    text = text.strip()
    try:
        dt = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def parse_feed(text: str) -> list[dict]:
    """RSS 2.0 / RDF / Atom -> [{title, url, ts, source, source_url}]. Never raises on bad XML."""
    try:
        root = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)
    except ET.ParseError:
        return []
    out = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        f = {_local(c.tag): c for c in el}
        title = (f["title"].text or "") if "title" in f else ""
        link = f.get("link")
        url = (link.get("href") or link.text or "") if link is not None else ""
        date = next((f[k].text for k in ("pubDate", "date", "published", "updated") if k in f), None)
        src = f.get("source")
        out.append({"title": title.strip(), "url": url.strip(), "ts": _when(date),
                    "source": (src.text or "").strip() if src is not None else "",
                    "source_url": (src.get("url") or "") if src is not None else ""})
    return out


def _keep(title: str, keywords: list[str]) -> bool:
    low = f" {title.lower()} "
    return any(re.search(r"(?<![a-z])" + re.escape(k.lower()) + r"(?![a-z])", low) for k in keywords)


def _news_item(title, url, ts, source, domain, tier, feed):
    clean, _ = sanitize_text(title)
    return make("news", feed, ts, {"headline": clean[:300], "publisher": source[:80], "domain": domain,
                                   "tier_hint": tier, "url": url[:500], "ts_first_seen": iso(ts)}, trusted=False)


def news(symbol: str, asof: datetime, hours: int = 48, max_items: int = 20, cfg: dict | None = None,
         fetch=net.get) -> tuple[list[dict], list[str]]:
    """Headlines for `symbol` in (asof - hours, asof], from every configured free source, deduplicated."""
    spec = {**NEWS.get(symbol, {}), **((cfg or {}).get(symbol) or {})}
    if not spec:
        return [], [f"news: no sources configured for {symbol}"]
    start = asof - timedelta(hours=hours)
    raw, notes, ok_sources = [], [], 0

    for name in spec.get("feeds", []):
        url, tier = FEEDS[name]
        try:
            entries = parse_feed(fetch(url, ttl_s=900).text)
            ok_sources += 1
        except net.FetchError as e:
            notes.append(f"news: feed {name} unavailable ({e})")
            continue
        domain = urllib.parse.urlsplit(url).hostname or name
        for e in entries:
            if name in T1_FEEDS or _keep(e["title"], spec["keywords"]):
                raw.append((e, e["source"] or name, domain, tier, f"rss:{name}"))

    query = spec.get("query")
    if query:
        gq = urllib.parse.quote(f"{query} when:{max(1, hours // 24)}d")
        try:
            entries = parse_feed(fetch(f"https://news.google.com/rss/search?q={gq}&hl=en-US&gl=US&ceid=US:en",
                                       ttl_s=1800).text)
            ok_sources += 1
            for e in entries:
                domain = urllib.parse.urlsplit(e["source_url"]).hostname or ""
                title = re.sub(r"\s+-\s+[^-]{2,60}$", "", e["title"])  # "Headline - Publisher"
                raw.append(({**e, "title": title}, e["source"], domain, _tier(domain), "google_news"))
        except net.FetchError as e:
            notes.append(f"news: Google News unavailable ({e})")
        params = {"query": f"{query} sourcelang:english", "mode": "artlist", "format": "json", "maxrecords": "25",
                  "sort": "datedesc", "startdatetime": start.strftime("%Y%m%d%H%M%S"),
                  "enddatetime": asof.strftime("%Y%m%d%H%M%S")}
        try:
            data = fetch("https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(params),
                         ttl_s=1800, retries=1).json()
            ok_sources += 1
            for a in data.get("articles") or []:
                try:
                    ts = datetime.strptime(a.get("seendate", ""), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
                e = {"title": a.get("title", ""), "url": a.get("url", ""), "ts": ts}
                raw.append((e, a.get("domain", ""), a.get("domain", ""), _tier(a.get("domain", "")), "gdelt"))
        except (net.FetchError, ValueError) as e:
            notes.append(f"news: GDELT unavailable ({e})")

    inside = [(tier, -e["ts"].timestamp(), e, source, domain, feed) for e, source, domain, tier, feed in raw
              if e.get("ts") and e.get("title") and start <= e["ts"] <= asof]   # point-in-time window
    inside.sort(key=lambda x: (x[0], x[1]))   # primary sources first, then newest
    seen, picked = set(), []
    for row in inside:
        key = re.sub(r"[^a-z0-9]", "", row[2]["title"].lower())[:70]
        if key not in seen:   # same story from several sources = one piece of evidence (best source kept)
            seen.add(key)
            picked.append(row)
    items = [_news_item(e["title"], e.get("url", ""), e["ts"], source, domain, tier, feed)
             for tier, _, e, source, domain, feed in picked[:max_items]]
    if not ok_sources:
        notes.append(f"news: every source failed for {symbol}")
    elif not items:
        notes.append(f"news: no headlines for {symbol} in the last {hours}h ({ok_sources} sources checked)")
    return items, notes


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


def _funding_okx(pair: str, get) -> list[tuple[int, float]]:
    inst = pair.replace("USDT", "-USDT-SWAP")
    rows = get(f"https://www.okx.com/api/v5/public/funding-rate-history?instId={inst}&limit=100")["data"]
    return sorted((int(r["fundingTime"]), float(r["fundingRate"])) for r in rows)


def _oi_okx(pair: str, get) -> list[tuple[int, float]]:
    ccy = pair.replace("USDT", "")
    rows = get(f"https://www.okx.com/api/v5/rubik/stat/contracts/open-interest-volume?ccy={ccy}&period=1D")["data"]
    return sorted((int(r[0]), float(r[1])) for r in rows)[-30:]


def _first_ok(fns, pair, get):
    errors = []
    for name, fn in fns:
        try:
            rows = fn(pair, get)
            if rows:
                return name, rows, errors
        except (net.FetchError, KeyError, TypeError, ValueError, IndexError) as e:
            errors.append(f"{name}: {e}")
    return None, [], errors


def _json_get(url: str):
    return net.get_json(url, ttl_s=900)


def deriv_crypto(symbol: str, asof: datetime, get=_json_get) -> tuple[list[dict], list[str]]:
    base = CRYPTO_BASE.get(symbol)
    if not base:
        return [], []
    cut = int(asof.timestamp() * 1000)
    items, notes, pair = [], [], f"{base}USDT"

    venue, rows, errs = _first_ok([("binance", _funding_binance), ("bybit", _funding_bybit), ("okx", _funding_okx)], pair, get)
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

    venue, rows, errs = _first_ok([("binance", _oi_binance), ("bybit", _oi_bybit), ("okx", _oi_okx)], pair, get)
    rows = [r for r in rows if r[0] <= cut]
    if len(rows) >= 8:
        oi = [v for _, v in rows]
        items.append(make("open_interest", f"{venue}:{pair}", datetime.fromtimestamp(rows[-1][0] / 1000, timezone.utc), {
            "level": oi[-1], "chg_24h_pct": round((oi[-1] / oi[-2] - 1) * 100, 2),
            "chg_7d_pct": round((oi[-1] / oi[-8] - 1) * 100, 2), "unit": f"{venue} open interest (Binance/Bybit: base asset; OKX: USD)"}))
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
    except (net.FetchError, KeyError, TypeError, ValueError, IndexError) as e:
        notes.append(f"deriv: Deribit DVOL unavailable ({e})")
    return items, notes


# ---------------------------------------------------------------- broker / engine (trusted, from code)

def swap(spec: dict, asof: datetime) -> dict:
    return make("mt5_swap", "mt5:symbol_info", asof, {
        "swap_long": spec.get("swap_long"), "swap_short": spec.get("swap_short"),
        "triple_swap_weekday": spec.get("swap_triple_day"),
        "note": "broker units per lot per night (MT5 swap_mode); our carry cost"})
