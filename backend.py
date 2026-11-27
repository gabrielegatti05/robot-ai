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

@app.post("/api/forward")
async def forward(dx_speed: int = 20, sx_speed: int = 20):
    try:
        async with httpx.AsyncClient() as client:

            #Send the request to the bot
            wheels_speed = {"right": dx_speed, 
                            "left": sx_speed}
            risposta = await client.post(
                f"{ROBOT_URL}/forward", 
                json=wheels_speed, 
                timeout=5.0)
            risposta.raise_for_status() 
            dati = risposta.json()


            #Value Errorors.
            if isinstance(dati, dict) is not True: 
                raise ValueError("Risposta del robot non valida")
            if isinstance(dati.get("ok"), bool) is not True:
                raise ValueError("Risposta del robot non valida")
            if isinstance(dati.get("message"), str) is not True:
                raise ValueError("Risposta del robot non valida")

            
            #Message to the client after the stop was executed
            return {
                "ok": dati["ok"], 
                "message": dati["message"]
            }

    except (httpx.RequestError, ValueError, httpx.HTTPStatusError) as exc:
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

@app.post("/api/stop")
async def stop():
    try:
        async with httpx.AsyncClient() as client:
            # 1. Prima invii la richiesta al robot e aspetti la risposta
            risposta = await client.post(f"{ROBOT_URL}/stop", timeout=5.0)
            risposta.raise_for_status() # Genera errore se il robot risponde 4xx o 5xx
            dati = risposta.json()

        if isinstance(dati, dict) is not True: 
            raise ValueError("Risposta del robot non valida")
        if isinstance(dati.get("ok"), bool) is not True:
            raise ValueError("Risposta del robot non valida")
        if isinstance(dati.get("message"), str) is not True:
            raise ValueError("Risposta del robot non valida")

        # 2. Poi restituisci la risposta al client che ha chiamato /api/stop
        return {
            "ok": dati["ok"], 
            "message": dati["message"]
        }

    except (httpx.RequestError, ValueError, httpx.HTTPStatusError) as exc:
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

@app.post("/api/rotate")
async def rotate(angle: int):
    try:
        async with httpx.AsyncClient() as client:

            rotation_angle = {'angle': angle}

            # 1. Prima invii la richiesta al robot e aspetti la risposta
            risposta = await client.post(
                f"{ROBOT_URL}/rotate", 
                json=rotation_angle, 
                timeout=5.0
            )

            if risposta.status_code != 409:
                risposta.raise_for_status()
            dati = risposta.json()

        if isinstance(dati, dict) is not True: 
            raise ValueError("Risposta del robot non valida")
        if isinstance(dati.get("ok"), bool) is not True:
            raise ValueError("Risposta del robot non valida")
        if isinstance(dati.get("message"), str) is not True:
            raise ValueError("Risposta del robot non valida")

        # 2. Poi restituisci la risposta al client che ha chiamato /api/rotate
        return {
            "ok": dati["ok"], 
            "message": dati["message"] 
        }

    except (httpx.RequestError, ValueError, httpx.HTTPStatusError) as exc:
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
    
@app.get("/api/status")
async def status():
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            risposta = await client.get(f"{ROBOT_URL}/status")
            risposta.raise_for_status()
            dati = risposta.json()

        if isinstance(dati, dict) is not True:
            raise ValueError("Risposta del robot non valida")
        if isinstance(dati.get("ok"), bool) is not True: 
            raise ValueError("Risposta del robot non valida")
        if isinstance(dati.get("message"), str) is not True: 
            raise ValueError("Risposta del robot non valida")
        
        if dati.get("state") not in (
            "stopped", 
            "moving", 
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


frontend_dir = Path(__file__).resolve().parent / "frontend"
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")