import time
import network
import socket
import json
import errno
import secrets as se

from arduino_alvik import ArduinoAlvik

robottino = ArduinoAlvik()
robot_state = "unknown"

last_contact_ms = time.ticks_ms()
rotation_started_ms = None
rotation_timeour_ms = 10000


def connect_to_wifi(ssid, password):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.connect(ssid, password)
    started = time.ticks_ms()
    print('Connessione a Wi-Fi...')

    while not wlan.isconnected():
        if time.ticks_diff(time.ticks_ms(), started) >= 15000:
            raise OSError('Timeout connessione Wi-Fi')
        time.sleep(0.1)
    print('IP Alvik:', wlan.ifconfig()[0])
    return wlan

def tof_reading():
    """Legge le 5 distanze del sensore ToF di Alvik e le restituisce come dizionario"""

    left, center_left, center, center_right, right = robottino.get_distance()

    values = {
        "left": left, 
        "center_left": center_left,
        "center": center, 
        "center_right": center_right,
        "right": right
    }
    return values

def handle_request(method, path, body):
    """handle_request permette la gestione delle richieste HTTP che arrivano, è il ponte tra il robottino e il backend. 
    I due metodi con cui le chiamate arrivano sono GET e POST, con GET arriva solo /status e /battery
    Con POST arrivano: /stop, /move e /rotate

    Il comando /stop non ha bisogno di variabili per l'inserimento 
    /move e /rotate hanno bisogno di variabili per poter funzionare, le informazioni arrivano tramite json insieme alla richiesta.
    """

    global robot_state
    global last_contact_ms
    global rotation_started_ms


    if method == 'GET': 
        if path == ('/status'):
            last_contact_ms = time.ticks_ms()

            if robot_state == "stopped":
                message = "Alvik è fermo"

            elif robot_state == "moving": 
                message = "Alvik si sta muovendo"

            elif robot_state == "rotating":
                message = "Alvik sta ruotando"

            elif robot_state == "move_completed":
                message = "Alvik ha finito di muoversi"

            elif robot_state == "rotation_completed":
                message = "Alvik ha finito di ruotare"

            elif robot_state == "rotation_timeout":
                message = "Rotazione scaduta: arresto richiesto"
                            
            else: 
                message = "Server Alvik attivo, ma stato sconosciuto"

            return 200, {'ok': True, 'state': robot_state, 'message': message}

        elif path == ('/battery'):
            charge = robottino.get_battery_charge()

            return 200, {'ok': True, 'message': "Stato batteria inviato", "battery_percent": charge}
        
        return 404, {'ok': False, 'message': 'Richiesta GET non implementata'}
    
    
    elif method == 'POST': 
        if robot_state == "rotating" and path in ("/forward", "/rotate"): 
            return 409, {"ok": False, "message": "Rotazione già in corso"}

        if path == ('/forward'):
            dati_ricevuti = json.loads(body.decode("utf-8"))
            distance = dati_ricevuti["distance"]

            robottino.move(distance, blocking=False)
            robot_state = "moving"
            last_contact_ms = time.ticks_ms()

            return 200, {'ok': True, 'message': 'Alvik si muove'}
        
        elif path == ('/stop'):
            robottino.brake()
            robot_state = "stopped"

            return 200, {'ok': True, 'message': 'Alvik si ferma'}

        elif path == ('/rotate'):
            rotation_started_ms = time.ticks_ms()

            dati_ricevuti = json.loads(body.decode("utf-8"))
            angle = dati_ricevuti["angle"]

            robottino.rotate(angle, blocking=False)
            robot_state = "rotating"
            last_contact_ms = time.ticks_ms()

            return 200, {"ok": True, "message": "Alvik sta ruotando"}

        return 404, {'ok': False, 'message': 'Richiesta POST non implementata'}
    
    return 404, {'ok': False, 'message': 'Percorso non implementato'}


