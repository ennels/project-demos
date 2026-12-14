import os
from pathlib import Path
from pypdf import PdfReader
import ollama
import db


CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "750"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))

SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md"}


if __name__ == "__main__":
    db.setup_db()
    db.clear_table()
    for path in (Path(__file__).parent / "ingest_docs").glob("*.pdf"):
        reader = PdfReader(path)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        words = text.split()
        size, overlap = CHUNK_SIZE, CHUNK_OVERLAP
        chunks = [" ".join(words[i:i + size]) for i in range(0, len(words), size - overlap)]
        if not chunks:
            print(f"File '{path}' skipped, no chunks produced.")
            continue
        response = ollama.embed(
            model=db.EMBED_MODEL,
            input=["search_document: " + chunk for chunk in chunks]
        )
        db.insert_chunks(path.name, chunks, response.embeddings)
        print(f"'{path}' embedded, {len(chunks)} chunks produced.")
    print("Done!")

