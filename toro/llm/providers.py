"""Provider adapters. Each returns (text, usage dict). They raise toro.llm.errors.*"""
import json
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from toro.llm.errors import MissingKey, ProviderUnavailable, Refusal
from toro.llm.secrets import get_key
from toro.paths import DATA

try:  # verify TLS with the OS certificate store (corporate proxies, incomplete chains)
    import truststore

    truststore.inject_into_ssl()
except Exception:  # pragma: no cover - optional
    pass

FREE_POOL_CACHE = DATA / "llm_free_models.json"
FREE_HEALTH = DATA / "llm_free_health.json"   # model -> last failure / success, to skip saturated models
_health_lock = threading.Lock()


def _health_load(path=None) -> dict:
    path = path or FREE_HEALTH
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def health_record(model: str, ok: bool, seconds: float, error: str = "", path=None) -> None:
    path = path or FREE_HEALTH
    with _health_lock:
        h = _health_load(path)
        e = h.get(model) or {}
        now = datetime.now(timezone.utc).isoformat()
        if ok:
            e.update(last_ok=now, last_s=round(seconds, 1), fails_in_row=0)
        else:
            e.update(last_fail=now, error=error[:120], fails_in_row=int(e.get("fails_in_row", 0)) + 1)
        h[model] = e
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(h, indent=1), encoding="utf-8")
        except OSError:
            pass


def health_order(models: list[str], cooldown_hours: float = 2.0, path=None, now=None) -> list[str]:
    """Same order, but models that failed (429, timeout, bad reply) within `cooldown_hours` go last."""
    h = _health_load(path)
    now = now or datetime.now(timezone.utc)

    def cooling(m):
        e = h.get(m) or {}
        if not e.get("last_fail") or (e.get("last_ok") and e["last_ok"] > e["last_fail"]):
            return False
        return (now - datetime.fromisoformat(e["last_fail"])).total_seconds() < cooldown_hours * 3600
    return [m for m in models if not cooling(m)] + [m for m in models if cooling(m)]

# Models that accept Anthropic's server-side refusal fallback ("default" routing).
_FALLBACK_OK = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}


def _post_json(url: str, body: dict, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    deadline = time.monotonic() + timeout
    try:
        # Total deadline, not just a socket timeout: OpenRouter keeps slow requests alive with whitespace,
        # so a per-read timeout would never fire while a free model "thinks" for minutes.
        with urllib.request.urlopen(req, timeout=min(timeout, 30)) as r:
            chunks = []
            while True:
                if time.monotonic() > deadline:
                    raise ProviderUnavailable(f"no complete reply within {timeout:.0f}s from {url.split('?')[0]}")
                chunk = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
                if not chunk:
                    break
                chunks.append(chunk)
            return json.loads(b"".join(chunks) or b"{}")
    except urllib.error.HTTPError as e:
        detail = _error_detail(e)
        if e.code in (401, 403):
            raise MissingKey(f"credentials rejected (HTTP {e.code}) by {url.split('?')[0]}{detail}") from None
        raise ProviderUnavailable(f"HTTP {e.code} from {url.split('?')[0]}{detail}") from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise ProviderUnavailable(f"cannot reach {url.split('?')[0]}: {e.__class__.__name__}") from None


def _error_detail(e: urllib.error.HTTPError) -> str:
    """Short provider message (e.g. OpenRouter data-policy or rate-limit text). Never contains the key."""
    try:
        body = e.read(2000).decode("utf-8", "replace")
        data = json.loads(body)
        msg = (data.get("error") or {}).get("message") if isinstance(data.get("error"), dict) else data.get("error")
        msg = msg or data.get("message") or body
    except Exception:
        return ""
    return f": {str(msg).strip()[:200]}" if msg else ""


def _get_json(url: str, timeout: float = 20) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "toro-seduto"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise ProviderUnavailable(f"HTTP {e.code} from {url.split('?')[0]}{_error_detail(e)}") from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise ProviderUnavailable(f"cannot reach {url.split('?')[0]}: {e.__class__.__name__}") from None


def free_models(base_url: str, ttl_hours: float = 24, refresh: bool = False, cache=None) -> list[str]:
    """Ids of the free (":free", price 0) text models listed by an OpenRouter-style /models endpoint.

    Cached for `ttl_hours` in data/llm_free_models.json. Sorted by context length, largest first.
    """
    cache = cache or FREE_POOL_CACHE
    base_url = base_url.rstrip("/")
    if not refresh and cache.exists():
        try:
            c = json.loads(cache.read_text(encoding="utf-8"))
            age_h = (datetime.now(timezone.utc) - datetime.fromisoformat(c["fetched"])).total_seconds() / 3600
            if c.get("base_url") == base_url and age_h < ttl_hours and c.get("models"):
                return list(c["models"])
        except (ValueError, KeyError, OSError):
            pass
    data = _get_json(f"{base_url}/models")
    found = []
    for m in data.get("data") or []:
        mid = str(m.get("id", ""))
        price = m.get("pricing") or {}
        out = ((m.get("architecture") or {}).get("output_modalities")) or ["text"]
        # ":free" ids only (price-0 media models are not chat models); "~" ids are aliases of listed ones
        is_free = mid.endswith(":free") and str(price.get("prompt", "0")) in ("0", "0.0")
        if is_free and "text" in out and not mid.startswith(("openrouter/", "~")):
            found.append((int(m.get("context_length") or 0), mid))
    models = [mid for _, mid in sorted(found, key=lambda x: (-x[0], x[1]))]
    if models:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"fetched": datetime.now(timezone.utc).isoformat(), "base_url": base_url,
                                     "models": models}, indent=1), encoding="utf-8")
    return models


