"""Toro Seduto command line: `toro --help`."""
import subprocess
import sys

import typer
import yaml
from rich.console import Console
from rich.table import Table

from toro import __version__
from toro.paths import CONFIG, KG_DB, ROOT

app = typer.Typer(help="Toro Seduto: multi-agent trading desk for MetaTrader 5.", no_args_is_help=True)
repo_app = typer.Typer(help="Repository checks.", no_args_is_help=True)
mt5_app = typer.Typer(help="MetaTrader 5 tools (read-only).", no_args_is_help=True)
kg_app = typer.Typer(help="Knowledge graph.", no_args_is_help=True)
models_app = typer.Typer(help="Local LLM models (Ollama).", no_args_is_help=True)
llm_app = typer.Typer(help="LLM providers, API keys and budget.", no_args_is_help=True)
agents_app = typer.Typer(help="LLM agent desk (MVP: NEWS, DERIV, RISK).", no_args_is_help=True)
app.add_typer(repo_app, name="repo")
app.add_typer(mt5_app, name="mt5")
app.add_typer(kg_app, name="kg")
app.add_typer(models_app, name="models")
app.add_typer(llm_app, name="llm")
app.add_typer(agents_app, name="agents")
console = Console(emoji=False)  # ":free:" in model ids must not become an emoji
STYLE = {"ok": "green", "warn": "yellow", "fail": "red"}


@app.command()
def version() -> None:
    """Show the version."""
    console.print(f"toro-seduto {__version__}")


@app.command()
def doctor(mt5: bool = typer.Option(False, "--mt5", help="Also connect to the MT5 terminal.")) -> None:
    """Check that the environment is ready."""
    from toro.doctor import run

    results = run(connect_mt5=mt5)
    table = Table(show_header=True, header_style="bold")
    table.add_column("Status"); table.add_column("Check"); table.add_column("Detail")
    for status, item, detail in results:
        table.add_row(f"[{STYLE[status]}]{status.upper()}[/]", item, detail)
    console.print(table)
    if any(s == "fail" for s, _, _ in results):
        raise typer.Exit(1)


@app.command("mcp")
def mcp_serve() -> None:
    """Run the MCP server (stdio) for Claude Code / OpenCode. Not meant to be run by hand."""
    from toro.mcp_server import serve

    serve()


@repo_app.command("check")
def repo_check() -> None:
    """Verify citations, agent prompts, routing and schemas."""
    from toro.checks.repo import check_repo

    errors, stats = check_repo(ROOT)
    for e in errors:
        console.print(f"[red]{e}[/]")
    if errors:
        raise typer.Exit(1)
    console.print(f"[green]OK[/]: {stats['agents']} agents, {stats['tags']} library tags, all citations resolved.")


@mt5_app.command("check")
def mt5_check() -> None:
    """Read-only diagnostic of the MT5 account and symbols (sends no orders)."""
    from toro.mt5.check import main

    main()


@mt5_app.command("history")
def mt5_history(symbol: list[str] = typer.Option(None, "--symbol", help="Canonical symbol(s); default: active universe"),
                h4: int = typer.Option(20000, help="H4 bars"), d1: int = typer.Option(5000, help="D1 bars")) -> None:
    """Download closed H4/D1 bars to data/history/*.parquet (UTC). Read-only."""
    from toro.mt5.client import MT5Client, MT5Error
    from toro.mt5.history import download
    from toro.run import _edge, load_cfgs

    _, strategy, _ = load_cfgs()
    symbols = symbol or _edge(strategy)[1]
    try:
        client = MT5Client()
        client.connect(trading=False)
    except MT5Error as e:
        console.print(f"[red]{e}[/]")
        raise typer.Exit(1)
    try:
        table = Table("Symbol", "TF", "Bars", "First (UTC)", "Last (UTC)")
        for r in download(client, symbols, {"H4": h4, "D1": d1}):
            if "error" in r:
                table.add_row(r["symbol"], "-", "-", f"[red]{r['error'][:60]}[/]", "")
            else:
                table.add_row(r["symbol"], r["tf"], str(r["bars"]), r["first"][:16], r["last"][:16])
        console.print(table)
    finally:
        client.shutdown()


