"""Provider adapters. Each returns (text, usage dict). They raise toro.llm.errors.*"""
import json
import os
import urllib.error
import urllib.request

from toro.llm.errors import MissingKey, ProviderUnavailable, Refusal
from toro.llm.secrets import get_key

# Models that accept Anthropic's server-side refusal fallback ("default" routing).
_FALLBACK_OK = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}


def _post_json(url: str, body: dict, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise ProviderUnavailable(f"HTTP {e.code} from {url.split('?')[0]}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ProviderUnavailable(f"cannot reach {url.split('?')[0]}: {e.__class__.__name__}") from None


class Ollama:
    name = "ollama"

    def __init__(self, cfg: dict):
        self.base_url = os.environ.get(cfg.get("base_url_env", "OLLAMA_HOST"), cfg.get("base_url", "http://localhost:11434"))
        self.timeout = cfg.get("timeout_s", 300)

    def complete(self, model: str, system: str, user: str, *, json_mode: bool, max_tokens: int, effort: str):
        body = {"model": model, "stream": False, "options": {"temperature": 0, "num_predict": max_tokens},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode:
            body["format"] = "json"
        data = _post_json(f"{self.base_url}/api/chat", body, {}, self.timeout)
        return data["message"]["content"], {"input": data.get("prompt_eval_count", 0), "output": data.get("eval_count", 0)}


class OpenAICompatible:
    """Any /chat/completions endpoint: OpenRouter, Groq, Gemini (OpenAI mode), LM Studio, vLLM."""
    name = "openai_compat"

    def __init__(self, cfg: dict):
        self.base_url = cfg["base_url"].rstrip("/")
        self.key_name = cfg.get("key_name", "openai_compat")
        self.timeout = cfg.get("timeout_s", 120)

    def complete(self, model: str, system: str, user: str, *, json_mode: bool, max_tokens: int, effort: str):
        key, _ = get_key(self.key_name)
        if not key and not self.base_url.startswith(("http://localhost", "http://127.0.0.1")):
            raise MissingKey(f"no key for '{self.key_name}': run `toro llm set-key {self.key_name}`")
        body = {"model": model, "temperature": 0, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        data = _post_json(f"{self.base_url}/chat/completions", body, headers, self.timeout)
        usage = data.get("usage") or {}
        return data["choices"][0]["message"]["content"], {"input": usage.get("prompt_tokens", 0),
                                                          "output": usage.get("completion_tokens", 0)}


class Anthropic:
    """Official SDK. Credentials: key in the OS store, else ANTHROPIC_API_KEY, else an `ant auth login` profile."""
    name = "anthropic"

    def __init__(self, cfg: dict):
        self.cfg = cfg

    def complete(self, model: str, system: str, user: str, *, json_mode: bool, max_tokens: int, effort: str):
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
