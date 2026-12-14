"""Polite HTTP for free public sources: disk cache, per-host pacing, retries, stale fallback.

Goal: a public site that rate-limits us (HTTP 429) or goes down must never stop the agents.
- fresh cache hit (age < ttl)       -> no request at all
- per-host minimum interval         -> we never hammer one site (GDELT asks for 1 request / 5 s)
- 429 / 5xx                         -> retry, honouring Retry-After (capped)
- still failing but a copy exists   -> return the last good copy (marked stale) up to `max_stale_s`
Cache: data/cache/http/ (git-ignored). Nothing here sends credentials unless the caller passes headers.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from toro.paths import DATA

try:  # verify TLS with the OS certificate store
    import truststore

    truststore.inject_into_ssl()
except Exception:  # pragma: no cover
    pass

CACHE = DATA / "cache" / "http"
USER_AGENT = "ToroSeduto/0.1 (research; non-commercial)"
HOST_INTERVAL_S = {"api.gdeltproject.org": 6.0, "news.google.com": 2.0}
DEFAULT_INTERVAL_S = 0.5
_lock = threading.Lock()
_last_hit: dict[str, float] = {}
_host_locks: dict[str, threading.Lock] = {}


class FetchError(Exception):
    pass


@dataclass
class Response:
    text: str
    stale: bool = False
    from_cache: bool = False

    def json(self):
        return json.loads(self.text)


def _cache_path(url: str):
    return CACHE / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".json")


def _read_cache(url: str):
    try:
        c = json.loads(_cache_path(url).read_text(encoding="utf-8"))
        return c["fetched"], c["text"]
    except (OSError, ValueError, KeyError):
        return None, None


def _write_cache(url: str, text: str) -> None:
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        _cache_path(url).write_text(json.dumps({"url": url.split("?")[0], "fetched": time.time(), "text": text}),
                                    encoding="utf-8")
    except OSError:
        pass


def _pace(host: str) -> threading.Lock:
    with _lock:
        lk = _host_locks.setdefault(host, threading.Lock())
    lk.acquire()
    wait = _last_hit.get(host, 0) + HOST_INTERVAL_S.get(host, DEFAULT_INTERVAL_S) - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    return lk


def get(url: str, ttl_s: float = 900, max_stale_s: float = 6 * 3600, retries: int = 2, timeout: float = 20,
        headers: dict | None = None, max_bytes: int = 5_000_000) -> Response:
    """GET `url` as text with cache/pacing/retries. Raises FetchError only if there is no usable copy."""
    fetched, cached = _read_cache(url)
    if cached is not None and time.time() - fetched < ttl_s:
        return Response(cached, from_cache=True)
    host = urllib.parse.urlsplit(url).hostname or ""
    error = "unknown error"
    for attempt in range(retries + 1):
        lk = _pace(host)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*", **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                text = r.read(max_bytes).decode(r.headers.get_content_charset() or "utf-8", "replace")
            _write_cache(url, text)
            return Response(text)
        except urllib.error.HTTPError as e:
            error = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504):
                break
            try:
                delay = float(e.headers.get("Retry-After") or 0)
            except ValueError:
                delay = 0.0
            delay = min(max(delay, 3.0 * (attempt + 1)), 20.0)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            error = e.__class__.__name__
            delay = 2.0 * (attempt + 1)
        finally:
            _last_hit[host] = time.monotonic()
            lk.release()
        if attempt < retries:
            time.sleep(delay)
    if cached is not None and time.time() - fetched < max_stale_s:
        return Response(cached, stale=True, from_cache=True)
    raise FetchError(f"{error} from {url.split('?')[0]}")


def get_json(url: str, **kw):
    return get(url, **kw).json()
