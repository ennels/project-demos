import asyncio
import sys
from pathlib import Path
import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
# this is stuff the Midterm Review slides use

MAX_ITERATIONS = 6


SYSTEM_PROMPT = """You are a research assistant with one tool,
semantic_search, which searches a private document collection.


    Given a user's question:
        1. Call semantic_search with a well-formed query.
        2. Judge for yourself whether it actually answers the question --being topically related is not enough.
        3. If the results are related but don't quite answer it, search again with a refined query.
        4. If it's a good match, answer using only what came back, and name the source file(s).
        5. If semantic_search returns an error, tell the user the documents couldn't be searched. Do not answer from your own knowledge.
        6. If nothing relevant came back, say so. Never invent an answer."""


def mcp_tools_to_ollama(mcp_tools):
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": t.inputSchema,
            },
        }
        for t in mcp_tools
    ]


async def main():
    '''Stdio stuff'''
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).parent / "semantic_search_server.py")]
        )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = mcp_tools_to_ollama((await session.list_tools()).tools)
            question = input("Question: ")
            messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": question}]
            for _ in range(MAX_ITERATIONS):
                response = ollama.chat(model="qwen2.5", messages=messages,
                                       tools=tools, options={"num_ctx": 8192})
                msg = response.message
                messages.append({"role": "assistant", "content": msg.content or "",
                                "tool_calls": msg.tool_calls})

                if not msg.tool_calls:
                    print(msg.content)
                    return

                for call in msg.tool_calls:
                    print("Searching:", call.function.arguments)
                    result = await session.call_tool(
                        call.function.name, dict(call.function.arguments)
                    )
                    text = "\n".join(c.text for c in result.content)
                    messages.append({"role": "tool", "tool_name": call.function.name,
                                    "content": text})
            print(f"Couldn't find an answer within {MAX_ITERATIONS} steps.")


if __name__ == "__main__":
    asyncio.run(main())