@app.command("run")
def run_cmd(demo: bool = typer.Option(False, "--demo", help="Send orders (DEMO accounts only). Default: dry-run."),
            loop: bool = typer.Option(False, "--loop", help="Keep running; act at every closed H4 bar"),
            interval: int = typer.Option(60, help="Seconds between checks in --loop"),
            agents: bool = typer.Option(None, "--agents/--no-agents",
                                        help="Agents review allowed entries (default: routing.yaml agents_enabled)")) -> None:
    """Run the engine. Default is a dry-run: decisions are journaled, no orders sent."""
    from toro.agents.runner import load_routing
    from toro.mt5.client import MT5Client, MT5Error
    from toro.run import RefuseToTrade, run_loop, run_once

    routing = load_routing()
    if agents is None:
        agents = bool(routing.get("agents_enabled", False))
    review_fn = None
    if agents:
        from toro.agents import review_entry
        review_fn = review_entry

    mode = "demo" if demo else "dry-run"
    try:
        client = MT5Client()
        client.connect(trading=demo)
    except MT5Error as e:
        console.print(f"[red]{e}[/]")
        raise typer.Exit(1)
    agents_txt = f"agents {routing.get('evaluation_mode', 'shadow')}" if agents else "agents off"
    console.print(f"Toro Seduto [bold]{mode}[/] - {agents_txt} - {'loop' if loop else 'single pass'}")
    try:
        if loop:
            run_loop(client, mode, interval, review_fn=review_fn)
        else:
            for d in run_once(client, mode, review_fn=review_fn):
                style = {"enter": "green", "would_enter": "green", "exit": "yellow", "blocked": "yellow",
                         "kill": "red", "error": "red"}.get(d["action"], "white")
                extra = d.get("reason") or d.get("reasons") or d.get("result") or ""
                console.print(f"[{style}]{d['action']:12}[/] {d.get('symbol', ''):10} {extra}")
                if d.get("agents"):
                    a = d["agents"]
                    console.print(f"{'':12} agents: {a.get('verdict', 'error')} {a.get('reason') or a.get('error') or ''}")
    except RefuseToTrade as e:
        console.print(f"[red]{e}[/]")
        raise typer.Exit(1)
    except KeyboardInterrupt:
        console.print("Stopped. Open positions keep their server-side stops.")
    finally:
        client.shutdown()


@app.command("backtest")
def backtest_cmd(symbol: list[str] = typer.Option(None, "--symbol", help="Default: active universe"),
                 equity: float = typer.Option(10_000.0, help="Initial equity per symbol"),
                 slippage: float = typer.Option(10.0, help="Slippage in points per side"),
                 start: str = typer.Option(None, help="First date (YYYY-MM-DD)"),
                 include_holdout: bool = typer.Option(False, "--include-holdout",
                                                      help="Use the locked holdout period (one-time, logged)")) -> None:
    """Backtest TSMOM_VT_v0 on the MT5 history downloaded with `toro mt5 history`."""
    from toro.research.backtest_run import run
    from toro.run import _edge, load_cfgs

    if include_holdout:
        typer.confirm("The holdout must be used ONCE, for the final test. Use it now?", abort=True)
    symbols = symbol or _edge(load_cfgs()[1])[1]
    out, rows = run(symbols, initial_equity=equity, slippage_points=slippage, include_holdout=include_holdout, start=start)
    table = Table("Symbol", "Period", "Trades", "CAGR", "Sharpe", "Max DD", "Hit", "Avg R")
    for r in rows:
        if "error" in r:
            table.add_row(r["symbol"], f"[red]{r['error'][:60]}[/]", "", "", "", "", "", "")
        else:
            table.add_row(r["symbol"], f"{r['from']} > {r['to']}", str(r["n_trades"]), f"{r['cagr']:.1%}",
                          f"{r['sharpe']:.2f}", f"{r['max_drawdown']:.1%}", f"{r['hit_rate']:.0%}", f"{r['average_r']:.2f}")
    console.print(table)
    console.print(f"Report: {out.relative_to(ROOT)}  |  every run is logged in data/trial_log.jsonl")


