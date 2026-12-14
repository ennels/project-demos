import ollama
import db
from mcp.server.fastmcp import FastMCP


mcp = FastMCP("semantic-search")


@mcp.tool()
def semantic_search(query: str, k: int = 3) -> list[dict]:
    """Search the document collection for relevant chunks.
        
        Args:
            query: The natural-language question to search for.
            k: Maximum number of chunks to return.
"""
    response = ollama.embed(
                model=db.EMBED_MODEL,
                input=["search_query: " + query]
                )
    query_vec = response.embeddings[0]
    return db.search_chunks(query_vec, k)


if __name__ == "__main__":
    mcp.run(transport="stdio")
