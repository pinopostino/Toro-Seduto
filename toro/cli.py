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
app.add_typer(repo_app, name="repo")
app.add_typer(mt5_app, name="mt5")
app.add_typer(kg_app, name="kg")
app.add_typer(models_app, name="models")
console = Console()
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


@models_app.command("pull")
def models_pull() -> None:
    """Download the local models listed in config/routing.yaml (needs Ollama)."""
    cfg = yaml.safe_load((CONFIG / "routing.yaml").read_text(encoding="utf-8"))
    models = sorted(set((cfg.get("ollama_models") or {}).values()))
    if not models:
        console.print("[yellow]No ollama_models in config/routing.yaml[/]")
        raise typer.Exit(1)
    for m in models:
        console.print(f"Pulling {m} ...")
        if subprocess.call(["ollama", "pull", m]) != 0:
            console.print(f"[red]Failed: {m}. Is Ollama installed and running?[/]")
            raise typer.Exit(1)


if __name__ == "__main__":
    app()