@app.command("journal")
def journal_cmd(n: int = typer.Option(20, help="Last N decisions")) -> None:
    """Show the last decisions of the engine."""
    from toro import journal

    table = Table("Time (UTC)", "Mode", "Action", "Symbol", "Detail")
    for e in journal.tail(n):
        detail = e.get("reason") or e.get("reasons") or e.get("result") or e.get("detail") or ""
        table.add_row(e["ts"][:19], e.get("mode", ""), e["action"], e.get("symbol", ""), str(detail)[:60])
    console.print(table)


@app.command("risk-reset")
def risk_reset() -> None:
    """Clear an active kill switch after a written post-mortem (human decision)."""
    from toro.risk.state import RiskState

    s = RiskState.load()
    if not s.kill:
        console.print("No kill switch active.")
        return
    typer.confirm(f"Kill switch '{s.kill}' is active. Clear it and allow new trades?", abort=True)
    s.kill, s.kill_day, s.api_errors = None, None, 0
    s.save()
    console.print("[green]Cleared.[/]")


@kg_app.command("init")
def kg_init(reset: bool = typer.Option(False, "--reset", help="Delete and recreate the database.")) -> None:
    """Create the knowledge graph database."""
    from toro.kg.db import init

    if reset:
        typer.confirm(f"Delete {KG_DB} and recreate it?", abort=True)
    tables = init(reset=reset)
    console.print(f"[green]OK[/]: {KG_DB.relative_to(ROOT)} with {len(tables)} tables")


@kg_app.command("stats")
def kg_stats() -> None:
    """Row count per table."""
    from toro.kg.db import stats

    if not KG_DB.exists():
        console.print("[yellow]Knowledge graph not created: run `toro kg init`[/]")
        raise typer.Exit(1)
    table = Table("Table", "Rows")
    for name, n in stats().items():
        table.add_row(name, str(n))
    console.print(table)


def _docs(only: list[str] | None, include_unverified: bool):
    from toro.kg.corpus import load_manifest

    docs = load_manifest()
    if only:
        docs = [d for d in docs if d["id"] in only]
    elif not include_unverified:
        docs = [d for d in docs if d["status"] == "verified"]
    return docs


@kg_app.command("fetch")
def kg_fetch(only: list[str] = typer.Option(None, "--only", help="Document id(s) from kg/corpus_manifest.yaml"),
             include_unverified: bool = typer.Option(False, help="Also fetch documents marked to_verify"),
             force: bool = typer.Option(False, help="Download again")) -> None:
    """Download corpus documents into corpus/ (git-ignored)."""
    from toro.kg.corpus import fetch_doc

    for d in _docs(only, include_unverified):
        try:
            msg = fetch_doc(d, force=force)
            style = "yellow" if msg.startswith(("MANUAL", "NO ")) else "green"
        except Exception as e:  # network errors, non-PDF answers
            msg, style = f"error: {e.__class__.__name__}: {str(e)[:100]}", "red"
        console.print(f"[{style}]{d['id']:18}[/] {msg}")


@kg_app.command("convert")
def kg_convert(only: list[str] = typer.Option(None, "--only"),
               deep: bool = typer.Option(False, "--deep", help="Docling layout/tables pass (slow, needs -WithKG)"),
               workers: int = typer.Option(2, help="Parallel processes for --deep"),
               formulas: bool = typer.Option(False, help="--deep: also recognise formulas (much slower)"),
               force: bool = typer.Option(False)) -> None:
    """Convert downloaded documents to Markdown: fast text pass, or --deep Docling pass."""
    from toro.kg.corpus import CORPUS, convert_deep, convert_fast

    ids = [d["id"] for d in _docs(only, True) if (CORPUS / d["id"]).exists()]
    if deep:
        for r in convert_deep(ids, workers=workers, formulas=formulas, force=force):
            console.print(f"{r['id']:18} {r['status']} {r.get('seconds', '')}{'s' if 'seconds' in r else ''}")
        return
    table = Table("Doc", "Pages", "Chars/page", "Garbled", "Needs OCR")
    for i in ids:
        r = convert_fast(i)
        if r["status"] == "ok":
            table.add_row(i, str(r["pages"]), str(r["chars_per_page"]), f"{r['garbled_ratio']:.4f}",
                          "[yellow]yes[/]" if r["needs_ocr"] else "no")
    console.print(table)


