================================================================================
  SMSC SIMULATOR — Installation, Configuration & Usage Guide
================================================================================

A lightweight SMPP v3.4 SMSC simulator for testing ESME applications locally.
No real SMSC or telecom connection required.

--------------------------------------------------------------------------------
  WHAT IT DOES
--------------------------------------------------------------------------------

  - Acts as a fake SMSC that your ESME can connect to via SMPP protocol
  - Accepts bind_transmitter, bind_receiver, bind_transceiver from any ESME
  - Receives submit_sm (SMS from ESME) and logs them in the web dashboard
  - Sends deliver_sm (SMS to ESME) via the web dashboard
  - Provides a browser-based dashboard with 4 tabs: Info, Send SMS, Messages, Config
  - Stores up to 1000 messages in data/messages.json (persists across restarts)
  - Logs all activity to console and logs/simulator.log

--------------------------------------------------------------------------------
  REQUIREMENTS
--------------------------------------------------------------------------------

  - Python 3.12 or higher
  - pip
  - Internet access for initial package install (or pre-downloaded .whl files)

  Dependencies (auto-installed via requirements.txt):
    fastapi==0.63.0
    uvicorn==0.13.4
    PyYAML==5.4.1

--------------------------------------------------------------------------------
  PROJECT STRUCTURE
--------------------------------------------------------------------------------

  smsc_simulator/
  |
  +-- main.py              Entry point. Starts both SMPP and Web servers.
  +-- smpp_server.py       SMPP v3.4 TCP server (pure asyncio, no external lib)
  +-- session_manager.py   Tracks active ESME sessions
  +-- web_ui.py            FastAPI web server + REST API endpoints
  +-- models.py            Message dataclass + JSON persistence
  +-- config.py            YAML config loader
  +-- logger.py            Rotating file + console logger
  +-- config.yaml          Main configuration file (edit this)
  +-- requirements.txt     Python dependencies
  +-- test_esme.py         Built-in ESME test client (no extra install needed)
  +-- README.txt           This file
  |
  +-- templates/
  |   +-- index.html       Single-page web dashboard (4 tabs)
  |
  +-- static/
  |   +-- style.css        Dashboard styling
  |   +-- app.js           Dashboard JavaScript (vanilla, no framework)
  |
  +-- data/
  |   +-- messages.json    Persisted message store (auto-created)
  |
  +-- logs/
      +-- simulator.log    Rotating log file (auto-created)

--------------------------------------------------------------------------------
  INSTALLATION — LINUX / macOS
--------------------------------------------------------------------------------

  Step 1: Navigate to the project folder
    cd /path/to/smsc_simulator

  Step 2: Create a virtual environment
    python3 -m venv venv

  Step 3: Activate the virtual environment
    source venv/bin/activate

  Step 4: Install dependencies
    pip install -r requirements.txt

--------------------------------------------------------------------------------
  INSTALLATION — WINDOWS
--------------------------------------------------------------------------------

  Step 1: Open Command Prompt and navigate to the project folder
    cd C:\path\to\smsc_simulator

  Step 2: Create a virtual environment
    python -m venv venv

  Step 3: Activate the virtual environment
    venv\Scripts\activate

  Step 4: Install dependencies
    pip install -r requirements.txt

--------------------------------------------------------------------------------
  OFFLINE INSTALLATION (no internet on target server)
--------------------------------------------------------------------------------

  On a machine WITH internet (same OS and Python version):

    pip download \
      --python-version 3.12 \
      --platform manylinux2014_x86_64 \
      --abi cp312 \
      --only-binary=:all: \
      -d ./wheels \
      "fastapi==0.63.0" \
      "uvicorn==0.13.4" \
      "PyYAML==5.4.1"

  Copy the ./wheels folder to the target server, then:

    pip install --no-index --find-links=./wheels fastapi uvicorn PyYAML

--------------------------------------------------------------------------------
  CONFIGURATION — config.yaml
--------------------------------------------------------------------------------

  Edit config.yaml before starting the simulator:

    smpp:
      host: 0.0.0.0        # Listen on all interfaces (use 127.0.0.1 for local only)
      port: 2775           # Standard SMPP port

    web:
      host: 0.0.0.0        # Web UI listen address
      port: 8080           # Web UI port

    users:
      - system_id: testclient
        password: password123
      - system_id: anotheruser   # Add more users here
        password: secret456

    logging:
      level: INFO          # DEBUG | INFO | WARNING | ERROR

  NOTE: You can also add/remove credentials live from the web UI Config tab
        without restarting the simulator.

