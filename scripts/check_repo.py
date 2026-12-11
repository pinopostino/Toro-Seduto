"""Repo integrity checks (run in CI): `python scripts/check_repo.py`.

1. Every [TAG] cited in agents/ and knowledge/ exists in docs/research/LIBRARY.md.
2. Every agent prompt has a header line with tier/trigger/budget and an Output spec.
3. Every agent in config/routing.yaml has a prompt file, and vice versa.
4. JSON schemas parse.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
errors = []

library = (ROOT / "docs/research/LIBRARY.md").read_text(encoding="utf-8")
known = set(re.findall(r"^\| ([A-Z0-9][A-Z0-9-]+) \|", library, re.M))

prompts = sorted((ROOT / "agents").rglob("*.md"))
cite = re.compile(r"\[([A-Z0-9][A-Z0-9-]{2,})\]")
for f in prompts + [ROOT / "knowledge/RULES.md"]:
    text = f.read_text(encoding="utf-8")
    for tag in set(cite.findall(text)):
        if tag not in known:
            errors.append(f"{f.relative_to(ROOT)}: unknown tag [{tag}]")

roles = {}
for f in prompts:
    if f.name == "CORE.md":
        continue
    text = f.read_text(encoding="utf-8")
    head = text.splitlines()[0]
    m = re.match(r"# ([A-Z_]+) — .*tier: (fast|strong).*trigger:.*budget: \d+", head)
    if not m:
        errors.append(f"{f.relative_to(ROOT)}: bad header line")
        continue
    roles[m.group(1)] = f
    if "Output" not in text:
        errors.append(f"{f.relative_to(ROOT)}: missing Output spec")

routing = (ROOT / "config/routing.yaml").read_text(encoding="utf-8")
routed = set(re.findall(r"\b([A-Z][A-Z_]{2,})\b", routing.split("\ntiers:")[0]))
routed &= set(json.loads((ROOT / "schemas/report.schema.json").read_text(encoding="utf-8"))
              ["properties"]["agent"]["enum"])
for r in routed - roles.keys():
    errors.append(f"routing.yaml: {r} has no prompt file")
for r in roles.keys() - routed - {"CAPO"}:
    errors.append(f"{roles[r].relative_to(ROOT)}: role {r} not in routing.yaml")

for s in (ROOT / "schemas").glob("*.json"):
    try:
        json.loads(s.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        errors.append(f"{s.name}: {e}")

if errors:
    print("\n".join(errors))
    sys.exit(1)
print(f"OK: {len(roles)} agents, {len(known)} library tags, all citations resolved.")
