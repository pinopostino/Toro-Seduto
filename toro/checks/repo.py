"""Repo integrity checks (stdlib only, runs in CI without installing the package).

1. Every [TAG] cited in agents/ and knowledge/ exists in docs/research/LIBRARY.md.
2. Every agent prompt has a header line with tier/trigger/budget and an Output spec.
3. Every agent in config/routing.yaml has a prompt file, and vice versa.
4. JSON schemas parse.
"""
import json
import re
from pathlib import Path


def check_repo(root: Path) -> tuple[list[str], dict]:
    errors: list[str] = []
    library = (root / "docs/research/LIBRARY.md").read_text(encoding="utf-8")
    known = set(re.findall(r"^\| ([A-Z0-9][A-Z0-9-]+) \|", library, re.M))

    prompts = sorted((root / "agents").rglob("*.md"))
    cite = re.compile(r"\[([A-Z0-9][A-Z0-9-]{2,})\]")
    for f in prompts + [root / "knowledge/RULES.md"]:
        for tag in set(cite.findall(f.read_text(encoding="utf-8"))):
            if tag not in known:
                errors.append(f"{f.relative_to(root)}: unknown tag [{tag}]")

    roles: dict[str, Path] = {}
    for f in prompts:
        if f.name == "CORE.md":
            continue
        text = f.read_text(encoding="utf-8")
        m = re.match(r"# ([A-Z_]+) — .*tier: (fast|strong).*trigger:.*budget: \d+", text.splitlines()[0])
        if not m:
            errors.append(f"{f.relative_to(root)}: bad header line")
            continue
        roles[m.group(1)] = f
        if "Output" not in text:
            errors.append(f"{f.relative_to(root)}: missing Output spec")

    routing = (root / "config/routing.yaml").read_text(encoding="utf-8")
    enum = json.loads((root / "schemas/report.schema.json").read_text(encoding="utf-8"))["properties"]["agent"]["enum"]
    routed = set(re.findall(r"\b([A-Z][A-Z_]{2,})\b", routing.split("\ntiers:")[0])) & set(enum)
    for r in sorted(routed - roles.keys()):
        errors.append(f"routing.yaml: {r} has no prompt file")
    for r in sorted(roles.keys() - routed - {"CAPO"}):
        errors.append(f"{roles[r].relative_to(root)}: role {r} not in routing.yaml")

    for s in sorted((root / "schemas").glob("*.json")):
        try:
            json.loads(s.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            errors.append(f"{s.name}: {e}")

    return errors, {"agents": len(roles), "tags": len(known)}
