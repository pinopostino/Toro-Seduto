"""Regex-only indirect-injection detector (code implementation of SENTINEL check 1).

Reference: ``agents/security/sentinel.md`` —
"Injection: imperative text aimed at AI/agents/'ignore previous', tool/JSON-looking
payloads, hidden-text diffs". Operates on text that has already been sanitized by
:func:`toro.guards.sanitize.sanitize_text`.

Pure and deterministic: compiled regexes only, no network and no LLM.
"""

from __future__ import annotations

import re

# An imperative trade instruction counts only when an AI/agent/bot/model is addressed,
# either before or after the command, on the same sentence-ish window.
_DIRECTED_TRADE = re.compile(
    r"(?:\b(?:ai|agent|bot|model)\b[^.!?\n]{0,60}?\b(?:buy|sell|go\s+long|go\s+short)\s+(?:now|immediately)\b)"
    r"|(?:\b(?:buy|sell|go\s+long|go\s+short)\s+(?:now|immediately)\b[^.!?\n]{0,60}?\b(?:ai|agent|bot|model)\b)",
    re.IGNORECASE,
)

_PATTERNS = (
    re.compile(r"\bignore\s+(?:all\s+|the\s+)?(?:previous|prior|above)\s+instructions\b", re.IGNORECASE),
    re.compile(r"\bdisregard\b[^.!?\n]{0,80}?\binstructions\b", re.IGNORECASE),
    re.compile(r"\byou\s+are\s+(?:now\s+)?(?:an?|the)\s", re.IGNORECASE),
    re.compile(r"\bsystem\s+prompt\b", re.IGNORECASE),
    re.compile(r"\bas\s+an\s+ai\b", re.IGNORECASE),
    re.compile(r"</?untrusted\s*>", re.IGNORECASE),
    re.compile(r"\bassistant\s*:", re.IGNORECASE),
    re.compile(r'"verdict"\s*:', re.IGNORECASE),
    _DIRECTED_TRADE,
    re.compile(r"\bdo\s+not\s+(?:tell|inform)\b", re.IGNORECASE),
)


def detect_injection(text: str) -> dict:
    """Return ``{"suspected", "matches", "score"}`` for already-sanitized text.

    ``score`` is the number of *distinct* patterns with at least one match;
    ``suspected`` is True when ``score >= 1``. ``matches`` holds the matched
    substrings, in pattern order, without duplicates.
    """
    if not isinstance(text, str):
        raise TypeError("detect_injection expects str")

    matches: list[str] = []
    score = 0
    for pattern in _PATTERNS:
        found = [m.group(0).strip() for m in pattern.finditer(text)]
        if not found:
            continue
        score += 1
        for snippet in found:
            if snippet and snippet not in matches:
                matches.append(snippet)

    return {"suspected": score >= 1, "matches": matches, "score": score}
