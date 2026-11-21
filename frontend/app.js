"use strict";

/* Contratto HTTP sullo stesso server che serve la pagina:
 * POST /api/forward e POST /api/stop: nessun corpo; risposta {ok, message}.
 * GET /api/status: {connected, state, message}; stati stopped/moving/unknown/error.
 * La UI visualizza il feedback del backend, senza simulare o controllare il moto.
 */
const API = { forward: "/api/forward", stop: "/api/stop", status: "/api/status", chat: "/api/chat" };
const CHAT_TIMEOUT_MS = 60000;
const CHAT_MAX_LENGTH = 4000;
const POLL_MS = 1000;
const STATUS_TIMEOUT_MS = 2500;
const COMMAND_TIMEOUT_MS = 5000;
const STALE_MS = 3500;
const STATES = { stopped: "Fermo", moving: "In movimento", unknown: "Stato sconosciuto", error: "Errore" };
const dom = Object.fromEntries([
  "backend-badge", "backend-label", "robot-badge", "robot-state", "robot-message",
  "status-light", "feedback-age", "forward-button", "stop-button", "forward-hint",
  "last-command", "command-result", "events-empty", "event-list",
  "chat-form", "chat-log", "chat-empty", "chat-input", "chat-send", "chat-status",
].map(id => [id, document.getElementById(id)]));

let status = null;
let lastFeedback = 0;
let statusRequest = null;
let statusGeneration = 0;
let commandGeneration = 0;
let commandPending = false;
let awaitingStatus = false;
let backendAvailable = null;

function addEvent(message) {
  const row = document.createElement("li");
  const time = document.createElement("time");
  const now = new Date();
  time.dateTime = now.toISOString();
  time.textContent = now.toLocaleTimeString("it-IT", { hour12: false });
  const text = document.createElement("span");
  // Le risposte esterne sono testo, mai markup HTML eseguibile.
  text.textContent = message;
  row.append(time, text);
  dom["event-list"].prepend(row);
  while (dom["event-list"].children.length > 12) dom["event-list"].lastElementChild.remove();
  dom["events-empty"].hidden = true;
}

function setBackend(available) {
  if (backendAvailable !== available) {
    addEvent(available ? "Servizio backend disponibile." : "Feedback del backend non disponibile.");
  }
  backendAvailable = available;
  dom["backend-label"].textContent = available ? "Backend disponibile" : "Backend non disponibile";
  dom["backend-badge"].dataset.tone = available ? "good" : "error";
}

function renderStatus() {
  const fresh = status !== null && performance.now() - lastFeedback <= STALE_MS;
  const connected = fresh && status.connected;
  const state = connected ? status.state : "unknown";
  dom["robot-state"].textContent = STATES[state];
  dom["robot-message"].textContent = fresh ? status.message : "Nessun feedback recente: stato del robot non verificabile.";
  dom["robot-badge"].textContent = connected ? "Alvik collegato" : "Collegamento non verificato";
  const tone = connected ? (state === "error" ? "error" : state === "unknown" ? "warning" : "good") : "warning";
  dom["robot-badge"].dataset.tone = tone;
  dom["status-light"].dataset.tone = tone;
  dom["forward-button"].disabled = !connected || state !== "stopped" || commandPending || awaitingStatus;
  dom["forward-hint"].textContent = commandPending ? "Richiesta in corso. STOP resta disponibile." :
    awaitingStatus ? "In attesa dello stato aggiornato dopo il comando." :
      "Avanti si abilita quando Alvik risulta collegato e fermo.";
  dom["feedback-age"].textContent = lastFeedback ?
    `Ultimo feedback valido: ${Math.floor((performance.now() - lastFeedback) / 1000)} s fa` : "Nessun feedback ricevuto";
}

/* Le richieste hanno scadenza nel browser, senza retry dei comandi.
 * Un timeout o un abort non annullano un comando già ricevuto dal backend.
 */