def pool_candidates(models: list[str], spec: str, include: list[str] | None = None,
                    exclude: list[str] | None = None) -> list[str]:
    """`spec` is "free:*" (all) or "free:<text>" (ids containing text). include/exclude are substrings."""
    want = spec.split(":", 1)[1].strip().lower() if ":" in spec else "*"
    out = []
    for mid in models:
        low = mid.lower()
        if want not in ("", "*") and want not in low:
            continue
        if include and not any(x.lower() in low for x in include):
            continue
        if exclude and any(x.lower() in low for x in exclude):
            continue
        out.append(mid)
    return out


def extract_json(text: str) -> dict:
    """First JSON object in a model reply (tolerates <think> blocks and ``` fences)."""
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    text = text.replace("```json", "```")
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start:i + 1])
                    except ValueError:
                        break
                    if isinstance(obj, dict):
                        return obj
                    break
        start = text.find("{", start + 1)
    raise ValueError("no JSON object in the reply")


class Ollama:
    name = "ollama"

    def __init__(self, cfg: dict):
        self.base_url = os.environ.get(cfg.get("base_url_env", "OLLAMA_HOST"), cfg.get("base_url", "http://localhost:11434"))
        self.timeout = cfg.get("timeout_s", 300)

    def complete(self, model: str, system: str, user: str, *, json_mode: bool, max_tokens: int, effort: str, **_):
        body = {"model": model, "stream": False, "options": {"temperature": 0, "num_predict": max_tokens},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode:
            body["format"] = "json"
        data = _post_json(f"{self.base_url}/api/chat", body, {}, self.timeout)
        return data["message"]["content"], {"input": data.get("prompt_eval_count", 0), "output": data.get("eval_count", 0)}


class OpenAICompatible:
    """Any /chat/completions endpoint: OpenRouter, Groq, Gemini (OpenAI mode), LM Studio, vLLM.

    model "free:*" (or "free:<text>") = rotate over the provider's free models (OpenRouter /models):
    a rate-limited or unavailable model is skipped and the next one is tried.
    """
    name = "openai_compat"

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.base_url = cfg["base_url"].rstrip("/")
        self.key_name = cfg.get("key_name", "openai_compat")
        self.timeout = cfg.get("timeout_s", 120)

    def _key(self) -> str | None:
        key, _ = get_key(self.key_name)
        if not key and not self.base_url.startswith(("http://localhost", "http://127.0.0.1")):
            raise MissingKey(f"no key for '{self.key_name}': run `toro llm set-key {self.key_name}` "
                             f"or set {self.key_name.upper()}_API_KEY in .env")
        return key

    def _one(self, key, model, system, user, json_mode, max_tokens):
        body = {"model": model, "temperature": 0, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode and self.cfg.get("json_response_format"):
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        if "openrouter.ai" in self.base_url:
            headers["X-Title"] = "Toro Seduto"
        if self.cfg.get("reasoning_effort"):  # OpenRouter unified field; models without reasoning ignore it
            body["reasoning"] = {"effort": self.cfg["reasoning_effort"]}
        data = _post_json(f"{self.base_url}/chat/completions", body, headers, self.timeout)
        if data.get("error"):
            err = data["error"]
            raise ProviderUnavailable(f"{model}: {(err.get('message') if isinstance(err, dict) else err)!s:.200}")
        choices = data.get("choices") or []
        text = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
        if not text.strip():
            raise ProviderUnavailable(f"{model}: empty reply")
        usage = data.get("usage") or {}
        return text, {"input": usage.get("prompt_tokens", 0), "output": usage.get("completion_tokens", 0),
                      "served_model": data.get("model") or model}

    def pick(self, key: str | None, spec: str) -> str:
        """"pick:a,b,c" -> the first model id offered by this provider that contains a, else b, else c.

        Model names change often (new versions, retirements): we ask the provider's /models list
        (cached 24h) instead of hard-coding ids that break when renamed.
        """
        from toro import net

        prefs = [x.strip().lower() for x in spec.split(":", 1)[1].split(",") if x.strip()]
        try:
            data = net.get_json(f"{self.base_url}/models", ttl_s=86400, max_stale_s=7 * 86400, retries=1,
                                headers={"Authorization": f"Bearer {key}"} if key else None)
        except (net.FetchError, ValueError) as e:
            raise ProviderUnavailable(f"cannot list models at {self.base_url}: {e}") from None
        ids = [str(m.get("id", "")) for m in (data.get("data") or []) if m.get("active", True) is not False]
        for pref in prefs:
            for mid in ids:
                if pref in mid.lower():
                    return mid.removeprefix("models/")  # Gemini lists "models/<id>"
        raise ProviderUnavailable(f"none of {prefs} offered at {self.base_url}")

    def complete(self, model: str, system: str, user: str, *, json_mode: bool, max_tokens: int, effort: str,
                 rotate: int = 0, **_):
        key = self._key()
        if model.startswith("pick:"):
            model = self.pick(key, model)
        if not model.startswith("free:"):
            return self._one(key, model, system, user, json_mode, max_tokens)
        pool = self.cfg.get("free_pool") or {}
        models = pool_candidates(free_models(self.base_url, pool.get("cache_hours", 24)), model,
                                 pool.get("include"), pool.get("exclude"))
        if not models:
            raise ProviderUnavailable(f"no free models match '{model}' at {self.base_url}")
        start = rotate % len(models)
        order = health_order(models[start:] + models[:start], float(pool.get("cooldown_hours", 2)))
        errors = []
        for mid in order[: int(pool.get("max_tries", 4))]:
            t0 = time.perf_counter()
            try:
                out = self._one(key, mid, system, user, json_mode, max_tokens)
                health_record(mid, True, time.perf_counter() - t0)
                return out
            except ProviderUnavailable as e:
                health_record(mid, False, time.perf_counter() - t0, str(e))
                errors.append(str(e))
                time.sleep(float(pool.get("pause_s", 1)))
        raise ProviderUnavailable("all free models tried failed: " + " | ".join(errors)[:600])


class Anthropic:
    """Official SDK. Credentials: key in the OS store, else ANTHROPIC_API_KEY, else an `ant auth login` profile."""
    name = "anthropic"

    def __init__(self, cfg: dict):
        self.cfg = cfg

    def complete(self, model: str, system: str, user: str, *, json_mode: bool, max_tokens: int, effort: str, **_):
        import anthropic

        key, _ = get_key("anthropic")
        client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
        kwargs = dict(
            model=model,
            max_tokens=max_tokens,
            # CORE + RULES + role prompt are identical across calls: cache them.
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
            output_config={"effort": effort},
        )
        try:
            if model in _FALLBACK_OK:
                resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"],
                                                   fallbacks="default", **kwargs)
            else:
                resp = client.messages.create(**kwargs)
        except anthropic.AuthenticationError:
            raise MissingKey("Anthropic credentials rejected or missing: `ant auth login` or `toro llm set-key anthropic`") from None
        except anthropic.PermissionDeniedError:
            raise MissingKey("Anthropic credentials lack permission for this model") from None
        except anthropic.RateLimitError:
            raise ProviderUnavailable("Anthropic rate limit after retries") from None
        except anthropic.APIStatusError as e:
            raise ProviderUnavailable(f"Anthropic API error {e.status_code}") from None
        except anthropic.APIConnectionError:
            raise ProviderUnavailable("cannot reach the Anthropic API") from None
        if resp.stop_reason == "refusal":
            raise Refusal("model declined the request")
        text = "".join(b.text for b in resp.content if b.type == "text")
        u = resp.usage
        return text, {"input": u.input_tokens or 0, "output": u.output_tokens or 0,
                      "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
                      "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
                      "served_model": resp.model}


REGISTRY = {"ollama": Ollama, "openai_compatible": OpenAICompatible, "anthropic": Anthropic}
