"""Server HTTP minimo su Alvik, indipendente dal backend del PC.

Avvio: inizializzazione Alvik -> collegamento Wi-Fi -> apertura porta 80.
Poi il robot attende richieste: è il PC (o il browser) a iniziare ogni
connessione TCP. Questo file non cerca il backend e non gli invia dati
spontaneamente; risponde solo quando viene contattato.
"""

# In MicroPython secrets.py è il file locale con SSID e PASSWORD della rete.
import secrets as se
import time
import network
import socket
import json

from arduino_alvik import ArduinoAlvik

# Crea l'oggetto della libreria; l'inizializzazione hardware avviene in main().
robottino = ArduinoAlvik()


def connect_to_wifi(ssid, password):
    # STA_IF collega Alvik a una rete esistente: il robot non crea un hotspot.
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    # Avvia l'associazione Wi-Fi; il completamento viene verificato dal ciclo sotto.
    wlan.connect(ssid, password)
    started = time.ticks_ms()
    print('Connessione a Wi-Fi...')
    # Il server parte solo dopo il collegamento e l'assegnazione di un IP.
    # ticks_diff gestisce anche il ritorno a zero del contatore di MicroPython.
    while not wlan.isconnected():
        # I 15 secondi evitano un'attesa infinita con rete assente o credenziali errate.
        if time.ticks_diff(time.ticks_ms(), started) >= 15000:
            raise OSError('Timeout connessione Wi-Fi')
        # La pausa evita un'attesa che occupi continuamente la CPU.
        time.sleep(0.1)
    print('IP Alvik:', wlan.ifconfig()[0])
    # Timeout o errori risalgono a main(): non esiste un ciclo di riconnessione
    # esplicito in questo programma. La gestione automatica dipende dal firmware Wi-Fi.
    return wlan


def handle_request(method, path):
    """Associa metodo e percorso HTTP alla risposta applicativa.

    GET / e GET /status verificano solo che il server risponda: ok non indica
    stato dei motori o connessione del backend. Gli altri percorsi restituiscono
    404; Avanti, STOP e telemetria non sono implementati.
    """
    if method == 'GET' and path in ('/', '/status'):
        return 200, {'ok': True, 'message': 'Server Alvik attivo'}
    return 404, {'ok': False, 'message': 'Percorso non implementato'}


def serve_client(client):
    # client è il socket dedicato alla singola connessione accettata.
    # Il timeout limita l'attesa di ciascuna operazione di rete a un secondo.
    client.settimeout(1)
    request = b''
    started = time.ticks_ms()
    # TCP consegna byte, non richieste intere: gli header possono arrivare
    # in più frammenti. In HTTP una riga vuota (CRLF CRLF) termina gli header.
    # Questo server legge solo gli header, non interpreta un eventuale corpo.
    while b'\r\n\r\n' not in request:
        # Il limite di 2 KiB contiene l'uso di RAM. Il controllo dei due secondi
        # avviene tra le recv: una recv già iniziata può aggiungere fino a un secondo.
        if len(request) >= 2048 or time.ticks_diff(time.ticks_ms(), started) >= 2000:
            raise ValueError('Richiesta troppo grande o scaduta')
        # Ogni lettura prende al massimo 512 byte, senza superare il limite totale.
        chunk = client.recv(min(512, 2048 - len(request)))
        # Una lettura vuota indica che l'altro dispositivo ha chiuso la connessione.
        if not chunk:
            raise ValueError('Richiesta incompleta')
        request += chunk
    try:
        # Esempio prima riga: GET /status HTTP/1.1. Il percorso seleziona la risposta.
        method, path, version = request.split(b'\r\n', 1)[0].decode().split()
        if version not in ('HTTP/1.0', 'HTTP/1.1'):
            raise ValueError('Versione HTTP non valida')
        print(method, path)
        code, data = handle_request(method, path)
    except (ValueError, UnicodeError):
        code, data = 400, {'ok': False, 'message': 'Richiesta non valida'}
    # Il dizionario diventa JSON e poi byte. Content-Length deve contare i byte,
    # non i caratteri: alcuni caratteri accentati occupano più byte in UTF-8.
    body = json.dumps(data).encode()
    reason = {200: 'OK', 400: 'Bad Request', 404: 'Not Found'}[code]
    # Gli header descrivono esito, formato e lunghezza del corpo. Connection: close
    # indica una sola richiesta per connessione, chiusa dal finally in main().
    header = ('HTTP/1.1 %d %s\r\nContent-Type: application/json\r\n'
              'Content-Length: %d\r\nConnection: close\r\n\r\n'
              % (code, reason, len(body))).encode()
    client.sendall(header + body)


def main():
    # L'hardware viene inizializzato prima della rete; restano i due secondi
    # di attesa già presenti nel programma originale.
    robottino.begin()
    time.sleep(2)
    # La connessione Wi-Fi viene richiesta una sola volta, all'avvio di main().
    # Se fallisce, l'eccezione termina l'avvio prima dell'apertura del server.
    wlan = connect_to_wifi(se.SSID, se.PASSWORD)
    # 0.0.0.0 significa ascolto su tutte le interfacce locali, NON l'IP del PC.
    # Il PC contatta l'IP stampato dal robot, sulla porta HTTP 80.
    # getaddrinfo restituisce l'indirizzo nel formato richiesto da bind().
    addr = socket.getaddrinfo('0.0.0.0', 80)[0][-1]
    # Il socket predefinito è TCP: HTTP viaggia sopra questa connessione.
    server = socket.socket()
    try:
        # SO_REUSEADDR facilita il riuso della porta dopo il riavvio del server.
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(addr)
        # bind riserva l'indirizzo locale; listen abilita l'accettazione dei client.
        # 1 è la coda richiesta per connessioni in attesa, non il totale dei client
        # che il server potrà servire nel tempo.
        server.listen(1)
        print('Server HTTP in ascolto sulla porta 80...')
        while True:
            # accept è bloccante: qui il robot attende che il PC/browser si colleghi.
            # Restituisce un socket per quel client e il suo indirizzo remoto.
            # Il server è sequenziale: termina un client prima di accettare il prossimo.
            client, address = server.accept()
            try:
                # Riceve la richiesta e invia la risposta; nessun comando motori.
                serve_client(client)
            except (OSError, ValueError) as error:
                # Un client lento o scollegato non termina l'intero server.
                # Errori durante la lettura possono chiudere il client senza risposta HTTP.
                print('Richiesta interrotta:', error)
            finally:
                # La connessione viene rilasciata anche se lettura/invio falliscono.
                client.close()
    finally:
        # La porta viene rilasciata quando il ciclo termina o si interrompe.
        server.close()


# Eseguire questo file avvia main(); importarlo definisce funzioni e oggetto
# Alvik, ma non avvia la connessione Wi-Fi né il server.
if __name__ == '__main__':
    main()