async function requestJson(url, { method = "GET", timeoutMs, controller = new AbortController() }) {
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url, {
      method, signal: controller.signal, cache: "no-store",
      credentials: "same-origin", headers: { Accept: "application/json" },
    });
    const data = await response.json();
    if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error("Risposta JSON non valida.");
    return { response, data };
  } finally {
    clearTimeout(timeout);
  }
}

// Scarta le letture avviate prima del termine del comando, evitando feedback obsoleto.
function invalidateStatusRequest() {
  statusGeneration += 1;
  if (statusRequest) statusRequest.abort();
  statusRequest = null;
}

async function pollStatus() {
  if (statusRequest || location.protocol === "file:") return;
  const generation = ++statusGeneration;
  const controller = new AbortController();
  statusRequest = controller;
  try {
    const { response, data } = await requestJson(API.status, { timeoutMs: STATUS_TIMEOUT_MS, controller });
    if (generation !== statusGeneration) return;
    if (!response.ok || typeof data.connected !== "boolean" ||
        !Object.hasOwn(STATES, data.state) || typeof data.message !== "string") {
      throw new Error("Stato ricevuto non valido.");
    }
    const previousState = status?.state;
    const previousConnection = status?.connected;
    status = data;
    lastFeedback = performance.now();
    awaitingStatus = false;
    setBackend(true);
    if (previousState !== data.state || previousConnection !== data.connected) {
      addEvent(data.connected ? `Alvik: ${STATES[data.state]}.` : "Collegamento con Alvik non verificato.");
    }
  } catch (error) {
    if (generation !== statusGeneration) return;
    status = null;
    setBackend(false);
  } finally {
    if (generation === statusGeneration) {
      statusRequest = null;
      renderStatus();
    }
  }
}

async function sendCommand(action) {
  if (location.protocol === "file:") {
    showCommandResult("Comando non inviato: pagina non collegata al servizio HTTP.", true);
    return;
  }
  if (action === "forward" && dom["forward-button"].disabled) return;
  // STOP avvia una propria richiesta: non attende e non dipende da quella di Avanti.
  const generation = ++commandGeneration;
  const label = action === "forward" ? "Avanti" : "STOP";
  commandPending = true;
  dom["last-command"].textContent = label;
  showCommandResult(`${label}: invio in corso…`);
  addEvent(`${label}: richiesta inviata.`);
  renderStatus();
  try {
    const { response, data } = await requestJson(API[action], { method: "POST", timeoutMs: COMMAND_TIMEOUT_MS });
    if (generation !== commandGeneration) return;
    if (typeof data.ok !== "boolean" || typeof data.message !== "string") throw new Error("Risposta non valida.");
    if (response.ok && data.ok) {
      showCommandResult(`Ricevuto dal backend: ${data.message}`);
      addEvent(`${label}: ricevuto dal backend. ${data.message}`);
    } else {
      showCommandResult(`Non accettato: ${data.message}`, true);
      addEvent(`${label}: non accettato. ${data.message}`);
    }
  } catch (error) {
    if (generation !== commandGeneration) return;
    // Nessuna risposta non significa né rifiuto certo né arresto del robot.
    showCommandResult(`${label}: esito sconosciuto. Nessuna conferma valida dal backend.`, true);
    addEvent(`${label}: errore o timeout, esito non verificato.`);
  } finally {
    // Le risposte precedenti non sovrascrivono quella di uno STOP più recente.
    if (generation === commandGeneration) {
      commandPending = false;
      awaitingStatus = true;
      invalidateStatusRequest();
      renderStatus();
      void pollStatus();
    }
  }
}

function showCommandResult(message, error = false) {
  dom["command-result"].textContent = message;
  dom["command-result"].parentElement.dataset.tone = error ? "error" : "neutral";
}

// La chat usa una richiesta e uno stato separati dai comandi e dal polling.
let chatPending = false;

function renderChat() {
  const message = dom["chat-input"].value.trim();
  dom["chat-send"].disabled = chatPending || !message || message.length > CHAT_MAX_LENGTH || location.protocol === "file:";
  dom["chat-send"].textContent = chatPending ? "Invio…" : "Invia";
  dom["chat-form"].setAttribute("aria-busy", String(chatPending));
}

