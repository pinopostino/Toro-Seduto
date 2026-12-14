"""Tier-based LLM calls with budget guard and fallback (config/routing.yaml -> llm)."""
from dataclasses import dataclass

import yaml

from toro.llm import budget
from toro.llm.errors import BudgetExceeded, MissingKey, ProviderUnavailable
from toro.llm.providers import REGISTRY
from toro.paths import CONFIG, load_env


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    tier: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    fallback_used: bool = False


def load_config() -> dict:
    cfg = yaml.safe_load((CONFIG / "routing.yaml").read_text(encoding="utf-8"))
    return cfg.get("llm") or {}


def _provider(cfg: dict, name: str):
    pcfg = (cfg.get("providers") or {}).get(name)
    if not pcfg:
        raise MissingKey(f"provider '{name}' not defined in config/routing.yaml llm.providers")
    return REGISTRY[pcfg["type"]](pcfg), pcfg


def is_free(pcfg: dict, model: str) -> bool:
    """Local, flagged free, an OpenRouter ":free" model or the free pool ("free:*")."""
    return pcfg["type"] == "ollama" or bool(pcfg.get("free")) or model.endswith(":free") or model.startswith("free:")


def _call(cfg: dict, tier: str, target: dict, system: str, user: str, json_mode: bool, rotate: int = 0) -> LLMResult:
    provider, pcfg = _provider(cfg, target["provider"])
    paid = not is_free(pcfg, target["model"])
    if paid and budget.spent_today() >= float(cfg.get("daily_budget_usd", 0)):
        raise BudgetExceeded(f"daily LLM budget of ${cfg.get('daily_budget_usd', 0)} reached")
    text, usage = provider.complete(target["model"], system, user, json_mode=json_mode,
                                    max_tokens=int(target.get("max_tokens") or cfg.get("max_tokens_default", 16000)),
                                    effort=target.get("effort", "medium"), rotate=rotate)
    if usage.get("served_model", "").endswith(":free"):
        paid = False
    price = tuple(pcfg["price_per_mtok"]) if pcfg.get("price_per_mtok") else None
    cost = 0.0 if not paid else budget.cost_usd(target["model"], pcfg["type"], usage["input"], usage["output"],
                                                usage.get("cache_read", 0), usage.get("cache_write", 0), price)
    budget.record({"tier": tier, "provider": target["provider"], "model": target["model"],
                   "input": usage["input"], "output": usage["output"],
                   "cache_read": usage.get("cache_read", 0), "cost_usd": round(cost, 6)})
    return LLMResult(text, target["provider"], usage.get("served_model", target["model"]), tier,
                     usage["input"], usage["output"], cost)


def chain(target: dict) -> list[dict]:
    """The target followed by its `fallback` (one) and `fallbacks` (list), in order."""
    out = [target]
    if target.get("fallback"):
        out.append(target["fallback"])
    out.extend(target.get("fallbacks") or [])
    return out


def complete(tier: str, system: str, user: str, json_mode: bool = False, cfg: dict | None = None,
             target: dict | None = None, rotate: int = 0) -> LLMResult:
    """Call the model configured for `tier` ('fast' | 'strong'), or `target` if given; walk the fallback chain.

    `rotate` shifts the starting model of a free pool, so parallel agents use different free models.
    """
    load_env()
    cfg = cfg or load_config()
    target = target or (cfg.get("tiers") or {}).get(tier)
    if not target:
        raise MissingKey(f"tier '{tier}' not defined in config/routing.yaml llm.tiers")
    errors: list[str] = []
    last: Exception | None = None
    for i, t in enumerate(chain(target)):
        try:
            result = _call(cfg, tier, t, system, user, json_mode, rotate)
            result.fallback_used = i > 0
            return result
        except (MissingKey, BudgetExceeded, ProviderUnavailable) as e:
            errors.append(f"{t.get('provider')}:{t.get('model')}: {e}")
            last = e
    if len(errors) == 1:
        raise last
    raise last.__class__(" || ".join(errors)[:900])
