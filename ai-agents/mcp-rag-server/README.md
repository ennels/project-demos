# MCP RAG Server

AICC 230 · Artificial Intelligence and Cloud Computing · Fall 2026

An MCP server that finds PDFs on the web, stores their text in a vector database, and returns the passages that match a question. A client script then asks a local model to answer from those passages only, with citations.

## Tools

| Tool | What it does |
|---|---|
| `web_search(topic, max_results, pdf_only)` | Searches DuckDuckGo through `ddgs`. With `pdf_only=True` it runs two phrasings of the query, pools the results, and keeps only the links that are PDFs. |
| `ingest_pdf(url, title)` | Downloads one PDF into memory, extracts the text page by page, and splits it into 1,000-character chunks with a 200-character overlap. Adds the chunks to ChromaDB with the URL, title, and page number. |
| `query_rag(query, k)` | Returns the `k` chunks closest to the query. Each one has its text, URL, title, page, and distance. |

`ingest_pdf` returns a status and does not raise an error, so one bad link does not stop the run:

- `added` — new PDF, with the number of chunks
- `exists` — this URL is already in the database
- `skipped` — the file is not a PDF, or it has no text (for example a scan)
- `failed` — the download failed or the PDF could not be read

## What the client does

`client.py` starts `server.py` over stdio and checks that the three tools are there. Then:

1. It runs a PDF-only search for the question.
2. It ingests results until 3 PDFs are usable.
3. It gets the 5 closest chunks from `query_rag`.
4. It builds a prompt that tells the model to use only those chunks, to cite them by number, and to say so if they do not hold the answer.
5. It sends the prompt to a local model through Ollama (`gpt-oss:20b`) and prints the answer and the sources.

## Example run

Question: "central park summer event calendar". The search pooled 18 results and 10 were PDFs. The client ingested three guides (18, 53, and 20 chunks). The model built an event table with a source number on each row.

![Terminal output](terminal.jpg)

## Starting point

The lab before this one gave us a small web-search MCP server from the instructor, with one `web_search` tool and a sample client. This lab adds the PDF-only search, `ingest_pdf`, `query_rag`, the ChromaDB store, and the RAG steps in the client.

## Run

You need Python and [Ollama](https://ollama.com).

```
pip install -r requirements.txt
ollama pull gpt-oss:20b
python client.py "your question"
```

To use a different model, change `OLLAMA_MODEL` in `client.py`. With uv: `uv run client.py "your question"`.

To test the server without MCP and without the language model:

```
python server.py --selftest "your topic"
```

This runs the search, ingests the PDFs, and prints the three closest chunks.

## Notes

- The database folder `rag_db/` is made next to the scripts on the first run. It is not stored in the repo.
- ChromaDB embeds the chunks with its default embedding model.
- The code uses version 2 of the MCP Python SDK, where the server class is `MCPServer`.
- DuckDuckGo sometimes limits requests or returns few PDFs. The client then answers from what is in the database.

## Stack

Python, MCP Python SDK, ChromaDB, ddgs, pypdf, requests, Ollama
