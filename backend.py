import httpx
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

load_dotenv() 

app = FastAPI()

ROBOT_URL=os.getenv('ROBOT_URL')

@app.post("/api/forward")
async def forward():
    return {"ok": True, "message": "Comando non ancora implementato"}

@app.post("/api/stop")
async def stop():
    return {"ok": True, "message": "Comando non ancora implementato"}

@app.get("/api/status")
async def status():
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            risposta = await client.get(f"{ROBOT_URL}/status")
            risposta.raise_for_status()
            dati = risposta.json()

        if not isinstance(dati, dict) or dati.get("ok") is not True:
            raise ValueError("Risposta del robot non valida")

        return {
            "connected": True,
            "state": "stopped",
            "message": "Alvik raggiungibile, stato motori non disponibile",
        }

    except (httpx.HTTPError, ValueError):
        return {
            "connected": False,
            "state": "unknown",
            "message": "Alvik non raggiungibile o risposta non valida",
        }

frontend_dir = Path(__file__).resolve().parent / "frontend"
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")