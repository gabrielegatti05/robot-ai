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
async def move(state: bool, sx: int = 20, dx: int = 20) -> str:
    """Move the robot forward when state is True, or stop it when state is False.

    When state is True, provide wheel speeds for both the right wheel and the left wheel.
    Default values are used if wheel speeds are omitted, in case you want to stop the bot the wheel speed can be omitted.
    """

    if state: 
        risposta = await bk.forward(dx, sx)
    else: 
        risposta = await bk.stop()

    if isinstance(risposta, dict):
        return risposta["message"]

    corpo = json.loads(risposta.body)
    raise RuntimeError(corpo["message"])

@mcp.tool()
async def rotate() -> str:
    """Let the robot rotate."""

    risposta = await bk.rotate()

    if isinstance(risposta, dict):
        if not risposta["ok"]:
            raise RuntimeError(risposta["message"])
        return risposta["message"]
    
    corpo = json.loads(risposta.body)
    raise RuntimeError(corpo["message"])

@mcp.tool()
def current_datetime() -> str: 
    """Todays date and time"""

    return datetime.now().isoformat()


if __name__ == "__main__":
    mcp.run()