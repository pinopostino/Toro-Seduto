import json
from datetime import datetime, timedelta, timezone

import pytest

from toro.llm import budget, client
from toro.llm.errors import BudgetExceeded, ProviderUnavailable


def test_cost_local_is_free():
    assert budget.cost_usd("qwen3:8b", "ollama", 10_000, 10_000) == 0.0


def test_cost_known_model():
    # 1M in + 1M out on claude-opus-5-5 = 4 + 20 USD
    assert budget.cost_usd("claude-opus-5-5", "anthropic", 1_000_000, 1_000_000) == pytest.approx(24.0)


def test_cost_unknown_paid_model_is_conservative():
    assert budget.cost_usd("mystery", "openai_compatible", 1_000_000, 0) == pytest.approx(10.0)


def test_spent_today_ignores_other_days(tmp_path):
    ledger = tmp_path / "usage.jsonl"
    old = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    ledger.write_text(json.dumps({"ts": old, "cost_usd": 5.0}) + "\n", encoding="utf-8")
    budget.record({"cost_usd": 0.25}, ledger)
    budget.record({"cost_usd": 0.50}, ledger)
    assert budget.spent_today(ledger) == pytest.approx(0.75)


class _Down:
    def __init__(self, cfg):
        pass

    def complete(self, *a, **k):
        raise ProviderUnavailable("down")


class _Echo:
    def __init__(self, cfg):
        pass

    def complete(self, model, system, user, **k):
        return f"{model}:{user}", {"input": 3, "output": 2}


CFG = {
    "daily_budget_usd": 1.0,
    "providers": {"paid": {"type": "paid"}, "local": {"type": "ollama"}},
    "tiers": {"strong": {"provider": "paid", "model": "big", "fallback": {"provider": "local", "model": "small"}}},
}


@pytest.fixture
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(budget, "LEDGER", tmp_path / "usage.jsonl")
    monkeypatch.setattr(client, "load_env", lambda: {})


def test_fallback_when_primary_down(monkeypatch, isolated):
    monkeypatch.setattr(client, "REGISTRY", {"paid": _Down, "ollama": _Echo})
    r = client.complete("strong", "sys", "hi", cfg=CFG)
    assert r.fallback_used and r.model == "small" and r.text == "small:hi" and r.cost_usd == 0.0


def test_budget_exceeded_uses_fallback(monkeypatch, isolated):
    budget.record({"cost_usd": 2.0})
    monkeypatch.setattr(client, "REGISTRY", {"paid": _Echo, "ollama": _Echo})
    r = client.complete("strong", "sys", "hi", cfg=CFG)
    assert r.fallback_used and r.provider == "local"


def test_budget_exceeded_without_fallback_raises(monkeypatch, isolated):
    budget.record({"cost_usd": 2.0})
    cfg = {**CFG, "tiers": {"strong": {"provider": "paid", "model": "big"}}}
    monkeypatch.setattr(client, "REGISTRY", {"paid": _Echo})
    with pytest.raises(BudgetExceeded):
        client.complete("strong", "sys", "hi", cfg=cfg)
