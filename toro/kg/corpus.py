"""Quant corpus pipeline: fetch -> convert (fast | deep) -> ingest into q_source / q_chunk.

Files go to corpus/<ID>/ (git-ignored, never redistributed). Downloads are untrusted data:
they are only parsed, never executed.

Speed: the FAST pass (pypdfium2 text layer, stdlib HTML parser) converts a 800-page book in
seconds so everything is searchable at once; the DEEP pass (Docling: layout, tables, optional
formulas) runs afterwards, in parallel, resumable, only where it adds value.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

import truststore
import yaml

from toro.paths import ROOT

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
truststore.inject_into_ssl()  # verify TLS with the OS store (handles incomplete server chains)

CORPUS = ROOT / "corpus"
MANIFEST = ROOT / "kg" / "corpus_manifest.yaml"
UA = {"User-Agent": "ToroSeduto-research/0.1 (non-commercial knowledge base)"}
PAGE = "<!-- page {n} -->"


# ---------------------------------------------------------------- manifest / io
def load_manifest() -> list[dict]:
    return yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))["documents"]


def _get(url: str, timeout: float = 60) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers.get("Content-Type", "")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)


def _links(page_url: str, body: bytes) -> list[str]:
    p = _Links()
    p.feed(body.decode("utf-8", "replace"))
    out = []
    for href in p.links:
        full = urllib.parse.urljoin(page_url, href.split("#")[0])
        if full and full not in out:
            out.append(full)
    return out


# ---------------------------------------------------------------- fetch
def _arxiv_id(url: str) -> str:
    return url.rstrip("/").split("/abs/")[-1]


def _save(folder: Path, name: str, data: bytes) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(data)
    return path


def fetch_doc(doc: dict, force: bool = False) -> str:
    folder = CORPUS / doc["id"]
    if not force and folder.exists() and any(folder.glob("original*")):
        return "already downloaded"
    route = doc["route"]
    if route == "manual":
        inbox = CORPUS / "inbox" / f"{doc['id']}.pdf"
        if inbox.exists():
            _save(folder, "original.pdf", inbox.read_bytes())
            return "copied from corpus/inbox"
        return f"MANUAL: download from {doc['url']} and save as corpus/inbox/{doc['id']}.pdf"
    if route == "arxiv_html":
        aid = _arxiv_id(doc["url"])
        data, _ = _get(f"https://arxiv.org/pdf/{aid}")
        _check_pdf(data, doc["id"])
        _save(folder, "original.pdf", data)
        try:  # LaTeX source: exact formulas, used by the deep pass later
            src, _ = _get(f"https://arxiv.org/e-print/{aid}")
            _save(folder, "source.tar", src)
        except OSError:
            pass
        time.sleep(3)  # arXiv asks automated clients to be gentle
        return "pdf + latex source"
    if route == "html":
        return _crawl_html(doc, folder)
    if route == "pdf":
        if doc.get("pdf_url"):
            data, _ = _get(doc["pdf_url"], timeout=180)
            _check_pdf(data, doc["id"])
            _save(folder, "original.pdf", data)
            return "pdf"
        body, ctype = _get(doc["url"])
        if body[:4] == b"%PDF":
            _save(folder, "original.pdf", body)
            return "pdf"
        pdfs = [u for u in _links(doc["url"], body) if u.lower().split("?")[0].endswith(".pdf")]
        if doc.get("kind") == "course":
            return _fetch_many(doc, folder, pdfs)
        hint = doc.get("pdf_hint", "").lower()
        pick = next((u for u in pdfs if hint and hint in u.lower()), pdfs[0] if pdfs else None)
        if not pick:
            return "NO PDF LINK FOUND on landing page: add pdf_url to the manifest"
        data, _ = _get(pick, timeout=180)
        _check_pdf(data, doc["id"])
        _save(folder, "original.pdf", data)
        return f"pdf ({pick})"
    return f"unknown route {route}"


def _check_pdf(data: bytes, doc_id: str) -> None:
    if data[:4] != b"%PDF":
        raise ValueError(f"{doc_id}: response is not a PDF")


def _fetch_many(doc: dict, folder: Path, first_pdfs: list[str]) -> str:
    """Course pages (e.g. MIT OCW): PDFs on the landing page and on its notes/resources subpages."""
    base = doc["url"].rstrip("/") + "/"
    pdfs = list(first_pdfs)
    for sub in ("pages/lecture-notes/", "pages/readings/", "resources/"):
        try:
            body, _ = _get(base + sub)
            pdfs += [u for u in _links(base + sub, body) if u.lower().split("?")[0].endswith(".pdf")]
            for res in [u for u in _links(base + sub, body) if u.startswith(base + "resources/")][:80]:
                b, _ = _get(res)
                pdfs += [u for u in _links(res, b) if u.lower().split("?")[0].endswith(".pdf")]
                time.sleep(0.3)
        except OSError:
            continue
    pdfs = list(dict.fromkeys(pdfs))[: doc.get("max_files", 40)]
    n = 0
    for i, u in enumerate(pdfs):
        try:
            data, _ = _get(u, timeout=120)
            if data[:4] == b"%PDF":
                _save(folder, f"original_{i:03d}.pdf", data)
                n += 1
        except OSError:
            continue
        time.sleep(0.3)
    return f"{n} course PDFs" if n else "NO PDFs found on the course pages"


def _crawl_html(doc: dict, folder: Path) -> str:
    start = doc["url"]
    prefix = doc.get("crawl_prefix", start.rsplit("/", 1)[0] + "/")
    queue, seen, n = [start], set(), 0
    while queue and n < doc.get("max_pages", 400):
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            body, ctype = _get(url)
        except OSError:
            continue
        if "html" not in ctype:
            continue
        _save(folder, f"original_{n:04d}.html", body)
        n += 1
        for link in _links(url, body):
            if link.startswith(prefix) and link.endswith((".html", "/")) and link not in seen:
                queue.append(link)
        time.sleep(0.5)
    return f"{n} html pages"


# ---------------------------------------------------------------- convert (fast)
class _Text(HTMLParser):
    SKIP = {"script", "style", "nav", "header", "footer"}
    HEAD = {"h1": "#", "h2": "##", "h3": "###", "h4": "####"}

    def __init__(self):
        super().__init__()
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.HEAD:
            self.out.append(f"\n\n{self.HEAD[tag]} ")
        elif tag in ("p", "li", "br", "tr", "div"):
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag in self.HEAD:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def _html_to_md(body: bytes) -> str:
    p = _Text()
    p.feed(body.decode("utf-8", "replace"))
    text = html.unescape("".join(p.out))
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def _pdf_to_md(path: Path) -> tuple[str, int]:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(path))
    parts = []
    for i in range(len(pdf)):
        page = pdf[i]
        tp = page.get_textpage()
        parts.append(PAGE.format(n=i + 1) + "\n" + tp.get_text_range())
        tp.close()
        page.close()
    n = len(pdf)
    pdf.close()
    return "\n\n".join(parts), n


def quality(md: str, pages: int) -> dict:
    chars = len(md)
    bad = md.count("�") + md.count("(cid:") * 5
    return {"pages": pages, "chars": chars, "chars_per_page": round(chars / max(pages, 1)),
            "garbled_ratio": round(bad / max(chars, 1), 5),
            "needs_ocr": pages > 0 and chars / pages < 200}


def convert_fast(doc_id: str) -> dict:
    folder = CORPUS / doc_id
    files = sorted(folder.glob("original*"))
    if not files:
        return {"id": doc_id, "status": "not downloaded"}
    parts, pages = [], 0
    for f in files:
        if f.suffix == ".pdf":
            md, n = _pdf_to_md(f)
            pages += n
            parts.append(f"<!-- file {f.name} -->\n{md}")
        elif f.suffix == ".html":
            pages += 1
            parts.append(PAGE.format(n=pages) + "\n" + _html_to_md(f.read_bytes()))
    md = "\n\n".join(parts)
    (folder / "fast.md").write_text(md, encoding="utf-8")
    q = quality(md, pages)
    (folder / "quality.json").write_text(json.dumps({"fast": q}, indent=2), encoding="utf-8")
    return {"id": doc_id, "status": "ok", **q}


# ---------------------------------------------------------------- convert (deep, docling)
def _deep_one(doc_id: str, formulas: bool) -> dict:
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    folder = CORPUS / doc_id
    pdfs = sorted(folder.glob("original*.pdf"))
    if not pdfs:
        return {"id": doc_id, "status": "no pdf (deep pass is for PDFs)"}
    opts = PdfPipelineOptions()
    opts.do_ocr = bool((json.loads((folder / "quality.json").read_text()).get("fast") or {}).get("needs_ocr")) \
        if (folder / "quality.json").exists() else False
    opts.do_table_structure = True
    opts.do_formula_enrichment = formulas
    conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
    start, parts = time.perf_counter(), []
    for f in pdfs:
        doc = conv.convert(str(f)).document
        try:
            md = doc.export_to_markdown(page_break_placeholder="<!-- pagebreak -->")
        except TypeError:
            md = doc.export_to_markdown()
        pages = md.split("<!-- pagebreak -->")
        parts.append("\n\n".join(PAGE.format(n=i + 1) + "\n" + p for i, p in enumerate(pages)))
    (folder / "deep.md").write_text("\n\n".join(parts), encoding="utf-8")
    return {"id": doc_id, "status": "ok", "seconds": round(time.perf_counter() - start), "ocr": opts.do_ocr}


def convert_deep(doc_ids: list[str], workers: int = 2, formulas: bool = False, force: bool = False):
    todo = [d for d in doc_ids if force or not (CORPUS / d / "deep.md").exists()]
    if workers <= 1:
        for d in todo:
            yield _deep_one(d, formulas)
        return
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(_deep_one, d, formulas): d for d in todo}
        for fut in as_completed(futures):
            try:
                yield fut.result()
            except Exception as e:  # one bad PDF must not stop the batch
                yield {"id": futures[fut], "status": f"error: {e.__class__.__name__}: {str(e)[:120]}"}


# ---------------------------------------------------------------- ingest
_HEADING = re.compile(r"^(#{1,4})\s+(.+)$")
_PAGE_RE = re.compile(r"<!-- page (\d+) -->")


def chunk_markdown(md: str, target: int = 1500) -> list[dict]:
    chunks, buf, page, start_page, section = [], [], 1, 1, None
    size = 0

    def flush():
        nonlocal buf, size, start_page
        text = "\n".join(buf).strip()
        if len(text) > 80:
            chunks.append({"text": text, "page_from": start_page, "page_to": page, "section": section})
        buf, size, start_page = [], 0, page

    for line in md.splitlines():
        m = _PAGE_RE.search(line)
        if m:
            page = int(m.group(1))
            if not buf:
                start_page = page
            continue
        h = _HEADING.match(line)
        if h:
            flush()
            section = h.group(2).strip()[:200]
        buf.append(line)
        size += len(line)
        if size >= target:
            flush()
    flush()
    return chunks


def ingest(doc: dict, con) -> dict:
    folder = CORPUS / doc["id"]
    md_path = folder / "deep.md" if (folder / "deep.md").exists() else folder / "fast.md"
    if not md_path.exists():
        return {"id": doc["id"], "status": "not converted"}
    md = md_path.read_text(encoding="utf-8")
    originals = sorted(folder.glob("original*"))
    digest = hashlib.sha256("".join(sha256(f) for f in originals).encode()).hexdigest()
    q = json.loads((folder / "quality.json").read_text()) if (folder / "quality.json").exists() else {}
    now = datetime.now(timezone.utc)
    con.execute("DELETE FROM q_source WHERE source_id = ? AND NOT EXISTS "
                "(SELECT 1 FROM q_chunk WHERE source_id = ?)", [doc["id"], doc["id"]])
    cited = con.execute("SELECT count(*) FROM q_citation c JOIN q_chunk k USING (chunk_id) WHERE k.source_id = ?",
                        [doc["id"]]).fetchone()[0]
    if cited:
        return {"id": doc["id"], "status": "skipped: chunks already cited by KG nodes"}
    con.execute("DELETE FROM q_chunk WHERE source_id = ?", [doc["id"]])
    con.execute("DELETE FROM q_source WHERE source_id = ?", [doc["id"]])
    con.execute("INSERT INTO q_source (source_id, title, authors, year, kind, url, license, sha256, route, converted_at, quality) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [doc["id"], doc["title"], doc.get("authors"), doc.get("year"), doc.get("kind"), doc["url"],
                 doc.get("license"), digest, f"{doc['route']}:{md_path.stem}", now, json.dumps(q)])
    rows = [(f"{doc['id']}:{i:05d}", doc["id"], c["section"], "text", c["page_from"], c["page_to"], c["text"])
            for i, c in enumerate(chunk_markdown(md))]
    if rows:
        con.executemany("INSERT INTO q_chunk (chunk_id, source_id, section_path, kind, page_from, page_to, text_md) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    return {"id": doc["id"], "status": "ok", "chunks": len(rows), "from": md_path.name}
