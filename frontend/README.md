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
