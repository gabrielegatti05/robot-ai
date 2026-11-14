"""Interfaccia web NiceGUI per visualizzare lo stato e richiedere due azioni.

AlvikPanel contiene i componenti grafici e lo stato della singola pagina.
build_frontend riceve le callback on_forward e on_stop, invocate dai pulsanti.
set_status aggiorna la rappresentazione del robot con dati esterni;
set_command_result mostra un messaggio e lo aggiunge al registro eventi.

Il modulo non comunica con Alvik, non legge sensori e non controlla motori.
La ricezione dello stato, la sua validità e l'esecuzione delle azioni sono
esterne alla vista. L'avvio autonomo mostra una pagina senza callback collegate.
"""

from collections.abc import Callable
from datetime import datetime
import inspect
from typing import Any

from nicegui import ui

# Stili della pagina: tema scuro, schede, pulsanti e layout mobile sotto i 600 px.
CSS = '''
:root { color-scheme: dark; }
body { background: #0b1018; color: #e7edf7; font-family: system-ui, sans-serif; }
.shell { width: min(100%, 1060px); margin: 0 auto; padding: 36px 24px 24px; gap: 24px; }
.eyebrow { color: #8293ae; font-size: 11px; letter-spacing: .18em; font-weight: 700; }
.headline { font-size: clamp(27px, 5vw, 38px); font-weight: 750; letter-spacing: -.04em; }
.muted { color: #91a1ba; }
.panel { background: #121b28; border: 1px solid #243147; border-radius: 20px;
  box-shadow: none; padding: 26px; gap: 18px; }
.status-value { font-size: 34px; font-weight: 700; letter-spacing: -.035em; }
.pill { border: 1px solid #38425a; border-radius: 30px; padding: 7px 12px;
  font-size: 11px; letter-spacing: .07em; font-weight: 700; }
.mode { color: #f5cf84; background: #33291b; border-color: #69522b; }
.commands { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; width: 100%; }
.command { height: 100px; border-radius: 15px; font-size: 19px; font-weight: 750; letter-spacing: .05em; }
.forward { background: #8ce9ce !important; color: #10251f !important; }
.stop { background: #dc495d !important; color: #fff !important; border: 1px solid #fa7486; }
.log-row { width: 100%; padding: 12px 0; border-bottom: 1px solid #243147; gap: 14px; flex-wrap: nowrap; }
.log-time { font-family: monospace; color: #8293ae; font-size: 12px; padding-top: 2px; }
.footer { font-size: 12px; color: #75859e; }
.q-expansion-item { background: transparent; }
.q-btn:focus-visible { outline: 3px solid white; outline-offset: 4px; }
@media (max-width: 600px) {
  .shell { padding: 22px 16px; gap: 18px; }
  .panel { padding: 20px; border-radius: 16px; }
  .commands { grid-template-columns: 1fr; gap: 12px; }
  .command { height: 78px; }
}
'''