def serve_client(client):
    """Riceve e analizza una singola richiesta HTTP da un client connesso, la inoltra a handle_request() e restituisce stato e dati di risposta.
    Gestisce limiti di dimensione, timeout e lettura del corpo tramite Content-Length.
    """

    client.settimeout(1)
    request = b''
    started = time.ticks_ms()

    while b'\r\n\r\n' not in request:
        if len(request) >= 2048 or time.ticks_diff(time.ticks_ms(), started) >= 2000:
            raise ValueError('Richiesta troppo grande o scaduta')
        chunk = client.recv(min(512, 2048 - len(request)))
        if not chunk:
            raise ValueError('Richiesta incompleta')
        request += chunk
    try:
        headers, body = request.split(b'\r\n\r\n', 1)
        method, path, version = headers.split(b'\r\n', 1)[0].decode().split()

        if version not in ('HTTP/1.0', 'HTTP/1.1'):
            raise ValueError('Versione HTTP non valida')
        print(method, path)

        content_length = 0

        for line in headers.split(b'\r\n')[1:]:
            name, value = line.split(b':', 1)
            if name.strip().lower() == b'content-length':
                content_length = int(value.strip())

        while len(body) < content_length:
            chunk = client.recv(content_length - len(body))
            if not chunk:
                raise ValueError('Corpo incompleto')
            body += chunk

        code, data = handle_request(method, path, body)
        
    except (ValueError, UnicodeError):
        code, data = 400, {'ok': False, 'message': 'Richiesta non valida'}
    body = json.dumps(data).encode()
    reason = {200: 'OK', 
              400: 'Bad Request', 
              404: 'Not Found', 
              409: 'Conflict'
            }[code]
    header = ('HTTP/1.1 %d %s\r\nContent-Type: application/json\r\n'
              'Content-Length: %d\r\nConnection: close\r\n\r\n'
              % (code, reason, len(body))).encode()
    client.sendall(header + body)


def main():
    """Inizializza il robottino, collega la scheda al Wi-Fi e avvia un server HTTP sulla porta 80. 
    Durante il ciclo principale controlla lo stato di rotazione, i timeout di sicurezza e accetta le richieste dei client. 

    Sono presenti all'interno due watchdog che si occupano: 
    - Controllare che rotating non si blocchi in loop, nel caso rotating continui per più di 10 secondi si interrompe la funzione restituendo l'errore. 
    - Se non arrivano più le richieste di GET status dal client per più di 3 secondi il robottino si blocca 
    """

    global robot_state

    robottino.begin() 
    time.sleep(2)

    wlan = connect_to_wifi(se.SSID, se.PASSWORD)
    addr = socket.getaddrinfo('0.0.0.0', 80)[0][-1]
    server = socket.socket()

    try:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(addr)

        server.listen(1)
        print('Server HTTP in ascolto sulla porta 80...')

        server.settimeout(0.1)
        while True:
            if robot_state == "rotating" and robottino.is_target_reached():
                robot_state = "rotation_completed"

            elapsed_ms = time.ticks_diff(time.ticks_ms(), last_contact_ms)

            if robot_state == "moving" and robottino.is_target_reached():
                robot_state = "move_completed"

            if robot_state in ("moving", "rotating") and elapsed_ms >= 3000:
                robottino.brake()
                robot_state = "stopped"

            if robot_state == "rotating" and rotation_started_ms is not None:
                rotation_elapsed = time.ticks_diff(time.ticks_ms(), rotation_started_ms)

                if rotation_elapsed >= rotation_timeour_ms:
                    robottino.brake()
                    robot_state = "rotation_timeout"

            try: 
                client, address = server.accept()
            except OSError as error: 
                if error.args and error.args[0] == errno.ETIMEDOUT:
                    continue
                raise
            
            try:
                serve_client(client)
            except (OSError, ValueError) as error:
                print('Richiesta interrotta:', error)
            finally:
                client.close()
    finally:
        server.close()

if __name__ == '__main__':
    main()
