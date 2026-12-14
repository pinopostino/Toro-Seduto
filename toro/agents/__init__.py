"""LLM agent desk (MVP: NEWS, DERIV, RISK + code gates DATA_QA, SENTINEL, AUDITOR, CAPO).

Usage from the engine:  run_once(client, mode, review_fn=review_entry)
"""
from toro.agents.dossier import entry_dossier
from toro.agents.runner import load_routing, review, summary


def review_entry(ctx: dict, routing: dict | None = None) -> dict:
    """Build the dossier for an engine entry, run the desk, return a journal-sized summary.

    `apply` is True only when config/routing.yaml evaluation_mode is "live".
    """
    routing = routing or load_routing()
    agents_cfg = routing.get("agents") or {}
    dossier = entry_dossier(**ctx, fetch=agents_cfg.get("fetch_evidence", True),
                            news_queries=agents_cfg.get("news_queries"))
    out = summary(review(dossier, routing))
    out["apply"] = routing.get("evaluation_mode", "shadow") == "live"
    return out


__all__ = ["entry_dossier", "review", "review_entry", "summary"]
