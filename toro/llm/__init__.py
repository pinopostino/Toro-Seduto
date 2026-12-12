"""LLM providers for the agents: local (Ollama), Anthropic, any OpenAI-compatible endpoint.

Usage:
    from toro.llm import complete
    result = complete("fast", system=core_prompt, user=dossier_json, json_mode=True)
"""
from toro.llm.client import LLMResult, complete

__all__ = ["LLMResult", "complete"]
