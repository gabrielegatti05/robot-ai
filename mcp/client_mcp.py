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
        result = await client.list_tools()

if __name__ == "__main__":
    asyncio.run(main())