--------------------------------------------------------------------------------
  RUNNING THE SIMULATOR
--------------------------------------------------------------------------------

  Make sure the virtual environment is activated, then:

    python main.py

  You will see output like:

    2026-06-19 10:00:00 [INFO] main: Starting SMSC Simulator
    2026-06-19 10:00:00 [INFO] main: SMPP  -> 0.0.0.0:2775
    2026-06-19 10:00:00 [INFO] main: Web   -> http://localhost:8080
    2026-06-19 10:00:00 [INFO] smpp_server: SMPP server listening on ('0.0.0.0', 2775)
    2026-06-19 10:00:00 [INFO] main: Both servers running. Press Ctrl+C to stop.

  To stop: press Ctrl+C

--------------------------------------------------------------------------------
  ACCESSING THE WEB DASHBOARD
--------------------------------------------------------------------------------

  Open a browser and go to:

    http://localhost:8080         (if running locally)
    http://<server-ip>:8080       (if running on a remote server)

  The dashboard has 4 tabs:

  [ Info ]
    - Shows SMPP server status, uptime, connected session count, total messages
    - Lists all currently connected ESME sessions with their bind type and IP

  [ Send SMS ]
    - Select a connected ESME session from the dropdown
    - Enter Source Address, Destination Address, and Message text
    - Click "Send SMS" to push a deliver_sm PDU to the ESME
    - NOTE: The target session must be bound as RX or TRX to receive deliver_sm
            A TX-only (bind_transmitter) session cannot receive messages

  [ Messages ]
    - Shows all messages (MO = received from ESME, MT = sent by simulator)
    - MO label = submit_sm received from ESME (shown in blue)
    - MT label = deliver_sm sent by simulator to ESME (shown in yellow)
    - Columns: Dir, Date & Time, System ID, Source, Destination, Message, Msg ID
    - Filter by direction: ALL / MO / MT buttons
    - Search across all fields (source, destination, text, msg ID, timestamp)
    - Paginated: 50 messages per page
    - "Clear All" button removes all stored messages
    - Auto-refreshes every 5 seconds

  [ Config ]
    - View all currently configured ESME credentials
    - Add new credentials (system_id + password) — effective immediately
    - Remove credentials — effective immediately
    - No restart needed for credential changes

--------------------------------------------------------------------------------
  CONFIGURING YOUR ESME TO CONNECT
--------------------------------------------------------------------------------

  Point your ESME application to these settings:

    Host (SMSC IP)  : <server-ip> or localhost
    Port            : 2775
    System ID       : testclient        (or any user from config.yaml)
    Password        : password123       (matching password)
    Bind Type       : bind_transceiver  (recommended — allows send + receive)
                      bind_transmitter  (send only — cannot receive deliver_sm)
                      bind_receiver     (receive only)

  The simulator authenticates against the in-memory credential store which is
  loaded from config.yaml on startup and can be modified live from the Config tab.

--------------------------------------------------------------------------------
  SUPPORTED SMPP PDUs
--------------------------------------------------------------------------------

  PDU                     Direction
  ----------------------  -------------------
  bind_transmitter        ESME → SMSC
  bind_receiver           ESME → SMSC
  bind_transceiver        ESME → SMSC
  enquire_link            ESME → SMSC (auto-replied)
  unbind                  ESME → SMSC (graceful close)
  submit_sm               ESME → SMSC (SMS from ESME)
  deliver_sm              SMSC → ESME (SMS from simulator)
  generic_nack            SMSC → ESME (unknown PDU response)

  All other PDUs receive generic_nack with ESME_RINVCMDID (0x00000003).

  SMPP version: 3.4
  Data coding:  ASCII/Latin-1 (data_coding=0) for deliver_sm outbound
                ASCII and UCS-2 (data_coding=8) supported for inbound submit_sm

--------------------------------------------------------------------------------
  TESTING WITH THE BUILT-IN ESME TEST CLIENT
