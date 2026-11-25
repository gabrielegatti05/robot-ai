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
- Una sola richiesta chat alla volta, senza timeout applicativo nel frontend. È possibile scrivere la bozza successiva durante l'attesa.
- STOP, Avanti e polling dello stato non dipendono dalla richiesta chat; la chat non richiede che Alvik sia collegato.
- Errori di rete, risposte HTTP di errore e risposte invalide mostrano **Ricezione non confermata**. Il frontend non interrompe la chat dopo un tempo prefissato; eventuali timeout del backend o dell'infrastruttura restano indipendenti e non annullano necessariamente elaborazioni già avviate.
- Nessun reinvio automatico. In caso d'errore viene ripristinata la bozza originale solo se il campo è ancora vuoto. Un nuovo invio manuale può duplicare un messaggio già ricevuto.
- Testi utente, messaggi di errore e risposte sono inseriti come testo, non come HTML o Markdown eseguibile.
- La conferma chat non modifica lo stato del robot e non prova l'esecuzione di alcuna azione.


### Errori della chat con Ollama: contratto da implementare nel backend

Questa sezione descrive le risposte attese; non aggiunge gestione degli errori al backend. Vale anche quando Ollama è chiamato tramite il client Anthropic configurato verso un endpoint locale compatibile: il frontend non vede il client usato, ma solo la risposta HTTP di FastAPI.

#### Formato comune

Ogni errore deve avere uno **status HTTP 4xx o 5xx**, `Content-Type: application/json` e un campo `message` testuale:

```json
{"message": "Ollama non è raggiungibile. Verifica che il servizio locale sia avviato."}
```

Il frontend mostra lo status HTTP e il campo `message`. Non serve `reply` negli errori; `ok: false` è facoltativo e non sostituisce lo status HTTP. Restituire un dizionario con `status_code` al suo interno non cambia lo status della risposta: serve impostarlo nella risposta FastAPI.

Non restituire HTTP 200 con un errore dentro `reply`: apparirebbe come una normale risposta della chat. HTTP 200 con il solo `ok: false` produce invece il generico “Risposta del backend non valida”, senza mostrare il dettaglio come errore HTTP.

#### Quale status usare

- **400 — JSON malformato.** Esempio: `{"message": "Il corpo della richiesta non contiene JSON valido."}`
- **422 — JSON leggibile ma dati non validi.** Il corpo non è un oggetto, il campo `message` manca, non è una stringa, è vuoto dopo `strip()` oppure supera il limite documentato. Esempio: `{"message": "Il campo message deve contenere un testo non vuoto di massimo 4000 caratteri."}`
- **503 — servizio del modello non disponibile.** Connessione a Ollama rifiutata, servizio non raggiungibile, modello configurato non installato oppure servizio momentaneamente saturo. Esempio: `{"message": "Il modello locale non è disponibile. Verifica Ollama e il modello configurato."}`
- **504 — attesa del modello scaduta.** Il backend interrompe l'attesa prima di ottenere la risposta completa. Esempio: `{"message": "Il modello locale non ha risposto entro il tempo previsto."}`
- **502 — risposta del servizio del modello non utilizzabile.** Per esempio protocollo incompatibile con il client, formato inatteso o nessun testo utilizzabile nella risposta. Esempio: `{"message": "Il servizio del modello ha restituito una risposta non valida."}`
- **500 — errore interno inatteso del backend.** Esempio: `{"message": "Errore interno durante l'elaborazione del messaggio."}`

Questa è una convenzione dell'API chat da implementare, non una mappatura automatica delle eccezioni del client. Un errore HTTP 404 restituito da Ollama perché il modello non esiste non implica che FastAPI debba rispondere 404: `/api/chat` esiste, è il servizio dipendente a non essere disponibile. Analogamente, un errore di protocollo/configurazione della chiamata al modello non è un errore del messaggio dell'utente.

#### Impostare davvero lo status in FastAPI

Per un singolo ramo d'errore, il meccanismo è:

```python
from fastapi.responses import JSONResponse

return JSONResponse(
    status_code=503,
    content={"message": "Il modello locale non è disponibile."},
)
```

Questo frammento appartiene al ramo che riconosce l'errore, non alla risposta di successo. La risposta di successo con testo resta HTTP 200 e `{"reply": "Testo prodotto dal modello"}`.

**Attenzione a `HTTPException`:** FastAPI normalmente serializza `HTTPException(status_code=503, detail="...")` come `{"detail": "..."}`. Il frontend attuale legge `message`, non `detail`: mostra comunque “Errore HTTP 503”, ma non il testo del dettaglio. Anche gli errori automatici di validazione Pydantic usano normalmente `detail`. Per mostrare il dettaglio senza modificare il frontend, il backend deve produrre il formato `{"message": "..."}` tramite una risposta JSON esplicita o un handler appropriato.

Pydantic non è obbligatorio: con `Request` i controlli e la conversione degli errori in risposte HTTP sono responsabilità della route.

#### Timeout e diagnostica

- Il frontend non impone un timeout alla richiesta chat: attende la risposta o un errore di rete. I timeout del backend, del client del modello o dell'infrastruttura restano separati. Il limite backend di **45 secondi**, se configurato, non viene modificato dalla rimozione del timeout frontend; alla scadenza il backend può restituire HTTP 504.
- Un timeout del client per singolo tentativo non garantisce quel budget complessivo se sono abilitati retry. Non dare per scontata la loro assenza; verifica la configurazione del client.
- Se il browser non riceve alcuna risposta HTTP, il backend non può consegnargli un JSON d'errore: la UI gestisce autonomamente l'errore di rete. Non avviene alcun reinvio automatico dal frontend.
- Nei log del backend conserva tipo dell'eccezione e dettaglio diagnostico; al frontend invia un messaggio comprensibile, senza stack trace, chiavi o configurazioni private.
- Il client del modello deve lavorare senza bloccare l'event loop della route, così l'attesa non blocca polling e STOP.

#### Verifica manuale degli errori

1. Invia una richiesta con un campo `message` valido: verifica HTTP 200 e una risposta `reply` testuale, oppure la sola conferma `ok: true` se il modello non è ancora collegato.
2. Prova JSON malformato e poi un messaggio mancante/vuoto con un client HTTP o `/docs`: il frontend blocca gli invii vuoti normali e non serve rimuovere quel controllo per testare il backend.
3. Con robot fermo e senza inviare comandi di movimento, verifica il caso Ollama non disponibile e il timeout, preferibilmente con risposte controllate nella prova.
4. Controlla nel pannello Network del browser lo status effettivo, il corpo `{"message": "..."}` e il testo mostrato nella chat. Per qualsiasi errore la UI attuale mostra anche la dicitura prudenziale “Ricezione non confermata”, persino quando il backend ha risposto con uno status d'errore: non significa necessariamente che il messaggio non sia arrivato.