class AlvikPanel:
    """Vista di una pagina browser, con callback opzionali per Avanti e STOP.

    Le callback non ricevono argomenti. Il loro valore di ritorno non viene
    visualizzato: se è awaitable viene atteso, altrimenti la chiamata termina
    subito. Il termine della callback non dimostra l'esecuzione sul robot.
    """

    def __init__(self, on_forward: Callable[[], Any] | None = None,
                 on_stop: Callable[[], Any] | None = None) -> None:
        """Memorizza le callback, inizializza lo stato grafico e costruisce la pagina."""
        self.on_forward = on_forward
        self.on_stop = on_stop
        # Stato visualizzato: inizialmente il collegamento e il moto sono ignoti.
        self.connected = False
        self.state = 'unknown'
        # pending blocca altri click su Avanti mentre la callback è in corso.
        self.pending = False
        # Identifica l'ultima richiesta UI; non annulla comandi nel backend.
        self.generation = 0
        # Registro locale alla pagina, non persistente né condiviso tra browser.
        self.events: list[tuple[str, str]] = []
        self._build()

    def _build(self) -> None:
        """Crea layout e componenti e conserva i riferimenti alle etichette aggiornabili."""
        ui.dark_mode().enable()
        ui.add_css(CSS)
        with ui.column().classes('shell'):
            with ui.row().classes('w-full items-center justify-between gap-4'):
                with ui.column().classes('gap-1'):
                    ui.label('ROBOT-AI / CONTROL PANEL').classes('eyebrow')
                    ui.label('Alvik Control').classes('headline')
                self.mode = ui.label('BACKEND NON COLLEGATO').classes('pill mode')
            ui.label('Controllo manuale, un comando alla volta.').classes('muted')
            # La scheda stato viene aggiornata soltanto tramite set_status().
            with ui.card().classes('panel w-full'):
                with ui.row().classes('w-full justify-between items-center gap-3'):
                    ui.label('STATO DEL ROBOT').classes('eyebrow')
                    self.connection = ui.label('NON VERIFICATO').classes('pill')
                self.state_label = ui.label('Stato sconosciuto').classes('status-value').props('role=status aria-live=polite')
                self.reason = ui.label('In attesa del collegamento al tuo backend.').classes('muted')
                self.feedback = ui.label('Nessuno stato ricevuto.').classes('text-xs muted')
            with ui.card().classes('panel w-full'):
                ui.label('COMANDI MANUALI').classes('eyebrow')
                with ui.element('div').classes('commands'):
                    # I pulsanti selezionano una callback, non inviano messaggi al robot.
                    self.forward_button = ui.button('AVANTI', color=None,
                        on_click=lambda: self._handle_click('forward')).classes('command forward').props('unelevated')
                    self.forward_button.disable()
                    # STOP rimane cliccabile anche se Avanti è bloccato o disconnesso.
                    ui.button('STOP', color=None,
                        on_click=lambda: self._handle_click('stop')).classes('command stop').props('unelevated')
                ui.label('Avanti si abilita quando il backend comunica uno stato fermo e collegato.').classes('text-xs muted')
                with ui.row().classes('w-full gap-3 items-baseline'):
                    ui.label('Ultimo comando').classes('text-sm muted')
                    self.last_command = ui.label('Nessuno').classes('font-bold')
                self.command_result = ui.label('Solo interfaccia: nessun comando viene inviato ad Alvik.').classes('text-sm').props('role=status aria-live=polite')
            with ui.card().classes('panel w-full'):
                ui.label('REGISTRO EVENTI').classes('eyebrow')
                self._event_list()
            ui.label('Interfaccia locale · Backend da collegare · Nessuna AI attiva').classes('footer')

    @ui.refreshable
    def _event_list(self) -> None:
        """Disegna gli eventi dal più recente; refresh() ricostruisce questa sola sezione."""
        if not self.events:
            ui.label('Gli eventi di questa pagina appariranno qui.').classes('muted')
        for timestamp, message in self.events:
            with ui.row().classes('log-row'):
                ui.label(timestamp).classes('log-time')
                ui.label(message).classes('text-sm')

    def _add_event(self, message: str) -> None:
        """Aggiunge l'ora locale al messaggio e conserva gli ultimi dodici eventi."""
        self.events.insert(0, (datetime.now().strftime('%H:%M:%S'), message))
        del self.events[12:]
        self._event_list.refresh()

    def _update_button(self) -> None:
        """Abilita Avanti solo con callback presente, stato fermo, connessione e nessuna attesa."""
        self.forward_button.set_enabled(self.connected and self.state == 'stopped'
                                        and self.on_forward is not None and not self.pending)

    def set_status(self, *, connected: bool, state: str = 'unknown',
                   reason: str = '', mode: str = 'ROBOT REALE') -> None:
        """Aggiorna badge, stato, dettaglio, ora di aggiornamento e disponibilità di Avanti.

        connected rappresenta la disponibilità comunicata dall'esterno;
        questa vista non rileva disconnessioni e non applica scadenze autonome.
        state accetta stopped, moving, unknown o error: altri valori diventano
        unknown. Con connected=False l'etichetta mostra sempre stato sconosciuto.
        reason è il dettaglio testuale e mode è il testo del badge di modalità,
        predefinito a ROBOT REALE; il badge non verifica il tipo di collegamento.
        L'ora mostrata è quella dell'aggiornamento UI, non della misura sul robot.
        Il metodo non avvia azioni e non effettua richieste di rete.
        """
        names = {'stopped': 'Fermo', 'moving': 'In movimento',
                 'unknown': 'Stato sconosciuto', 'error': 'Errore'}
        self.connected = connected
        self.state = state if state in names else 'unknown'
        self.mode.set_text(mode)
        self.connection.set_text('COLLEGATO' if connected else 'DISCONNESSO / NON VERIFICATO')
        self.connection.style('color: #8ce9ce' if connected else 'color: #f5cf84')
        self.state_label.set_text(names[self.state] if connected else 'Stato sconosciuto')
        self.reason.set_text(reason or 'Nessun dettaglio fornito dal backend.')
        self.feedback.set_text(datetime.now().strftime('Stato aggiornato alle %H:%M:%S'))
        self._update_button()

    def set_command_result(self, message: str) -> None:
        """Mostra il messaggio sotto i pulsanti e lo registra, senza modificare lo stato motori.

        È usato sia dalla gestione dei click sia per esiti comunicati dall'esterno.
        """
        self.command_result.set_text(message)
        self._add_event(message)

    async def _handle_click(self, action: str) -> None:
        """Gestisce il click, richiama la callback e rappresenta attesa o errore nella UI."""
        # Il controllo replica il blocco grafico di Avanti; STOP non usa questo filtro.
        if action == 'forward' and (not self.connected or self.state != 'stopped' or self.pending):
            return
        callback = self.on_forward if action == 'forward' else self.on_stop
        label = 'Avanti' if action == 'forward' else 'STOP'
        self.generation += 1
        generation = self.generation
        self.last_command.set_text(label)
        if callback is None:
            # Senza callback si aggiorna soltanto la pagina: nessun comando è eseguito.
            self.pending = False
            self.set_command_result(f'{label}: nessuna funzione backend collegata. Comando non inviato.')
            self._update_button()
            return
        self.pending = True
        self.set_command_result(f'{label}: richiesta passata alla callback backend.')
        self._update_button()
        try:
            # La callback sincrona gira nell'event loop della UI; un risultato
            # awaitable viene atteso senza introdurre trasporto o timeout propri.
            result = callback()
            if inspect.isawaitable(result):
                await result
            if generation == self.generation:
                # Una risposta precedente non sovrascrive l'esito di un click più recente.
                self.command_result.set_text('Callback terminata. Lo stato del robot va aggiornato dal backend.')
        except Exception:
            # L'errore riguarda la callback: non prova che il robot sia fermo.
            if generation == self.generation:
                self.set_command_result(f'{label}: errore nella callback. Esito del comando non verificato.')
        finally:
            # Solo l'ultima richiesta può rimuovere il blocco grafico di Avanti.
            if generation == self.generation:
                self.pending = False
                self._update_button()


def build_frontend(on_forward: Callable[[], Any] | None = None,
                   on_stop: Callable[[], Any] | None = None) -> AlvikPanel:
    """Crea la vista nel contesto pagina NiceGUI e restituisce l'istanza AlvikPanel.

    on_forward corrisponde ad Avanti; on_stop corrisponde a STOP. Entrambe sono
    opzionali. L'istanza espone set_status e set_command_result come punti di
    ingresso per gli aggiornamenti esterni. Ogni chiamata crea una vista distinta.
    """
    return AlvikPanel(on_forward=on_forward, on_stop=on_stop)


if __name__ in {'__main__', '__mp_main__'}:
    # L'avvio diretto serve la pagina su localhost senza collegare un backend.
    @ui.page('/')
    def index() -> None:
        build_frontend()

    ui.run(host='127.0.0.1', port=8080, title='Alvik Control',
           favicon='🤖', reload=False, show=False)
