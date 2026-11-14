from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

app = FastAPI()

@app.post("/api/forward")
async def forward():
    return {"ok": False, "message": "Comando non ancora implementato"}
@app.post("/api/stop")
async def stop():
    return {"ok": False, "message": "Comando non ancora implementato"}

@app.get("/api/status")
async def status():
    return {
        "connected": False,
        "state": "unknown",
        "message": "Alvik non ancora collegato",
    }

frontend_dir = Path(__file__).resolve().parent / "frontend"
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")