@kg_app.command("ingest")
def kg_ingest(only: list[str] = typer.Option(None, "--only")) -> None:
    """Load converted documents into the KG (q_source, q_chunk). Uses deep.md when present."""
    from toro.kg.corpus import ingest
    from toro.kg.db import connect, init

    init()
    con = connect()
    try:
        total = 0
        for d in _docs(only, True):
            r = ingest(d, con)
            if r["status"] == "ok":
                total += r["chunks"]
                console.print(f"[green]{d['id']:18}[/] {r['chunks']} chunks from {r['from']}")
            elif r["status"] != "not converted":
                console.print(f"[yellow]{d['id']:18}[/] {r['status']}")
        console.print(f"Total: {total} chunks")
    finally:
        con.close()


@kg_app.command("sources")
def kg_sources() -> None:
    """Documents loaded in the KG with pages and chunks."""
    from toro.kg.db import connect

    con = connect(read_only=True)
    try:
        rows = con.execute("SELECT s.source_id, s.title, s.route, count(c.chunk_id), max(c.page_to) "
                           "FROM q_source s LEFT JOIN q_chunk c USING (source_id) GROUP BY ALL ORDER BY 1").fetchall()
    finally:
        con.close()
    table = Table("Id", "Title", "Version", "Chunks", "Pages")
    for sid, title, route, n, pages in rows:
        table.add_row(sid, title[:50], (route or "").split(":")[-1], str(n), str(pages or ""))
    console.print(table)


@kg_app.command("search")
def kg_search(text: str, limit: int = typer.Option(8, help="Max results")) -> None:
    """Keyword search in the converted books and papers (shows source and page)."""
    from toro.mcp_server import search_chunks

    rows = search_chunks(text, limit)
    if not rows:
        console.print(f"[yellow]No results for '{text}'[/]")
        return
    for r in rows:
        snippet = r["excerpt"]
        console.print(f"[bold]{r['title'][:60]}[/] [dim]p. {r['page_from']}[/]")
        console.print(f"  {snippet}\n")


@kg_app.command("viz")
def kg_viz(open_browser: bool = typer.Option(True, "--open/--no-open")) -> None:
    """Interactive HTML view of the Quant KG (data/kg_view.html)."""
    import webbrowser

    from toro.kg.db import connect, init
    from toro.kg.viz import build

    init()
    con = connect(read_only=True)
    try:
        out, n, e = build(con)
    finally:
        con.close()
    console.print(f"[green]OK[/]: {out.relative_to(ROOT)} ({n} nodes, {e} edges)")
    if open_browser:
        webbrowser.open(out.as_uri())


@models_app.command("pull")
def models_pull() -> None:
    """Download the Ollama models used in config/routing.yaml (llm.tiers)."""
    from toro.llm.client import load_config

    from toro.llm.client import chain

    cfg = load_config()
    models = set()
    for target in (cfg.get("tiers") or {}).values():
        for t in chain(target):
            if t.get("provider") == "ollama":
                models.add(t["model"])
    if not models:
        console.print("[yellow]No Ollama models in config/routing.yaml llm.tiers[/]")
        raise typer.Exit(1)
    for m in sorted(models):
        console.print(f"Pulling {m} ...")
        if subprocess.call(["ollama", "pull", m]) != 0:
            console.print(f"[red]Failed: {m}. Is Ollama installed and running?[/]")
            raise typer.Exit(1)


