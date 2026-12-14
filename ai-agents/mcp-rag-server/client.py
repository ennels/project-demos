'''AICC 230 - MCP RAG Client - Elijah Walker'''
# PDFs are downloaded into memory instead of to the disk. The RAG
# database (rag_db/) stores the extracted text chunks, embeddings, and
# metadata (URL, title, page), which is what the retrieval uses.

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import requests
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


SERVER_SCRIPT = str(Path(__file__).parent / "server.py")
REQUIRED_TOOLS = {"web_search", "ingest_pdf", "query_rag"}

OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "gpt-oss:20b"

TARGET_PDFS = 3
SEARCH_RESULTS = 6  # just in case
TOP_K = 5  # chunks


def parse_tool_result(result, tool_name: str) -> list:
    """
    Normalize a CallToolResult into a list of Python objects.
    A tool returning a list comes back as ONE TextContent block per item;
    a tool returning a dict comes back as one block. Handle both.
    """
    if result.is_error:
        text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
        raise RuntimeError(f"{tool_name} returned an error: {text}")

    items: list = []
    for block in result.content:
        text = getattr(block, "text", None)
        if not text or not text.strip():
            continue
        parsed = json.loads(text)
        if isinstance(parsed, list):
            items.extend(parsed)
        else:
            items.append(parsed)
    return items


async def call(session: ClientSession, name: str, args: dict) -> list:
    result = await session.call_tool(name, arguments=args)
    return parse_tool_result(result, name)


async def retrieve(query: str) -> list[dict]:
    """Steps 2-4a: PDF search -> ingest top 3 -> query the RAG db."""
    server_params = StdioServerParameters(command=sys.executable, args=[SERVER_SCRIPT])

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()

            tools = await session.list_tools()
            missing = REQUIRED_TOOLS - {t.name for t in tools.tools}
            if missing:
                raise RuntimeError(f"Server is missing tools: {missing}")

            # Step 2: PDF-only web search (filtering happens server-side)
            results = await call(session, "web_search",
                                 {"topic": query, "max_results": SEARCH_RESULTS,
                                  "pdf_only": True})
            print(f"\n{len(results)} search results for: {query}")

            # Step 3: ingest until we have 3 usable PDFs. Non-PDFs, 403s, and
            # scanned PDFs come back 'skipped'/'failed' and we move on.
            # 'exists' counts -- it's already in the db, which is the point.
            print("\nIngesting:")
            usable = 0
            for r in results:
                if usable >= TARGET_PDFS:
                    break
                status = (await call(session, "ingest_pdf",
                                     {"url": r["url"], "title": r.get("title", "")}))[0]
                extra = status.get("reason") or (f"{status['chunks']} chunks"
                                                 if "chunks" in status else "")
                print(f"  [{status['status']:>7}] {r['url']} {extra}")
                if status["status"] in ("added", "exists"):
                    usable += 1

            if usable < TARGET_PDFS:
                print(f"  (only {usable} usable PDFs found; answering from what's in the db)")

            # Retrieve chunks
            return await call(session, "query_rag", {"query": query, "k": TOP_K})


def build_prompt(query: str, chunks: list[dict]) -> str:
    """Step 4b: format retrieved chunks into a grounded prompt."""
    context = "\n\n".join(
        f"[{i}] ({c['title'] or c['url']}, p.{c['page']})\n{c['text']}"
        for i, c in enumerate(chunks, 1)
    )
    return (
        "Answer the question using ONLY the context below. "
        "Cite sources by their [number]. If the context doesn't contain "
        "the answer, say so instead of guessing.\n\n"
        f"Context:\n{context}\n\nQuestion: {query}"
    )


def ask_llm(prompt: str) -> str:
    """Step 4c: send the prompt to the local LLM (Ollama)."""
    try:
        r = requests.post(
            OLLAMA_URL,
            json={"model": OLLAMA_MODEL,
                  "messages": [{"role": "user", "content": prompt}],
                  "stream": False},
            timeout=300,
        )
        r.raise_for_status()
    except requests.ConnectionError:
        raise SystemExit(f"Can't reach Ollama at {OLLAMA_URL} -- is `ollama serve` running?")
    except requests.HTTPError as exc:
        raise SystemExit(f"Ollama error ({exc}). Is '{OLLAMA_MODEL}' pulled? Try `ollama list`.")
    return r.json()["message"]["content"]


def main() -> None:
    query =" ".join(sys.argv[1:]) or input("Enter search query:\t")  # Step 1
    chunks = asyncio.run(retrieve(query))

    if not chunks:
        print("\nNothing in the RAG database to answer from.")
        return

    answer = ask_llm(build_prompt(query, chunks))

    print("\n" + "=" * 60 + f"\n{answer}\n" + "=" * 60)
    print("\nSources:")
    for i, c in enumerate(chunks, 1):
        print(f"  [{i}] {c['title'] or c['url']} (p.{c['page']}) - {c['url']}")


if __name__ == "__main__":
    main()
