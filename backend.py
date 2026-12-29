import httpx
import os
import asyncio
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

from dotenv import load_dotenv
from llm import genera_risposta

load_dotenv() 

app = FastAPI()

ROBOT_URL=os.getenv('ROBOT_URL')

def check_value(dati):
    if isinstance(dati, dict) is not True: 
        raise ValueError("Risposta del robot non valida")
    if isinstance(dati.get("ok"), bool) is not True:
        raise ValueError("Risposta del robot non valida")
    if isinstance(dati.get("message"), str) is not True:
        raise ValueError("Risposta del robot non valida")

def error_handling(exc):
    if isinstance(exc, httpx.RequestError): 
        code = 503
        message = "Impossibile comunicare con Alvik"
    elif isinstance(exc, ValueError):
        code = 502
        message = "Alvik ha restituito una risposta non valida"
    elif isinstance(exc, httpx.HTTPStatusError): 
        code = 502 
        message = "Errore HTTP nella risposta di Alvik"

    return JSONResponse(
        status_code=code, 
        content={"ok": False, "message": message}
    )

@app.post("/api/forward")
async def forward(distance: int):
    try:
        async with httpx.AsyncClient() as client:

            #Send the request to the bot
            mooving_distance = {"distance": distance}
            risposta = await client.post(
                f"{ROBOT_URL}/forward", 
                json=mooving_distance, 
                timeout=5.0)
            risposta.raise_for_status() 
            dati = risposta.json()

            check_value(dati)

            return {
                "ok": dati["ok"], 
                "message": dati["message"]
            }

    except (httpx.RequestError, ValueError, httpx.HTTPStatusError) as exc:
        return error_handling(exc)


@app.post("/api/stop")
async def stop():
    try:
        async with httpx.AsyncClient() as client:
            # 1. Prima invii la richiesta al robot e aspetti la risposta
            risposta = await client.post(f"{ROBOT_URL}/stop", timeout=5.0)
            risposta.raise_for_status() # Genera errore se il robot risponde 4xx o 5xx
            dati = risposta.json()

        check_value(dati)

        return {
            "ok": dati["ok"], 
            "message": dati["message"]
        }

    except (httpx.RequestError, ValueError, httpx.HTTPStatusError) as exc:
        return error_handling(exc)
        

@app.post("/api/rotate")
async def rotate(angle: int):
    try:
        async with httpx.AsyncClient() as client:

            risposta = await client.post(
                f"{ROBOT_URL}/rotate", 
                json={'angle': angle}, 
                timeout=5.0
            )

            if risposta.status_code != 409:
                risposta.raise_for_status()
            dati = risposta.json()

        check_value(dati)

        if not dati["ok"]:
            return dati

        loop = asyncio.get_running_loop()
        scadenza = loop.time() + 12.0

        while loop.time() < scadenza:
            stato = await status()

            if not stato["connected"]:
                return {"ok": False, "message": stato["message"]}

            if stato["state"] == "rotation_completed":
                return {"ok": True, "message": "Alvik ha finito di ruotare"}
            
            if stato["state"] in (
                    "rotation_timeout", "stopped", "error"):
                return {"ok": False, "message": stato["message"]}

            await asyncio.sleep(0.15)

        esito_stop = await stop()
        stop_confermato = (
            isinstance(esito_stop, dict)
            and esito_stop.get("ok") is True
        )

        return {"ok": False,
            "message": (
                "Tempo massimo superato: arresto confermato"
                if stop_confermato
                else "Tempo massimo superato: arresto non confermato"
            ),
        }


    except (httpx.RequestError, ValueError, httpx.HTTPStatusError) as exc:
        return error_handling(exc)
    
