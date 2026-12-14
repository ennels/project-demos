'''AICC 230 - MCP RAG Server - Elijah Walker'''

from __future__ import annotations

import hashlib
import io
import logging
import sys
from pathlib import Path
from typing import Any

import chromadb
import requests
from ddgs import DDGS
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pypdf import PdfReader

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger("web-search-mcp")

mcp = MCPServer("web-search-rag")

DEFAULT_MAX_RESULTS = 5
HARD_MAX_RESULTS = 10

DB_DIR = str(Path(__file__).parent / "rag_db")
_chroma = chromadb.PersistentClient(path=DB_DIR)
collection = _chroma.get_or_create_collection("pdfs")


def _search(topic: str, max_results: int) -> list[dict[str, str]]:
    """Run a DuckDuckGo text search and normalize the results."""
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("topic must not be empty")

    max_results = max(1, min(max_results, HARD_MAX_RESULTS))

    logger.info("Searching for %r (max_results=%d)", topic, max_results)

    results: list[dict[str, str]] = []
    with DDGS() as ddgs:
        for hit in ddgs.text(topic, max_results=max_results):
            results.append(
                {
                    "title": hit.get("title", "").strip(),
                    "url": hit.get("href", "").strip(),
                    "snippet": hit.get("body", "").strip(),
                }
            )

    if not results:
        logger.warning("No results found for %r", topic)

    return results


_UA = {"User-Agent": "Mozilla/5.0"}


def _looks_like_pdf(url: str) -> bool:
    """Cheap check first (extension), then a HEAD request for Content-Type."""
    if url.lower().split("?")[0].endswith(".pdf"):
        return True
    try:
        h = requests.head(url, allow_redirects=True, timeout=8, headers=_UA)
        return "pdf" in h.headers.get("Content-Type", "").lower()
    except requests.RequestException:
        return False


def _search_pdfs(topic: str, max_results: int) -> list[dict[str, str]]:
    """
    PDF-only search. The ddgs 'auto' backend rotates engines and doesn't
    reliably honor `filetype:pdf`, so run two phrasings, pool the results,
    and filter to URLs that are actually PDFs.
    """
    pooled: dict[str, dict[str, str]] = {}
    for q in (f"{topic} filetype:pdf", f"{topic} pdf"):
        try:
            for r in _search(q, HARD_MAX_RESULTS):
                pooled.setdefault(r["url"], r)
        except Exception as exc:
            logger.warning("Search %r failed: %s", q, exc)

    pdfs = [r for r in pooled.values() if _looks_like_pdf(r["url"])]
    logger.info("%d of %d pooled results are PDFs", len(pdfs), len(pooled))
    return pdfs[:max_results]


@mcp.tool()
def web_search(topic: str, max_results: int = DEFAULT_MAX_RESULTS,
               pdf_only: bool = False) -> list[dict[str, Any]]:
    """Search the web (DuckDuckGo). With pdf_only=True, return only PDF links."""
    try:
        if pdf_only:
            return _search_pdfs(topic, max_results)
        return _search(topic, max_results)
    except Exception as exc:
        logger.exception("Web search failed")
        raise ToolError(f"Web search failed: {exc}") from exc


# ---------------------------------------------------------------- RAG

def _doc_id(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def _chunk(text: str, size: int = 1000, overlap: int = 200) -> list[str]:
    """Fixed-size character chunks; overlap keeps ideas from being cut blind."""
    chunks, start = [], 0
    while start < len(text):
        chunks.append(text[start:start + size])
        start += size - overlap
    return chunks


def _ingest(url: str, title: str = "") -> dict[str, Any]:
    doc_id = _doc_id(url)

    if collection.get(where={"doc_id": doc_id}, limit=1)["ids"]:
        return {"url": url, "status": "exists"}

    try:
        r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
    except requests.RequestException as exc:
        return {"url": url, "status": "failed", "reason": str(exc)}

    # Script to avoid HTML landing pages / paywalls posing as PDFs:
    if b"%PDF" not in r.content[:1024]:
        return {"url": url, "status": "skipped", "reason": "not a PDF"}

    try:
        reader = PdfReader(io.BytesIO(r.content))
        pages = [(p.extract_text() or "").strip() for p in reader.pages]
    except Exception as exc:
        return {"url": url, "status": "failed", "reason": f"unreadable PDF: {exc}"}

    ids, docs, metas = [], [], []
    for page_num, text in enumerate(pages, 1):
        for j, chunk in enumerate(_chunk(text)):
            ids.append(f"{doc_id}-p{page_num}-c{j}")
            docs.append(chunk)
            metas.append({"doc_id": doc_id, "url": url,
                          "title": title or "", "page": page_num})

    if not docs:
        return {"url": url, "status": "skipped",
                "reason": "no extractable text (likely scanned)"}

    # Chroma caps batch size (~5k), so add in slices for big PDFs.
    for i in range(0, len(ids), 1000):
        collection.add(ids=ids[i:i + 1000],
                       documents=docs[i:i + 1000],
                       metadatas=metas[i:i + 1000])

    logger.info("Ingested %s (%d chunks)", url, len(docs))
    return {"url": url, "status": "added", "chunks": len(docs)}


@mcp.tool()
def ingest_pdf(url: str, title: str = "") -> dict[str, Any]:
    """Download a PDF and add it to the RAG database if it isn't already there.
    Returns a status (added/exists/skipped/failed) instead of raising, so one
    bad link doesn't kill the whole pipeline."""
    return _ingest(url, title)


def _query(query: str, k: int) -> list[dict[str, Any]]:
    count = collection.count()
    if count == 0:
        return []
    res = collection.query(query_texts=[query], n_results=min(k, count))
    return [
        {"text": doc, "url": meta["url"], "title": meta["title"],
         "page": meta["page"], "distance": dist}
        for doc, meta, dist in zip(res["documents"][0],
                                   res["metadatas"][0],
                                   res["distances"][0])
    ]


@mcp.tool()
def query_rag(query: str, k: int = 5) -> list[dict[str, Any]]:
    """Return the k chunks from the RAG database most relevant to the query."""
    try:
        return _query(query, k)
    except Exception as exc:
        logger.exception("RAG query failed")
        raise ToolError(f"RAG query failed: {exc}") from exc


def _selftest(query: str) -> None:
    """Run search -> ingest -> query directly (no MCP protocol involved)."""
    results = _search_pdfs(query, DEFAULT_MAX_RESULTS)
    print(f"\nTop {len(results)} results for: {query}\n")
    for i, r in enumerate(results, 1):
        print(f"{i}. {r['title']}\n   {r['url']}")
        print(f"   -> {_ingest(r['url'], r['title'])}\n")
    for c in _query(query, 3):
        print(f"[{c['distance']:.3f}] {c['title']} p.{c['page']}: {c['text'][:120]!r}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        query = " ".join(sys.argv[2:]) or "latest news in artificial intelligence"
        _selftest(query)
    else:
        mcp.run(transport="stdio")
