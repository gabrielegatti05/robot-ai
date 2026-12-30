# Robot AI

An experimental project connecting an **Arduino Alvik** robot to a local language model. A web interface allows the user to interact with the system, while the model can request robot actions through MCP tools.

## What it does

- Provides a web interface for chat and manual robot control.
- Sends movement and rotation commands to Alvik over Wi-Fi.
- Reports robot status and battery level.
- Exposes robot operations as MCP tools to a locally running Ollama model.
- Includes experimental support for sequences of movement commands.

## Architecture

```text
Web interface
     │
     ▼
FastAPI backend ── HTTP / Wi-Fi ──► Arduino Alvik
     │                              MicroPython firmware
     │
     └── Local Ollama model ◄──► MCP client and server
                                      │
                                      └──► Robot operations via backend
```

The backend serves the interface and communicates with the robot's HTTP server. The model uses MCP tools to request actions; the backend translates those requests into robot commands.

## Technology

- **Robot and firmware:** Arduino Alvik, MicroPython
- **Backend:** Python, FastAPI, HTTPX
- **Local AI:** Ollama, Model Context Protocol (MCP)
- **Frontend:** HTML, CSS, JavaScript
- **Communication:** HTTP over Wi-Fi

## Project status

This is a personal project under development, built to explore the integration of robotics, web applications and local AI. It is experimental: features and interfaces may change, and the project has not been packaged or validated as a turnkey installation.

## Safety

This software can move a physical robot. Operate it under supervision, in a clear area, and keep a physical way to disconnect power available. Software stop controls and watchdogs are not certified safety systems.

The robot's HTTP server does not authenticate commands. Use it only on a trusted network and do not expose it directly to the Internet. A model response or command acknowledgement does not guarantee that an action was completed safely or correctly.

## License

MIT — see [LICENSE](LICENSE).