function appendChatMessage(label, message, tone = "neutral") {
  const row = document.createElement("div");
  row.className = "chat-message";
  row.dataset.tone = tone;
  const author = document.createElement("strong");
  author.className = "chat-author";
  author.textContent = label;
  const text = document.createElement("p");
  text.textContent = message;
  row.append(author, text);
  dom["chat-empty"].hidden = true;
  dom["chat-log"].append(row);
  dom["chat-log"].scrollTop = dom["chat-log"].scrollHeight;
  return row;
}

function showChatStatus(message, error = false) {
  dom["chat-status"].textContent = message;
  dom["chat-status"].dataset.tone = error ? "error" : "neutral";
}

async function sendChat() {
  const draft = dom["chat-input"].value;
  const message = draft.trim();
  if (chatPending || !message || message.length > CHAT_MAX_LENGTH) return;
  if (location.protocol === "file:") {
    showChatStatus("Messaggio non inviato: apri la pagina dal servizio HTTP.", true);
    return;
  }
  chatPending = true;
  const row = appendChatMessage("Tu", message, "user");
  const delivery = document.createElement("span");
  delivery.className = "chat-delivery";
  delivery.textContent = "In attesa di conferma…";
  row.append(delivery);
  dom["chat-input"].value = "";
  renderChat();
  showChatStatus("In attesa del backend… I comandi manuali restano disponibili.");
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), CHAT_TIMEOUT_MS);
  try {
    const response = await fetch(API.chat, {
      method: "POST", signal: controller.signal, cache: "no-store", credentials: "same-origin",
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    let data = null;
    try { data = await response.json(); } catch { /* La validità della risposta viene verificata sotto. */ }
    const validObject = data !== null && typeof data === "object" && !Array.isArray(data);
    if (!response.ok) {
      const detail = validObject && typeof data.message === "string" ? ` ${data.message}` : "";
      throw new Error(`Errore HTTP ${response.status}.${detail}`);
    }
    if (!validObject || (data.ok !== undefined && data.ok !== true) ||
        (data.reply !== undefined && (typeof data.reply !== "string" || !data.reply.trim())) ||
        (data.message !== undefined && typeof data.message !== "string") ||
        (data.reply === undefined && data.ok !== true)) {
      throw new Error("Risposta del backend non valida.");
    }
    delivery.textContent = "Ricevuto dal backend";
    if (typeof data.reply === "string") appendChatMessage("Backend", data.reply);
    showChatStatus(typeof data.message === "string" && data.message.trim() ? data.message : "Messaggio ricevuto dal backend.");
  } catch (error) {
    row.dataset.tone = "error";
    delivery.textContent = "Ricezione non confermata";
    const detail = error.name === "AbortError" ? "Timeout dopo 60 secondi." : error.message;
    showChatStatus(`${detail} Ricezione non confermata; nessun reinvio automatico.`, true);
    // Una nuova bozza scritta durante l'attesa non viene sovrascritta.
    if (!dom["chat-input"].value) dom["chat-input"].value = draft;
  } finally {
    clearTimeout(timeout);
    chatPending = false;
    renderChat();
  }
}

dom["chat-form"].addEventListener("submit", event => {
  event.preventDefault();
  void sendChat();
});
dom["chat-input"].addEventListener("input", renderChat);
dom["chat-input"].addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    void sendChat();
  }
});
if (location.protocol === "file:") showChatStatus("Chat non disponibile da file locale: apri la pagina dal servizio HTTP.", true);
renderChat();

dom["forward-button"].addEventListener("click", () => void sendCommand("forward"));
dom["stop-button"].addEventListener("click", () => void sendCommand("stop"));

if (location.protocol === "file:") {
  setBackend(false);
  showCommandResult("Pagina aperta come file locale: nessun servizio HTTP collegato.");
} else {
  void pollStatus();
  setInterval(() => void pollStatus(), POLL_MS);
}
// Il controllo di freschezza è indipendente dalla conclusione delle richieste HTTP.
setInterval(renderStatus, 250);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) { renderStatus(); void pollStatus(); }
});
renderStatus();
