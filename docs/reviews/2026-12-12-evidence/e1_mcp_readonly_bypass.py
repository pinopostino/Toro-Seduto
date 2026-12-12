"""E1 - the `kg_query` read-only guard (toro/mcp_server.py:58) does not stop file access.

Runs against a temporary database and a fake secret file. Touches neither the repo's KG nor any real `.env`.
"""
import sys

sys.dont_write_bytecode = True
import pathlib
import tempfile

import duckdb

import _common  # noqa: F401  (sets sys.path)
from toro import mcp_server
from toro.kg import db

tmp = pathlib.Path(tempfile.mkdtemp())
path = tmp / "kg.duckdb"
db.init(path)
mcp_server.KG_DB = path
secret = tmp / "fake.env"
secret.write_text("MT5_PASSWORD=not-a-real-password\n")
written = tmp / "written_by_query.csv"


def attempt(label: str, sql: str) -> None:
    try:
        print("ALLOWED ", label, "->", str(mcp_server.kg_query(sql))[:90])
    except Exception as e:  # noqa: BLE001
        print("BLOCKED ", label, "->", type(e).__name__)


attempt("plain DELETE", "DELETE FROM q_node")
attempt("read an arbitrary local file", f"SELECT content FROM read_text('{secret}')")
attempt("list a directory", f"SELECT file FROM glob('{tmp}/*')")
attempt("second statement writes a file", f"SELECT 1; COPY (SELECT 'x' AS a) TO '{written}'")
print("file created by a 'read-only' query:", written.exists())

print("\nWith the proposed hardening (same connection settings as the patch in the review):")
con = duckdb.connect(str(path), read_only=True)
con.execute("SET enable_external_access = false")
con.execute("SET lock_configuration = true")
for label, sql in (("read file", f"SELECT content FROM read_text('{secret}')"),
                   ("write file", f"COPY (SELECT 1) TO '{tmp}/w2.csv'"),
                   ("re-enable access", "SET enable_external_access = true"),
                   ("ordinary SELECT", "SELECT count(*) FROM q_node")):
    try:
        print("ALLOWED ", label, con.execute(sql).fetchall())
    except Exception as e:  # noqa: BLE001
        print("BLOCKED ", label, "->", type(e).__name__)
print("statement types seen by duckdb.extract_statements('SELECT 1; DELETE FROM q_node'):",
      [s.type.name for s in duckdb.extract_statements("SELECT 1; DELETE FROM q_node")])