@app.get("/api/status")
async def status():
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            risposta = await client.get(f"{ROBOT_URL}/status")
            risposta.raise_for_status()
            dati = risposta.json()

        check_value(dati)
        
        if dati.get("state") not in (
            "stopped", 
            "moving", 
            "move_completed", 
            "unknown", 
            "error", 
            "rotating",
            "rotation_completed",
            "rotation_timeout"
            ):
            raise ValueError("Risposta del robot non valida")

        return {
            "connected": dati["ok"],
            "state": dati["state"],
            "message": dati["message"],
        }

    except (httpx.RequestError, ValueError, httpx.HTTPStatusError) as exc:
        if isinstance(exc, httpx.RequestError): 
            message = "Impossibile comunicare con Alvik"
        elif isinstance(exc, ValueError):
            message = "Alvik ha restituito una risposta non valida"
        elif isinstance(exc, httpx.HTTPStatusError): 
            message = "Errore HTTP nella risposta di Alvik"

        return {
            "connected": False, 
            "state": "unknown", 
            "message": message
        }

@app.get("/api/battery")
async def battery_level():
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            risposta = await client.get(f"{ROBOT_URL}/battery")
            risposta.raise_for_status()
            dati = risposta.json()

        check_value(dati)

        percent = dati.get("battery_percent")

        if (
            isinstance(percent, bool)
            or not isinstance(percent, (int, float))
            or not 0 <= percent <= 100
        ):
            raise ValueError("Percentuale batteria non valida")
        
        return {
            "ok": dati["ok"], 
            "message": dati["message"], 
            "battery_percent": dati["battery_percent"]
        }

    except (httpx.RequestError, ValueError, httpx.HTTPStatusError) as exc:        
        return error_handling(exc)


@app.post("/api/chat")
async def chat(request: Request):
    try:
        dati = await request.json()
    except ValueError:
        return JSONResponse(
            status_code=400,
            content={"message": "JSON non valido"}
        )

    if not isinstance(dati, dict):
        return JSONResponse(
            status_code=422,
            content={"message": "Il corpo deve essere un oggetto JSON"}
        )
    
    message = dati.get("message")

    if not isinstance(message, str):
        return JSONResponse(
            status_code=422,
            content={"message": "Il campo message deve essere una stringa"}
        )

    message = message.strip()
    if not message:
        return JSONResponse(
            status_code=422,
            content={"message": "Il messaggio non può essere vuoto"}
        )

    if len(message.encode("utf-16-le")) // 2 > 4000:
        return JSONResponse(
            status_code=422,
            content={"message": "Il messaggio supera il limite di 4000 caratteri"}
        )

    try: 
        testo = await asyncio.wait_for(
        genera_risposta(message),
        timeout=450,
    )

    except asyncio.TimeoutError: 
        return JSONResponse(
            status_code=504,
            content={"message": "Il modello non ha risposto entro 450 secondi."},
        )

    except ConnectionError: 
        return JSONResponse(
            status_code=503,
            content={"message": "Ollama non è raggiungibile. Verifica che sia avviato."}
        )
    return {"reply": testo}

async def execute_list(tasks):
    def create_list(tasks):
        """Questa funzione ha il compito di creare la coda che il backend dovrà eseguire. 
        La logica è che prima viene creata e poi viene eseguita da un'altra funzione che si occupa di eseguire i comandi e allo stesso tempo controllare tutti i sensori del robot"""
        queue = []

        for task in tasks: 
            queue.append({
                "action": task["action"],
                "value": task["value"],
                "status": "pending",
            })

        return queue
    
    todo_list = create_list(tasks)

    for step in todo_list:
        action = step['action']
        value = step['value']

        if action == 'forward':
            await forward(value)

            while True: 
                activity_status = await status()
                status_bot = activity_status['state']

                if status_bot == 'move_completed':
                    step['status'] = 'completed'
                    break

                if status_bot == 'stopped':
                    step['status'] = 'completed'
                    break

                await asyncio.sleep(0.2)

        if action == "rotate": 
            await rotate(value)

            while True:
                activity_status = await status()
                status_bot = activity_status['state']

                if status_bot == 'rotation_completed':
                    step['status'] = 'completed'
                    break

                await asyncio.sleep(0.2)

    risposta = "tutto avvenuto con successo"
    return risposta


frontend_dir = Path(__file__).resolve().parent / "frontend"
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")