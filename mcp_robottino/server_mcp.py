from mcp.server import MCPServer
from datetime import datetime
import backend as bk
import json

mcp = MCPServer("Commands")


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b

@mcp.tool()
async def move(state: bool) -> str:
    """Move forward if state is True; stop if state is False."""

    if state: 
        risposta = await bk.forward()
    else: 
        risposta = await bk.stop()

    if isinstance(risposta, dict):
        return risposta["message"]

    corpo = json.loads(risposta.body)
    raise RuntimeError(corpo["message"])


@mcp.tool()
def current_datetime() -> str: 
    """Todays date and time"""

    return datetime.now().isoformat()


if __name__ == "__main__":
    mcp.run()