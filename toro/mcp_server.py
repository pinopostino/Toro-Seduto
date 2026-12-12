"""MCP server: lets Claude Code, OpenCode or any MCP client use Toro Seduto as a tool.

Register once (from the repo root):
    claude mcp add toro -- .venv\\Scripts\\python.exe -m toro mcp
Read tools never place orders. The only write tool is `review_node` (human curation of the KG).
"""
import json
from datetime import datetime, timezone

import yaml
from mcp.server.mcpserver import MCPServer

from toro.paths import KG_DB, REPORTS, ROOT

mcp = MCPServer("toro-seduto", instructions="Toro Seduto trading desk: knowledge graph, corpus, environment checks. Read-only except review_node.")
_MAX_ROWS = 200


def _con(read_only: bool = True):
    import duckdb

    if not KG_DB.exists():
        raise RuntimeError("knowledge graph not created: run `toro kg init`")
    return duckdb.connect(str(KG_DB), read_only=read_only)


def _rows(sql: str, params: list | None = None) -> list[dict]:
    con = _con()
    try:
        cur = con.execute(sql, params or [])
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchmany(_MAX_ROWS)]
    finally:
        con.close()


@mcp.tool()
def doctor() -> list[dict]:
    """Environment health check (Python, packages, config, MetaTrader 5 package, Ollama, LLM tiers, KG)."""
    from toro.doctor import run

    return [{"status": s, "check": c, "detail": d} for s, c, d in run(connect_mt5=False)]


@mcp.tool()
def kg_stats() -> dict:
    """Row count per knowledge-graph table."""
    from toro.kg.db import stats

    return stats()


@mcp.tool()
def kg_query(sql: str) -> list[dict]:
    """Run a read-only SQL query (DuckDB) on the knowledge graph. Max 200 rows.
    Tables: q_source, q_chunk, q_node, q_edge, q_citation, q_review, q_benchmark (quant KG);
    source, evidence, entity, relation, event, episode, lesson (market KG)."""
    if not sql.lstrip().lower().startswith(("select", "with", "describe", "show")):
        raise ValueError("only SELECT / WITH / DESCRIBE / SHOW queries are allowed")
    return _rows(sql)


@mcp.tool()
def search_chunks(text: str, limit: int = 10) -> list[dict]:
    """Search the converted books and papers. Words may be split by spaces or line breaks.
    Returns title, section, page and an excerpt around the match."""
    import re

    words = [re.escape(w) for w in text.split() if w]
    if not words:
        return []
    pattern = r"(?i)" + r"[\s\-]+".join(words)
    rows = _rows("SELECT c.chunk_id, s.title, c.section_path, c.page_from, c.text_md "
                 "FROM q_chunk c JOIN q_source s USING (source_id) "
                 "WHERE regexp_matches(c.text_md, ?) LIMIT ?", [pattern, min(limit, 50)])
    rx = re.compile(pattern[4:], re.I)
    for r in rows:
        body = r.pop("text_md")
        m = rx.search(body)
        i = m.start() if m else 0
        r["excerpt"] = " ".join(body[max(0, i - 150): i + 300].split())
    return rows


@mcp.tool()
def get_method(name: str) -> list[dict]:
    """Method/concept card by id, name or alias, with citations (source title + page)."""
    like = f"%{name.lower()}%"
    return _rows(
        "SELECT n.node_id, n.type, n.name, n.tier, n.summary, n.card, "
        "list(struct_pack(source := s.title, page := c.page, quote := c.quote)) AS citations "
        "FROM q_node n LEFT JOIN q_citation c USING (node_id) LEFT JOIN q_chunk k USING (chunk_id) "
        "LEFT JOIN q_source s ON s.source_id = k.source_id "
        "WHERE lower(n.node_id) LIKE ? OR lower(n.name) LIKE ? OR list_contains(list_transform(n.aliases, x -> lower(x)), ?) "
        "GROUP BY ALL LIMIT 20", [like, like, name.lower()])


@mcp.tool()
def review_queue(limit: int = 20) -> list[dict]:
    """Nodes waiting for human review (bronze/silver), most confident first."""
    return _rows("SELECT node_id, type, name, tier, confidence, summary FROM q_node "
                 "WHERE tier <> 'gold' ORDER BY confidence DESC NULLS LAST LIMIT ?", [min(limit, 100)])


@mcp.tool()
def review_node(node_id: str, decision: str, reviewer: str, note: str = "") -> str:
    """Human curation: decision = accept (-> gold) | reject (-> bronze) | edit (keeps tier, logs note).
    Only call this when the human user explicitly approves the decision."""
    if decision not in ("accept", "reject", "edit"):
        raise ValueError("decision must be accept, reject or edit")
    now = datetime.now(timezone.utc)
    con = _con(read_only=False)
    try:
        if not con.execute("SELECT 1 FROM q_node WHERE node_id = ?", [node_id]).fetchone():
            raise ValueError(f"unknown node {node_id}")
        con.execute("INSERT INTO q_review VALUES (?, ?, ?, ?, ?, ?)", [node_id, now, decision, reviewer, note, now])
        if decision != "edit":
            tier = "gold" if decision == "accept" else "bronze"
            con.execute("UPDATE q_node SET tier = ?, verified_by = ?, updated_at = ? WHERE node_id = ?",
                        [tier, reviewer if decision == "accept" else None, now, node_id])
    finally:
        con.close()
    return f"{node_id}: {decision} recorded"


@mcp.tool()
def corpus_manifest() -> list[dict]:
    """Documents of the quant corpus with download/conversion status."""
    docs = yaml.safe_load((ROOT / "kg/corpus_manifest.yaml").read_text(encoding="utf-8"))["documents"]
    out = []
    for d in docs:
        folder = ROOT / "corpus" / d["id"]
        out.append({"id": d["id"], "title": d["title"], "route": d["route"], "status": d["status"],
                    "downloaded": folder.exists() and any(folder.glob("original*")),
                    "converted": (folder / "fast.md").exists() or (folder / "deep.md").exists()})
    return out


@mcp.tool()
def mt5_latest_report() -> dict:
    """Latest read-only MT5 diagnostic report (from `toro mt5 check`)."""
    reports = sorted(REPORTS.glob("mt5_check_*.json"))
    if not reports:
        return {"error": "no report yet: run `toro mt5 check` with MetaTrader 5 open"}
    return json.loads(reports[-1].read_text(encoding="utf-8"))


def serve() -> None:
    mcp.run()  # stdio transport
