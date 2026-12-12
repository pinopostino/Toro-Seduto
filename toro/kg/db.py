"""Knowledge graph database (DuckDB, single local file)."""
from pathlib import Path

import duckdb

from toro.paths import KG_DB, ROOT

SCHEMAS = [ROOT / "kg" / "schema.sql", ROOT / "kg" / "quant_schema.sql"]  # idempotent (IF NOT EXISTS)


def connect(path: Path = KG_DB, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path), read_only=read_only)


def init(path: Path = KG_DB, reset: bool = False) -> list[str]:
    """Create all tables from kg/*.sql. Returns the table names."""
    if reset and path.exists():
        path.unlink()
    con = connect(path)
    try:
        for sql in SCHEMAS:
            con.execute(sql.read_text(encoding="utf-8"))
        return [r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables ORDER BY table_name").fetchall()]
    finally:
        con.close()


def stats(path: Path = KG_DB) -> dict[str, int]:
    con = connect(path, read_only=True)
    try:
        tables = [r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables ORDER BY table_name").fetchall()]
        return {t: con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tables}
    finally:
        con.close()
