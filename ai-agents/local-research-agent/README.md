# Local Research Agent

AICC 230 · Artificial Intelligence and Cloud Computing · Fall 2026 (course final)

A command-line agent that answers questions about a private set of PDFs. The language model, the embeddings, and the database all run on my own machine. Nothing is sent to a cloud API.

## How it works

1. **Ingest** — `ingest.py` reads each PDF in `ingest_docs/` and splits the text into 750-word chunks with a 100-word overlap. Ollama embeds each chunk with `nomic-embed-text`.
2. **Store** — `db.py` saves each chunk, its file name, and its vector in MariaDB. The vector column is `VECTOR(768)` with a cosine vector index.
3. **Search tool** — `semantic_search_server.py` is an MCP server with one tool, `semantic_search(query, k)`. It embeds the question with the same model and returns the `k` nearest chunks.
4. **Agent loop** — `agent.py` starts that server over stdio and passes the tool to `qwen2.5`. The model decides when to search and can search again with a better query.

The system prompt gives the model these rules:

- Judge if the results answer the question. A related topic is not enough.
- Answer only from the results, and name the source files.
- If the search fails or nothing relevant comes back, say so. Do not answer from memory.

The loop stops after 6 rounds, so a stuck model cannot run forever.

## Design notes

- `nomic-embed-text` expects a task prefix. Chunks get `search_document: ` and questions get `search_query: `.
- The `VECTOR(768)` size must match the embedding model. A model with a different output size breaks the search.
- Vectors go to MariaDB as float32 bytes. `VEC_DISTANCE_COSINE` ranks the chunks.
- `ingest.py` clears the table first. Each run rebuilds the store from the PDFs that are in the folder.

## Problems I hit

- The model name `nomic-embed-text-v2` kept giving errors. `nomic-embed-text` works.
- The first embedding models I tried output 1024 numbers, not 768. They did not fit the column.
- PyMySQL crashed on my Mac. The `binary_prefix=True` line in `db.py` is there because of that.
- Some PDFs gave messy text, and that made poor chunks.

## Run

You need Python, [Ollama](https://ollama.com), and MariaDB 11.7 or newer, which has the `VECTOR` type.

```
pip install -r requirements.txt
ollama pull qwen2.5
ollama pull nomic-embed-text
cp .env.example .env
```

Put your MariaDB user and password in `.env`. Put your PDFs in `ingest_docs/`. The papers I used are listed in [`ingest_docs/README.md`](ingest_docs/README.md).

```
python ingest.py
python agent.py
```

`ingest.py` creates the database and the table, then embeds every PDF. `agent.py` asks for one question and starts the MCP server by itself.

With uv: `uv run ingest.py`, then `uv run agent.py`.

## Stack

Python, Ollama (`qwen2.5`, `nomic-embed-text`), MCP Python SDK, MariaDB vector search, PyMySQL, pypdf
