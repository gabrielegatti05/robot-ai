"""FastAPI serves the page and relays commands to one Alvik on the LAN."""

import asyncio
from contextlib import asynccontextmanager, suppress
import os
from pathlib import Path
import time
import uuid

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles


class RobotLink:
    def __init__(self, url, transport=None):
        self.client = httpx.AsyncClient(
            base_url=url, timeout=httpx.Timeout(1.0), trust_env=False,
            transport=transport,
        )
        self.session = uuid.uuid4().hex
        self.epoch = None
        self.last_heartbeat = 0.0
        self.sequence = 0

    async def heartbeat(self):
        try:
            response = await self.client.post('/heartbeat', json={'session': self.session})
            response.raise_for_status()
            data = response.json()
            if data.get('ok') is not True or not isinstance(data.get('epoch'), str) or not data['epoch']:
                raise ValueError('Heartbeat non valido')
            self.epoch = data['epoch']
            self.last_heartbeat = time.monotonic()
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            self.epoch = None

    def active(self):
        return self.epoch is not None and time.monotonic() - self.last_heartbeat < 2.0

    async def keep_alive(self):
        while True:
            await self.heartbeat()
            await asyncio.sleep(0.5)

    async def status(self):
        try:
            response = await self.client.get('/status')
            response.raise_for_status()
            data = response.json()
            if (not isinstance(data, dict) or data.get('state') not in
                    ('stopped', 'moving', 'unknown', 'error') or
                    not isinstance(data.get('message'), str)):
                raise ValueError('Stato non valido')
            if not self.active() or data.get('epoch') != self.epoch:
                return {'connected': False, 'state': 'unknown',
                        'message': 'Alvik risponde, ma il controllo del backend non è attivo'}
            return {'connected': True, 'state': data['state'], 'message': data['message']}
        except (httpx.HTTPError, ValueError, TypeError):
            return {'connected': False, 'state': 'unknown',
                    'message': 'Alvik irraggiungibile o risposta di stato non valida'}

    async def command(self, action):
        if action == 'forward' and not self.active():
            return JSONResponse(status_code=503, content={
                'ok': False, 'message': 'Collegamento con Alvik non attivo'})
        # Sequence allocation precedes any await; STOP needs no forward lock.
        self.sequence += 1
        payload = {'epoch': self.epoch or '', 'seq': self.sequence}
        if action == 'stop':
            self.epoch = None
        try:
            response = await self.client.post('/' + action, json=payload)
            data = response.json()
            if (not isinstance(data, dict) or type(data.get('ok')) is not bool or
                    not isinstance(data.get('message'), str)):
                raise ValueError('Risposta comando non valida')
            if response.status_code == 200 and data['ok']:
                return JSONResponse(content=data)
            code = 409 if response.status_code == 409 else 503
            return JSONResponse(status_code=code, content={'ok': False, 'message': data['message']})
        except (httpx.HTTPError, ValueError, TypeError):
            # A lost response does not establish whether the command was executed.
            return JSONResponse(status_code=503, content={
                'ok': False, 'message': 'Nessuna conferma da Alvik: esito sconosciuto, nessun reinvio automatico'})


@asynccontextmanager
async def lifespan(app):
    url = os.environ.get('ROBOT_URL', '').rstrip('/')
    if not url.startswith('http://') or not httpx.URL(url).host:
        raise RuntimeError('Impostare ROBOT_URL, per esempio http://192.168.1.50')
    link = RobotLink(url)
    app.state.robot = link
    heartbeat = asyncio.create_task(link.keep_alive())
    try:
        yield
    finally:
        heartbeat.cancel()
        with suppress(asyncio.CancelledError):
            await heartbeat
        try:
            await link.command('stop')
        finally:
            await link.client.aclose()


app = FastAPI(lifespan=lifespan)


@app.post('/api/forward')
async def forward():
    return await app.state.robot.command('forward')


@app.post('/api/stop')
async def stop():
    return await app.state.robot.command('stop')


@app.get('/api/status')
async def status():
    return await app.state.robot.status()


frontend_dir = Path(__file__).resolve().parent / 'frontend'
app.mount('/', StaticFiles(directory=frontend_dir, html=True), name='frontend')
