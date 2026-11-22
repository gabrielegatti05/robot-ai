import sys
import asyncio
from pathlib import Path
from mcp import Client, StdioServerParameters

server_params = StdioServerParameters(
    command=sys.executable,
    args=[str(Path(__file__).resolve().with_name("server_mcp.py"))],
)

async def main() -> None:
    async with Client(server_params) as client:
        result = await client.call_tool("add", {"a": 1, "b": 2})
        print(result.structured_content)  # {'result': 3}

if __name__ == "__main__":
    asyncio.run(main())