--------------------------------------------------------------------------------

  test_esme.py is a zero-dependency test client included in the project.
  No extra packages required — uses Python standard library only.

  Basic usage (send 1 SMS):
    python test_esme.py

  Send multiple SMS:
    python test_esme.py --count 5

  Custom host and credentials:
    python test_esme.py --host 192.168.1.100 --port 2775 \
                        --system-id testclient --password password123

  Custom source/destination/message:
    python test_esme.py --src 94770000000 --dst 94771111111 \
                        --message "Hello SMSC"

  Stay connected and receive deliver_sm from simulator (listen mode):
    python test_esme.py --listen

  All options:
    --host        SMSC hostname or IP   (default: 127.0.0.1)
    --port        SMSC port             (default: 2775)
    --system-id   ESME system ID        (default: testclient)
    --password    ESME password         (default: password123)
    --src         Source address        (default: 94770000000)
    --dst         Destination address   (default: 94771111111)
    --message     Message text          (default: auto-generated with timestamp)
    --count       Number of SMS         (default: 1)
    --listen      Stay open for MTs     (default: off)

--------------------------------------------------------------------------------
  REST API ENDPOINTS
--------------------------------------------------------------------------------

  GET  /api/status
       Returns server uptime, connected session count, total message count.

  GET  /api/sessions
       Returns list of active ESME sessions.

  GET  /api/messages?page=1&page_size=50&direction=MO
       Returns paginated messages.
       direction: MO (submit_sm) | MT (deliver_sm) | omit for all

  DELETE /api/messages
       Clears all stored messages.

  POST /api/send
       Sends deliver_sm to an ESME session.
       Body: { "session_id": 1, "source": "...", "destination": "...", "message": "..." }

  GET  /api/credentials
       Returns list of configured ESME credentials.

  POST /api/credentials
       Adds a new credential.
       Body: { "system_id": "newclient", "password": "secret" }

  DELETE /api/credentials/{system_id}
       Removes a credential by system_id.

  API docs (auto-generated by FastAPI):
    http://localhost:8080/docs

--------------------------------------------------------------------------------
  MESSAGE STORAGE
--------------------------------------------------------------------------------

  Messages stored in:  data/messages.json
  Maximum stored:      1000 messages (oldest dropped when limit reached)
  Persistence:         Survives simulator restarts (loaded on startup)
  Fields per message:  timestamp, source, destination, text, message_id,
                       sequence, direction (MO/MT), system_id

--------------------------------------------------------------------------------
  LOGGING
--------------------------------------------------------------------------------

  Logs write to:
    - Console (stdout)
    - logs/simulator.log  (rotating, max 5 MB per file, 3 backups kept)

  Log level set in config.yaml under logging.level:
    DEBUG   — all PDU detail, session events, auth checks
    INFO    — connections, binds, submit_sm, deliver_sm, unbinds  (recommended)
    WARNING — auth failures only
    ERROR   — only errors and exceptions

--------------------------------------------------------------------------------
  COMMON ISSUES
--------------------------------------------------------------------------------

  Problem : ESME cannot connect
  Fix     : Check firewall allows port 2775. Verify host/port in ESME config.

  Problem : Bind fails with "invalid system_id" or "invalid password"
  Fix     : Check credentials in config.yaml or add via Config tab in web UI.

  Problem : deliver_sm not received by ESME
  Fix     : Ensure ESME is bound as RX or TRX (not TX-only).

  Problem : Web UI not loading
  Fix     : Check port 8080 is not in use. Verify simulator started without errors.

  Problem : "No module named 'fastapi'"
  Fix     : Virtual environment not activated. Run: source venv/bin/activate (Linux)
            or venv\Scripts\activate (Windows), then pip install -r requirements.txt

  Problem : Port already in use
  Fix     : Change port in config.yaml (smpp.port or web.port).
            Or kill the existing process: lsof -i :2775 (Linux) / netstat -ano (Windows)

--------------------------------------------------------------------------------
  SECURITY NOTES
--------------------------------------------------------------------------------

  This simulator is designed for LOCAL DEVELOPMENT and TESTING only.
  - No TLS/SSL encryption on SMPP or HTTP
  - No rate limiting or brute-force protection
  - Credentials stored in plain text in config.yaml
  - Do NOT expose ports 2775 or 8080 to the public internet

================================================================================
  DEFAULT CREDENTIALS
================================================================================

  System ID : testclient
  Password  : password123
  SMPP Port : 2775
  Web UI    : http://localhost:8080

================================================================================
