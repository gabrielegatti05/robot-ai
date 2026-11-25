import sys
import asyncio
from pathlib import Path
from mcp import Client, StdioServerParameters
from contextlib import asynccontextmanager

server_params = StdioServerParameters(
    command=sys.executable,
    args=["-m", "mcp_robottino.server_mcp"],
    cwd=str(Path(__file__).resolve().parent.parent),
)

@asynccontextmanager
async def connetti(): 
    async with Client(server_params) as client:
        result = await client.list_tools()
        ollama_tools = []

        for tool in result.tools:
            ollama_tools.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_schema,
                },
            })
            
        yield ollama_tools, client

async def main() -> None:
    async with connetti() as (ollama_tools, client):
        print(ollama_tools)

if __name__ == "__main__":
    asyncio.run(main())