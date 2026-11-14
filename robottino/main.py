"""MicroPython HTTP server with bounded, asynchronous network reads."""

import uasyncio as asyncio
import binascii
import json
import network
import os
import secrets as se
import time

from arduino_alvik import ArduinoAlvik
from control import RobotControl

robottino = ArduinoAlvik()
wlan = network.WLAN(network.STA_IF)
control = None
clients = 0


async def connect_to_wifi():
    wlan.active(True)
    wlan.connect(se.SSID, se.PASSWORD)
    started = time.ticks_ms()
    print('Connessione a Wi-Fi...')
    while not wlan.isconnected():
        if time.ticks_diff(time.ticks_ms(), started) >= 15000:
            raise OSError('Timeout connessione Wi-Fi (15 secondi)')
        await asyncio.sleep_ms(100)
    print('IP Alvik:', wlan.ifconfig()[0])


async def read_request(reader):
    # Size and time limits bound incomplete requests, independently of the watchdog.
    header = b''
    while not header.endswith(b'\r\n\r\n'):
        chunk = await reader.read(1)
        if not chunk or len(header) >= 2048:
            raise ValueError('Header assente o troppo grande')
        header += chunk
    lines = header.decode().split('\r\n')
    method, path, version = lines[0].split()
    if version not in ('HTTP/1.0', 'HTTP/1.1'):
        raise ValueError('Versione HTTP non valida')
    headers = {}
    for line in lines[1:]:
        if line:
            key, value = line.split(':', 1)
            key = key.strip().lower()
            if key in headers:
                raise ValueError('Header duplicato')
            headers[key] = value.strip()
    if 'transfer-encoding' in headers:
        raise ValueError('Transfer encoding non supportato')
    length = int(headers.get('content-length', '0'))
    if not 0 <= length <= 512:
        raise ValueError('Corpo troppo grande')
    body = b''
    while len(body) < length:
        chunk = await reader.read(length - len(body))
        if not chunk:
            raise ValueError('Corpo incompleto')
        body += chunk
    data = json.loads(body) if body else {}
    if not isinstance(data, dict):
        raise ValueError('Oggetto JSON richiesto')
    return method, path, data


async def reply(writer, code, data):
    body = json.dumps(data).encode()
    reasons = {200: 'OK', 400: 'Bad Request', 404: 'Not Found',
               405: 'Method Not Allowed', 409: 'Conflict', 503: 'Service Unavailable'}
    writer.write(('HTTP/1.1 %d %s\r\nContent-Type: application/json\r\n'
                  'Content-Length: %d\r\nConnection: close\r\nCache-Control: no-store\r\n\r\n'
                  % (code, reasons[code], len(body))).encode())
    writer.write(body)
    await writer.drain()


async def handle_client(reader, writer):
    global clients
    clients += 1
    try:
        if clients > 6:
            return
        try:
            method, path, data = await asyncio.wait_for(read_request(reader), 1)
        except (ValueError, UnicodeError, asyncio.TimeoutError):
            await asyncio.wait_for(reply(writer, 400, {'ok': False, 'message': 'Richiesta non valida o scaduta'}), 1)
            return
        control.expire(wlan.isconnected())
        routes = {'/status': 'GET', '/heartbeat': 'POST', '/forward': 'POST', '/stop': 'POST'}
        if path not in routes:
            code, result = 404, {'ok': False, 'message': 'Percorso sconosciuto'}
        elif method != routes[path]:
            code, result = 405, {'ok': False, 'message': 'Metodo non consentito'}
        elif path == '/status':
            code, result = 200, control.status()
        elif not wlan.isconnected():
            code, result = 503, {'ok': False, 'message': 'Wi-Fi scollegato'}
        elif path == '/heartbeat':
            code, result = control.heartbeat(data.get('session'))
        else:
            code, result = control.command(path[1:], data)
        await asyncio.wait_for(reply(writer, code, result), 1)
    except OSError:
        pass
    except Exception as error:
        control.stop('Errore durante la gestione HTTP: motori comandati a zero')
        print('Errore HTTP:', error)
    finally:
        clients -= 1
        writer.close()
        try:
            await asyncio.wait_for(writer.wait_closed(), 1)
        except (OSError, asyncio.TimeoutError):
            pass


async def watchdog():
    while True:
        control.expire(wlan.isconnected())
        await asyncio.sleep_ms(100)


async def main():
    global control
    robottino.begin()
    control = RobotControl(
        robottino, time.ticks_ms, time.ticks_diff,
        lambda: binascii.hexlify(os.urandom(16)).decode(),
        motion_enabled=getattr(se, 'ENABLE_MOTION', False), forward_rpm=10,
    )
    server = None
    try:
        await connect_to_wifi()
        server = await asyncio.start_server(handle_client, '0.0.0.0', 80, backlog=4)
        print('Server HTTP in ascolto sulla porta 80')
        await watchdog()
    finally:
        control.stop('Server arrestato: motori comandati a zero')
        if server is not None:
            server.close()
            await server.wait_closed()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    finally:
        robottino.set_wheels_speed(0, 0)