@llm_app.command("status")
def llm_status() -> None:
    """Show tiers, providers, credential status (masked) and today's spend."""
    from toro.llm import budget
    from toro.llm.client import load_config
    from toro.llm.secrets import get_key, masked

    from toro.llm.client import chain

    cfg = load_config()
    table = Table("Tier", "Order", "Provider", "Model", "Credentials")
    for tier, target in (cfg.get("tiers") or {}).items():
        n_pool = len(target.get("pool") or [target])
        for i, t in enumerate(chain(target)):
            pname = t["provider"]
            pcfg = (cfg.get("providers") or {}).get(pname, {})
            ptype = pcfg.get("type", "?")
            if ptype == "ollama":
                cred = "local, none needed"
            elif ptype == "anthropic":
                key, origin = get_key("anthropic")
                cred = f"{origin}: {masked(key)}" if key else "ant auth login profile, if any"
            else:
                key, origin = get_key(pcfg.get("key_name", pname))
                cred = f"{origin}: {masked(key)}" if key else f"[yellow]missing[/]: toro llm set-key {pcfg.get('key_name', pname)}"
            order = "pool" if i < n_pool else "fallback"
            table.add_row(tier if i == 0 else "", order, pname, t["model"], cred)
    console.print(table)
    console.print(f"Spent today: ${budget.spent_today():.4f} of ${cfg.get('daily_budget_usd', 0):.2f}")


@llm_app.command("set-key")
def llm_set_key(provider: str = typer.Argument(..., help="anthropic | openai_compat | <key_name>")) -> None:
    """Store an API key in the OS credential store (typed hidden, never written to disk in clear)."""
    from toro.llm.secrets import set_key

    value = typer.prompt(f"API key for {provider}", hide_input=True)
    if len(value.strip()) < 8:
        console.print("[red]That does not look like an API key.[/]")
        raise typer.Exit(1)
    set_key(provider, value)
    console.print(f"[green]Saved[/] in the OS credential store (service 'toro-seduto', name '{provider}').")


@llm_app.command("delete-key")
def llm_delete_key(provider: str) -> None:
    """Remove a stored API key."""
    from toro.llm.secrets import delete_key

    console.print("[green]Deleted[/]" if delete_key(provider) else "[yellow]No stored key[/]")


@llm_app.command("free-models")
def llm_free_models(provider: str = typer.Option("openrouter", help="Provider name in routing.yaml"),
                    refresh: bool = typer.Option(False, help="Ignore the 24h cache")) -> None:
    """List the free models a "free:*" tier rotates over (OpenRouter, no key needed to list)."""
    from toro.llm.client import load_config
    from toro.llm.errors import LLMError
    from toro.llm.providers import free_models, pool_candidates

    pcfg = (load_config().get("providers") or {}).get(provider) or {}
    if not pcfg.get("base_url"):
        console.print(f"[red]Provider '{provider}' has no base_url in config/routing.yaml[/]")
        raise typer.Exit(1)
    try:
        models = free_models(pcfg["base_url"], refresh=refresh)
    except LLMError as e:
        console.print(f"[red]{e}[/]")
        raise typer.Exit(1)
    pool = pcfg.get("free_pool") or {}
    used = set(pool_candidates(models, "free:*", pool.get("include"), pool.get("exclude")))
    for m in models:
        console.print(f"{'[green]in pool[/]' if m in used else '[dim]excluded[/]':20} {m}")
    console.print(f"{len(used)} of {len(models)} free models in the pool (max_tries per call: {pool.get('max_tries', 4)})")


@llm_app.command("test")
def llm_test(tier: str = typer.Option("fast", help="Tier to test: fast | strong")) -> None:
    """Send one tiny request and report model, tokens, cost and latency."""
    import time

    from toro.llm import complete
    from toro.llm.errors import LLMError

    start = time.perf_counter()
    try:
        r = complete(tier, system="You are a connectivity test. Reply with JSON only.",
                     user='Return {"ok": true}.', json_mode=True)
    except LLMError as e:
        console.print(f"[red]{e.__class__.__name__}[/]: {e}")
        raise typer.Exit(1)
    console.print(f"[green]OK[/] {r.provider}:{r.model}{' (fallback)' if r.fallback_used else ''} | "
                  f"{r.input_tokens} in / {r.output_tokens} out | ${r.cost_usd:.5f} | "
                  f"{time.perf_counter() - start:.1f}s")
    console.print(r.text.strip()[:200])


