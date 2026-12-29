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
async def move(state: bool, dist: int = 0) -> str:
    """Move the robot forward when state is True, or stop it when state is False.

    When state is True, provide distance for the robot to move.
    In case you want to stop the bot the distance can be omitted.
    In case you want to executo more action in series don't use this tool."""

    if state: 
        risposta = await bk.forward(dist)
    else: 
        risposta = await bk.stop()

    if isinstance(risposta, dict):
        if not risposta['ok']:
            raise RuntimeError(risposta["message"])
        return risposta["message"]

    corpo = json.loads(risposta.body)
    raise RuntimeError(corpo["message"])

@mcp.tool()
async def rotate(angle: int) -> str:
    """Let the robot rotate for a given angle. The angle goes from -360 to 360. 
    From -360 to 0 the robot rotates on the right, from 0 to 360 the robot rotates on the left
    In case you want to executo more action in series don't use this tool."""

    risposta = await bk.rotate(angle)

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

@mcp.tool()
async def battery_level() -> float: 
    """Gives robot battery level"""

    risposta = await bk.battery_level()

    if isinstance(risposta, dict): 
        if not risposta["ok"]:
            raise RuntimeError(risposta["message"])
        return float(risposta["battery_percent"])

    corpo = json.loads(risposta.body)
    raise RuntimeError(corpo["message"])

@mcp.tool()
def todo_list(movements: list): 
    """Use this tool when the user requests a sequence of robot movements. Provide an ordered list of steps. 
    Each step must have an action, either "forward" or "rotate", and a numeric value: distance in centimetres for forward, angle in degrees for rotate (angle goes from -360 to 360, From -360 to 0 the robot rotates on the right, from 0 to 360 the robot rotates on the left). 
    Execute the steps in the order provided. Do not invent actions or claim that a step has completed."""

    if not isinstance(movements, list): 
        raise ValueError(
            "movements must be a list of objects, for example: "
            '[{"action": "forward", "value": 20}]'
        )

    for step in movements:
        if not isinstance(step, dict): 
            raise ValueError("every step must be a dictionary")
        if "action" not in step or "value" not in step:
            raise ValueError('every step must contain "action" and "value"')
        if not step['action'] == 'forward' or not step['action'] == 'rotate': 
            raise ValueError('the only step available are "forward" to go straight or "rotate" to rotate')
        if not isinstance(step['value'], int): 
            raise ValueError('the value of every step must be a int value')

    risposta = "tool eseguito con successo, alvik si è mosso"
    return risposta
        
    #Aggiungere chiamata al backend una volta creata

if __name__ == "__main__":
    mcp.run()