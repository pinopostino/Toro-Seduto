"""Interactive HTML view of the Quant KG (vis-network). Opens in any browser, no server."""
import json
from pathlib import Path

import yaml

from toro.paths import DATA, ROOT

COLORS = {"source": "#6b7280", "skill": "#2563eb", "method": "#16a34a", "concept": "#0891b2",
          "phenomenon": "#ca8a04", "claim": "#9333ea", "pitfall": "#dc2626", "assumption": "#64748b",
          "dataset": "#475569"}

TEMPLATE = """<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8"><title>Toro Seduto - Quant Knowledge Graph</title>
<script src="https://unpkg.com/vis-network@9.1.9/standalone/umd/vis-network.min.js"></script>
<style>
 body{margin:0;font-family:system-ui,Segoe UI,Arial,sans-serif;display:flex;height:100vh;color:#111827}
 #net{flex:1;background:#fafafa} #side{width:360px;padding:16px;border-left:1px solid #e5e7eb;overflow:auto}
 h1{font-size:16px;margin:0 0 8px} .legend span{display:inline-block;margin:2px 8px 2px 0;font-size:12px}
 .dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px}
 pre{white-space:pre-wrap;font-size:12px;background:#f3f4f6;padding:8px;border-radius:6px}
 input{width:100%;padding:6px;margin:8px 0;box-sizing:border-box}
</style></head><body>
<div id="net"></div>
<div id="side"><h1>Quant Knowledge Graph</h1>
<div class="legend">__LEGEND__</div>
<p style="font-size:12px">Bordo spesso = gold (verificato da un umano). __STATS__</p>
<input id="q" placeholder="Cerca un nodo..."><div id="info"><p>Clicca un nodo per vedere la scheda.</p></div></div>
<script>
const data = __DATA__;
const nodes = new vis.DataSet(data.nodes), edges = new vis.DataSet(data.edges);
const net = new vis.Network(document.getElementById('net'), {nodes, edges}, {
  physics:{stabilization:{iterations:300}, barnesHut:{gravitationalConstant:-6000, springLength:140}},
  nodes:{shape:'dot', font:{size:13}}, edges:{arrows:{to:{enabled:true, scaleFactor:0.4}}, color:'#cbd5e1', font:{size:9}}});
net.on('click', p => { if(!p.nodes.length) return; const n = nodes.get(p.nodes[0]);
  document.getElementById('info').innerHTML = '<h1>'+n.label+'</h1><p><b>'+n.group+'</b> &middot; '+(n.tier||'')+'</p><pre>'+
  JSON.stringify(n.details, null, 2).replace(/</g,'&lt;')+'</pre>'; });
document.getElementById('q').addEventListener('input', e => { const s = e.target.value.toLowerCase(); if(!s) return;
  const hit = data.nodes.find(n => n.label.toLowerCase().includes(s)); if(hit){ net.selectNodes([hit.id]); net.focus(hit.id,{scale:1.2}); }});
</script></body></html>"""


def build(con, out: Path = DATA / "kg_view.html") -> tuple[Path, int, int]:
    nodes, edges = {}, []

    def add(nid, label, group, tier=None, details=None, size=14):
        if nid not in nodes:
            nodes[nid] = {"id": nid, "label": label[:40], "group": group, "tier": tier, "details": details or {},
                          "color": COLORS.get(group, "#9ca3af"), "size": size,
                          "borderWidth": 4 if tier == "gold" else 1}

    # sources and their chunk counts
    for sid, title, kind, url, n in con.execute(
            "SELECT s.source_id, s.title, s.kind, s.url, count(c.chunk_id) FROM q_source s "
            "LEFT JOIN q_chunk c USING (source_id) GROUP BY ALL").fetchall():
        add(f"src:{sid}", title, "source", details={"id": sid, "kind": kind, "url": url, "chunks": n},
            size=10 + min(n, 400) ** 0.5)
    # skills from the manifest (until skill nodes are extracted)
    for d in yaml.safe_load((ROOT / "kg/corpus_manifest.yaml").read_text(encoding="utf-8"))["documents"]:
        add(f"src:{d['id']}", d["title"], "source", details={"id": d["id"], "status": "not ingested yet"}, size=8)
        for s in d.get("skills", []):
            add(f"skill:{s}", s.replace("_", " "), "skill", size=22)
            edges.append({"from": f"src:{d['id']}", "to": f"skill:{s}", "label": "teaches"})
    # extracted nodes, edges, citations
    for nid, typ, name, tier, summary, card in con.execute(
            "SELECT node_id, type, name, tier, summary, card FROM q_node").fetchall():
        add(nid, name, typ, tier, {"summary": summary, "card": json.loads(card) if card else None}, size=16)
    for src, rel, dst in con.execute("SELECT src, rel, dst FROM q_edge").fetchall():
        edges.append({"from": src, "to": dst, "label": rel})
    for nid, sid in con.execute("SELECT DISTINCT c.node_id, k.source_id FROM q_citation c "
                                "JOIN q_chunk k USING (chunk_id)").fetchall():
        edges.append({"from": nid, "to": f"src:{sid}", "label": "cites", "dashes": True})

    known = set(nodes)
    edges = [e for e in edges if e["from"] in known and e["to"] in known]
    legend = "".join(f'<span><i class="dot" style="background:{c}"></i>{g}</span>' for g, c in COLORS.items())
    stats = f"{len(nodes)} nodi, {len(edges)} relazioni."
    html = (TEMPLATE.replace("__DATA__", json.dumps({"nodes": list(nodes.values()), "edges": edges}, default=str))
            .replace("__LEGEND__", legend).replace("__STATS__", stats))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out, len(nodes), len(edges)
