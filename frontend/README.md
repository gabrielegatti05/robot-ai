# Collegamento frontend–backend

La pagina e le API sono servite dallo stesso server. Il frontend non comunica direttamente con Alvik.

## Stato — `GET /api/status`

Interrogato ogni secondo. Risposta HTTP 200:

```json
{
  "connected": true,
  "state": "stopped",
  "message": "Alvik collegato e fermo"
}
```

- `connected`: booleano; indica che il backend dispone di un collegamento valido con Alvik.
- `state`: `stopped`, `moving`, `unknown` oppure `error`.
- `message`: testo visualizzato nella pagina.

Una risposta valida mostra **Backend disponibile**, anche con `connected: false`.

**Avanti** è abilitato solo con feedback recente, `connected: true`, `state: "stopped"` e nessuna richiesta pendente. Con robot scollegato o feedback assente/scaduto viene mostrato **Stato sconosciuto**. Il frontend considera scaduto il feedback dopo 3,5 secondi; il backend resta responsabile di verificare la freschezza dei dati ricevuti dal robot.

## Comandi

- `POST /api/forward`
- `POST /api/stop`

Nessun corpo o parametro. Risposte:

```json
{"ok": true, "message": "Comando ricevuto"}
```

- HTTP 200 con `ok: true`: richiesta accettata dal backend, **non prova di esecuzione**.
- HTTP 409 con `ok: false`: richiesta rifiutata.
- HTTP 503 con `ok: false`: Alvik non disponibile.
- `message` contiene il dettaglio mostrato nella pagina.

Lo stato dei motori viene aggiornato esclusivamente tramite `/api/status`.

## Errori e responsabilità

- Timeout lettura stato: 2,5 secondi; timeout comandi: 5 secondi.
- Un timeout lascia l’esito del comando **sconosciuto**: non annulla ciò che il backend ha già ricevuto.
- Nessun reinvio automatico dei comandi.
- STOP resta cliccabile e non attende Avanti.
- Comunicazione con Alvik, arresto su disconnessione e priorità effettiva di STOP appartengono al backend e al firmware.

## Chat — `POST /api/chat`

Il frontend invia **solo il messaggio corrente**, senza cronologia, identificatore di conversazione o informazioni sul robot. La lista visibile esiste soltanto nella pagina: nessun salvataggio in localStorage/cookie e nessun ripristino al reload. Eventuali cronologia e sessioni future appartengono al backend.

Richiesta sullo stesso origin della pagina, con `Content-Type: application/json` e `Accept: application/json`:

```json
{"message": "Ciao Alvik"}
```

Il testo viene privato degli spazi iniziali/finali; sono bloccati messaggi vuoti e testi oltre 4000 unità UTF-16 (il conteggio `String.length` del browser). Il campo HTML applica lo stesso limite prima dell'invio. Il backend deve comunque validare autonomamente tipo, lunghezza e contenuto.

### Risposte supportate

Per iniziare basta una conferma di ricezione, HTTP 200:

```json
{"ok": true, "message": "Messaggio ricevuto"}
```

`message` è facoltativo: appare nello stato sotto il campo, non come risposta dell'assistente. Per mostrare anche una risposta nella conversazione, HTTP 200:

```json
{"reply": "Ciao!"}
```

Le due forme si possono combinare (`ok: true`, `message`, `reply`). Se presenti, `ok` deve essere `true`, `message` una stringa e `reply` una stringa non vuota. Senza `reply` serve `ok: true`. Non sono supportati HTTP 204, streaming/SSE o risposte non JSON. La risposta visualizzata è etichettata **Backend**: il frontend non presume che provenga da un modello.

Per errori, usare uno status HTTP non 2xx, per esempio 400/422 per dati non validi, 503 per un servizio non disponibile:

```json
{"message": "Messaggio non valido"}
```

Lo status HTTP viene mostrato anche se il corpo non rispetta questo formato. Senza endpoint, il 404/405 è mostrato come errore: non esiste una risposta simulata né una chiamata diretta al modello.

### Integrazione FastAPI minima (esempio, non implementata)

Questo endpoint riceve il messaggio e conferma soltanto la ricezione; non chiama modelli e non comanda il robot:

```python
from fastapi import FastAPI
from pydantic import BaseModel, Field, field_validator

app = FastAPI()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        text = value.strip()
        if not text or len(text.encode("utf-16-le")) // 2 > 4000:
            raise ValueError("Messaggio vuoto o troppo lungo")
        return text


@app.post("/api/chat")
async def chat(payload: ChatRequest):
    return {"ok": True, "message": "Messaggio ricevuto"}
```

L'esempio usa Pydantic 2. In un'app esistente si aggiungono modello e route all'istanza FastAPI già presente, senza sostituire l'app o gli endpoint manuali. Eventuali chiamate future a un modello devono usare I/O asincrono o un worker/thread adatto: bloccare l'event loop con lavoro sincrono può ritardare `/api/stop` e `/api/status`, indipendentemente dall'autonomia delle richieste nel browser.

La pagina e gli asset vanno serviti via HTTP dallo stesso origin delle API (oppure con un reverse proxy che instradi `/api/` al backend). Non serve CORS in questa configurazione. Aprire `index.html` tramite `file://` lascia la chat disabilitata. Un server puramente statico mostra l'interfaccia ma non implementa le API.

### Comportamento dell'interfaccia

- Invio spedisce; Shift+Invio inserisce una nuova riga. La composizione IME non causa invii involontari.
- Una sola richiesta chat alla volta, con timeout browser di 60 secondi. È possibile scrivere la bozza successiva durante l'attesa.
- STOP, Avanti e polling dello stato non dipendono dalla richiesta chat; la chat non richiede che Alvik sia collegato.
- Timeout, errori di rete e risposte invalide mostrano **Ricezione non confermata**. Un timeout non annulla eventuale elaborazione già avviata nel backend.
- Nessun reinvio automatico. In caso d'errore viene ripristinata la bozza originale solo se il campo è ancora vuoto. Un nuovo invio manuale può duplicare un messaggio già ricevuto.
- Testi utente, messaggi di errore e risposte sono inseriti come testo, non come HTML o Markdown eseguibile.
- La conferma chat non modifica lo stato del robot e non prova l'esecuzione di alcuna azione.
