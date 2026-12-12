"""Deterministic, code-only guards for the MVP desk.

In ``config/routing.yaml`` the roles CAPO, AUDITOR, DATA_QA and SENTINEL are listed in
``code_only_in_mvp``: their prompt rules are implemented here as pure functions (no
network, no LLM, no file writes, no side effects).
"""

from toro.guards.sanitize import sanitize_text
from toro.guards.injection import detect_injection
from toro.guards.data_qa import check_bars
from toro.guards.auditor import audit
from toro.guards.capo import decide

__all__ = [
    "sanitize_text",
    "detect_injection",
    "check_bars",
    "audit",
    "decide",
]