@agents_app.command("list")
def agents_list() -> None:
    """Active agents, their tier and the model chain they use."""
    from toro.agents.prompts import roles
    from toro.agents.runner import load_routing
    from toro.llm.client import chain

    routing = load_routing()
    llm = routing.get("llm") or {}
    table = Table("Agent", "Kind", "Tier", "Model chain")
    for a in ("DATA_QA", "SENTINEL"):
        table.add_row(a, "code", "-", "-")
    for a in routing.get("active_llm_agents") or []:
        tier = roles()[a]["tier"]
        target = (llm.get("agent_routing") or {}).get(a) or (llm.get("tiers") or {}).get(tier) or {}
        table.add_row(a, "LLM", tier, " -> ".join(f"{t['provider']}:{t['model']}" for t in chain(target)) if target else "?")
    table.add_row("AUDITOR, CAPO", "code", "-", "-")
    console.print(table)
    console.print(f"evaluation_mode: {routing.get('evaluation_mode', 'shadow')} | "
                  f"agents_enabled in `toro run`: {routing.get('agents_enabled', False)}")


@agents_app.command("test")
def agents_test(symbol: str = typer.Option("BTCUSD", help="Canonical symbol (news and crypto data are real)"),
                side: str = typer.Option("long", help="long | short"),
                offline: bool = typer.Option(False, help="Skip news/derivatives download")) -> None:
    """Run the desk on a TEST dossier: synthetic prices, real free evidence. No MT5 needed, nothing traded."""
    from datetime import datetime, timezone

    import numpy as np
    import pandas as pd

    from toro.agents.dossier import entry_dossier
    from toro.agents.runner import load_routing, review

    routing = load_routing()
    risk = yaml.safe_load((CONFIG / "risk.yaml").read_text(encoding="utf-8"))
    rng = np.random.default_rng(7)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0008, 0.02, 400)))
    d1 = pd.DataFrame({"close": close, "high": close * 1.01, "low": close * 0.99},
                      index=pd.date_range(end=pd.Timestamp.now(tz="UTC").normalize(), periods=400, freq="D"))
    s = 1 if side == "long" else -1
    price = float(close[-1])
    now = datetime.now(timezone.utc)
    dossier = entry_dossier(symbol=symbol, bar=str(now.replace(minute=0, second=0, microsecond=0)), side=s,
                            price=price, stop=price * (1 - 0.06 * s), risk_pct=0.4, d1=d1,
                            spec={"swap_long": -5.0, "swap_short": 1.0, "swap_triple_day": 3},
                            gate_allowed=True, gate_reasons=[], risk_cfg=risk, edge_id="TSMOM_VT_v0", asof=now,
                            portfolio={"n_positions": 1, "open_risk_pct": 0.5, "margin_level_after_pct": 2500,
                                       "spread_ratio": 1.1, "governor_multiplier": 1.0, "trades_today": 0,
                                       "consecutive_losses": 0, "cooldown_active": False},
                            fetch=not offline, news_cfg=(routing.get("agents") or {}).get("news"))
    dossier["dossier_id"] = "TEST-" + dossier["dossier_id"]
    dossier["notes"].insert(0, "TEST DOSSIER: synthetic prices and portfolio")
    n_ev = {t: sum(e["type"] == t for e in dossier["evidence"]) for t in {e["type"] for e in dossier["evidence"]}}
    console.print(f"Evidence: {n_ev}")
    for n in dossier["notes"][1:]:
        console.print(f"[yellow]note[/] {n}")
    console.print("Running agents (free models can take a minute)...")
    out = review(dossier, routing)
    table = Table("Agent", "Verdict", "Conf", "Model", "Claims", "Problem")
    for r in out["reports"]:
        table.add_row(r.get("agent", "?"), r.get("verdict", "?"), f"{r.get('confidence', 0):.2f}",
                      r.get("_model") or "code", str(len(r.get("claims") or [])),
                      (r.get("error") or r.get("reason") or "")[:80])
    console.print(table)
    dec = out["decision"]
    style = "green" if dec["verdict"] == "APPROVE" else "yellow"
    console.print(f"CAPO: [{style}]{dec['verdict']}[/] size x{dec['final_size']:.2f} "
                  f"{dec.get('reason') or ''} | {dec['seconds']}s | mode {dec['mode']}")
    for r in out["reports"]:
        if r.get("error"):
            console.print(f"[red]{r['agent']}[/]: {r['error']}")
    console.print("Full dossier saved in data/dossiers/")


if __name__ == "__main__":
    app()
