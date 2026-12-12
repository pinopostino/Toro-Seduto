from datetime import datetime, timezone

import duckdb
import pytest

from toro import mcp_server
from toro.kg import db
from toro.kg.corpus import chunk_markdown


@pytest.fixture
def kg(tmp_path, monkeypatch):
    path = tmp_path / "kg.duckdb"
    db.init(path)
    monkeypatch.setattr(mcp_server, "KG_DB", path)
    con = duckdb.connect(str(path))
    now = datetime.now(timezone.utc)
    con.execute("INSERT INTO q_node (node_id, type, name, tier, confidence, created_at, updated_at) "
                "VALUES ('method:har_rv', 'method', 'HAR-RV', 'silver', 0.8, ?, ?)", [now, now])
    con.close()
    return path


def test_kg_query_is_read_only(kg):
    assert mcp_server.kg_query("SELECT name FROM q_node")[0]["name"] == "HAR-RV"
    with pytest.raises(ValueError):
        mcp_server.kg_query("DELETE FROM q_node")


def test_review_accept_promotes_to_gold(kg):
    assert mcp_server.review_queue()[0]["node_id"] == "method:har_rv"
    mcp_server.review_node("method:har_rv", "accept", reviewer="tester")
    con = duckdb.connect(str(kg), read_only=True)
    tier, who = con.execute("SELECT tier, verified_by FROM q_node").fetchone()
    reviews = con.execute("SELECT count(*) FROM q_review").fetchone()[0]
    con.close()
    assert (tier, who, reviews) == ("gold", "tester", 1)
    assert mcp_server.review_queue() == []


def test_review_rejects_bad_decision(kg):
    with pytest.raises(ValueError):
        mcp_server.review_node("method:har_rv", "approve-all", reviewer="x")


def test_chunks_keep_pages_and_sections():
    md = "<!-- page 1 -->\n# Intro\n" + "a" * 900 + "\n<!-- page 2 -->\n## Volatility\n" + "b" * 900
    chunks = chunk_markdown(md, target=1000)
    assert chunks[0]["section"] == "Intro" and chunks[0]["page_from"] == 1
    assert chunks[-1]["section"] == "Volatility" and chunks[-1]["page_to"] == 2
