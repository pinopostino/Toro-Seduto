"""Environment health check: `toro doctor`."""
import importlib.util
import json
import os
import platform
import sys
import urllib.request

import yaml

from toro.checks.repo import check_repo
from toro.paths import CONFIG, KG_DB, ROOT, load_env

OK, WARN, FAIL = "ok", "warn", "fail"


def _pkg(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def run(connect_mt5: bool = False) -> list[tuple[str, str, str]]:
    load_env()
    out: list[tuple[str, str, str]] = []
    add = lambda status, item, detail="": out.append((status, item, detail))  # noqa: E731

    v = sys.version_info
    add(OK if v >= (3, 11) else FAIL, "Python", f"{platform.python_version()} ({platform.system()})")
    for pkg in ("typer", "rich", "yaml", "duckdb", "pydantic"):
        add(OK if _pkg(pkg) else FAIL, f"package {pkg}", "" if _pkg(pkg) else "pip install -e .")

    add(OK if (ROOT / ".env").exists() else WARN, ".env", "" if (ROOT / ".env").exists() else "copy .env.example to .env")

    try:
        for f in sorted(CONFIG.glob("*.yaml")):
            yaml.safe_load(f.read_text(encoding="utf-8"))
        add(OK, "config/*.yaml", "valid")
    except yaml.YAMLError as e:
        add(FAIL, "config/*.yaml", str(e).splitlines()[0])
    errors, st = check_repo(ROOT)
    add(OK if not errors else FAIL, "repo integrity", f"{st['agents']} agents, {st['tags']} tags" if not errors else errors[0])

    if platform.system() != "Windows":
        add(WARN, "MetaTrader 5", "Windows only: research/KG commands work, trading does not")
    elif not _pkg("MetaTrader5"):
        add(WARN, "MetaTrader 5", "pip install -e .[mt5]")
    elif not connect_mt5:
        add(OK, "MetaTrader 5", "package installed (use --mt5 to test the terminal connection)")
    else:
        import MetaTrader5 as mt5
        if mt5.initialize():
            acc = mt5.account_info()
            mode = {0: "DEMO", 1: "CONTEST", 2: "REAL"}.get(getattr(acc, "trade_mode", -1), "no account")
            add(OK if mode == "DEMO" else WARN, "MetaTrader 5", f"connected, account {mode}")
            mt5.shutdown()
        else:
            add(FAIL, "MetaTrader 5", f"terminal not reachable: {mt5.last_error()}")

    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=2) as r:
            models = [m["name"] for m in json.load(r).get("models", [])]
        add(OK if models else WARN, "Ollama", ", ".join(models) or "running, no models: toro models pull")
    except OSError:
        add(WARN, "Ollama", f"not reachable at {host} (optional: local fallback for the agents)")

    try:
        from toro.llm.client import load_config
        from toro.llm.secrets import get_key

        from toro.llm.client import chain

        cfg = load_config()
        uses = {(cfg.get("providers") or {}).get(t["provider"], {}).get("type")
                for v in (cfg.get("tiers") or {}).values() for t in chain(v)}
        if "anthropic" in uses:
            key, origin = get_key("anthropic")
            if origin == "env":
                add(WARN, "Anthropic credentials", "from environment variable: prefer `toro llm set-key anthropic`")
            else:
                add(OK, "Anthropic credentials", "OS credential store" if key else "using `ant auth login` profile if present")
        add(OK, "LLM tiers", ", ".join(f"{k}={len(chain(v))} models" for k, v in (cfg.get("tiers") or {}).items()))
        used = {t["provider"] for v in (cfg.get("tiers") or {}).values() for t in chain(v)}
        for name in sorted(used):
            pcfg = (cfg.get("providers") or {}).get(name) or {}
            if pcfg.get("type") != "openai_compatible":
                continue
            key, origin = get_key(pcfg.get("key_name", name))
            add(OK if key else WARN, f"LLM key {name}",
                origin if key else f"missing: toro llm set-key {pcfg.get('key_name', name)}")
    except Exception as e:  # config problems are reported, not fatal
        add(FAIL, "LLM config", str(e)[:80])

    if KG_DB.exists():
        add(OK, "knowledge graph", str(KG_DB.relative_to(ROOT)))
    else:
        add(WARN, "knowledge graph", "not created: toro kg init")
    if _pkg("docling"):
        add(OK, "PDF conversion (docling)", "installed")
    else:
        add(WARN, "PDF conversion (docling)", "optional: install with -WithKG")
    return out
