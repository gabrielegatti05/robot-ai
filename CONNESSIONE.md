# Collegamento PC–Alvik

## 1. Robot (Arduino Lab for MicroPython)

- La libreria `arduino_alvik` deve essere già installata su Alvik.
- Copia sul robot `robottino/main.py` e `robottino/control.py`, nella stessa cartella.
- Copia `robottino/secrets.example.py` come `secrets.py` **sul robot** e configura SSID/PASSWORD. Il file reale è escluso da Git.
- Lascia `ENABLE_MOTION = False` per la prima prova: Avanti viene rifiutato, STOP e stato funzionano senza comandare movimento.
- Avvia `main.py`. La connessione Wi-Fi ha un timeout di 15 secondi; il terminale stampa l'IP assegnato. Se fallisce, correggi la rete e riavvia il programma.

PC e robot devono essere sulla stessa LAN, senza isolamento Wi-Fi tra dispositivi. L'IP può cambiare: una prenotazione DHCP sul router evita di riconfigurarlo.

Dal PC, sostituendo l'IP di esempio:

```powershell
curl.exe http://192.168.1.50/status
```

La risposta contiene `state`, `message`, `epoch` e `motion_enabled`. `epoch` può essere nullo finché il backend non si collega. La lettura di stato non rinnova il permesso di movimento.

## 2. Backend sul PC

Dalla root della repository, in PowerShell:

```powershell
py -m pip install -r requirements.txt
$env:ROBOT_URL = "http://192.168.1.50"
py -m uvicorn backend:app --host 127.0.0.1 --port 8000
```

Apri <http://127.0.0.1:8000>. Pagina e API hanno la stessa origine; non aprire `index.html` come file. Imposta di nuovo `ROBOT_URL` nei nuovi terminali. `.env` non viene caricato automaticamente. Usa un solo processo backend, senza `--workers` multipli.

Il backend invia heartbeat ogni 0,5 secondi dopo ciascuna risposta (timeout HTTP: 1 secondo). Stato e comandi hanno richieste indipendenti. `connected: true` richiede risposta valida del robot e heartbeat recente della propria sessione. Le API della pagina restano quelle di `frontend/README.md`.

## 3. Prova del movimento

Solo dopo la prova di rete, imposta `ENABLE_MOTION = True` in `secrets.py` e riavvia il robot. Per il primo collaudo tieni le ruote sollevate.

- Avanti imposta entrambe le ruote a **10 rpm**, continuamente fino a STOP o alla scadenza dell'heartbeat. È una prima azione semplice, non inseguimento linea o navigazione.
- STOP imposta entrambe le velocità a zero; non spegne la libreria Alvik.
- Lo stato `stopped`/`moving` deriva dalle velocità ruote lette dalla libreria (soglia 0,5 rpm); senza letture valide è `unknown`. Non misura posizione o slittamento sul terreno.
- Una risposta positiva conferma la gestione del comando, non l'esecuzione fisica: verificare lo stato successivo.
- Prova STOP durante Avanti, poi chiudi il backend o scollega il Wi-Fi: il robot comanda l'arresto dopo **3 secondi senza heartbeat**, con controllo ogni 100 ms. La perdita Wi-Fi rilevata anticipa l'arresto. Non riparte automaticamente alla riconnessione.
- Dopo un riavvio del backend, la sessione precedente può occupare il robot fino alla scadenza di 3 secondi.

## Protocollo interno e limiti

- Robot: `GET /status`, `POST /heartbeat` con JSON `{"session":"..."}`, `POST /forward` e `POST /stop` con JSON `{"epoch":"...","seq":1}`.
- Il backend gestisce sessione, identificativo del collegamento e sequenza. Avanti vecchi, duplicati o appartenenti a collegamenti scaduti vengono rifiutati. Ogni STOP comanda l'arresto e cambia identificativo: un Avanti già in viaggio non può annullarlo. Il prossimo heartbeat aggiorna l'identificativo nel backend.
- Nessun retry automatico dei comandi. Un timeout non annulla un comando: l'esito resta sconosciuto. Il watchdog continua indipendentemente dalle richieste HTTP.
- Versione per una LAN fidata: nessuna autenticazione o cifratura sul robot; non esporre porta 80 o backend a Internet.
- Il watchdog è software: non garantisce arresto se MicroPython, la libreria o l'hardware si bloccano. La freschezza delle letture encoder dipende dalla libreria Alvik.
- Non sono implementati riconnessione Wi-Fi esplicita, chat AI o controllo linea. Dopo un errore iniziale di rete occorre riavviare il programma.
