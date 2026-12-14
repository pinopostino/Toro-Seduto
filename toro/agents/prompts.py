"""Agent prompts: CORE + RULES (shared, cacheable prefix) + the role file in agents/<desk>/<role>.md."""
from __future__ import annotations

import re
from functools import lru_cache

from toro.paths import ROOT

AGENTS_DIR = ROOT / "agents"
RULES = ROOT / "knowledge" / "RULES.md"
_HEADER = re.compile(r"^#\s+([A-Z_]+)\s+—(.*)$")


@lru_cache(maxsize=1)
def roles() -> dict[str, dict]:
    """{"NEWS": {"path", "tier", "budget"}, ...} parsed from each role file's first line."""
    out = {}
    for path in sorted(AGENTS_DIR.rglob("*.md")):
        if path.name == "CORE.md":
            continue
        first = path.read_text(encoding="utf-8").splitlines()[0]
        m = _HEADER.match(first)
        if not m:
            continue
        rest = m.group(2)
        tier = re.search(r"tier:\s*(\w+)", rest)
        budget = re.search(r"budget:\s*(\d+)", rest)
        out[m.group(1)] = {"path": path, "tier": tier.group(1) if tier else "fast",
                           "budget": int(budget.group(1)) if budget else 500}
    return out


def system_prompt(agent: str) -> str:
    role = roles().get(agent)
    if not role:
        raise KeyError(f"no prompt file for agent {agent} in agents/")
    core = (AGENTS_DIR / "CORE.md").read_text(encoding="utf-8")
    rules = RULES.read_text(encoding="utf-8") if RULES.exists() else ""
    return f"{core}\n\n{rules}\n\n{role['path'].read_text(encoding='utf-8')}"
