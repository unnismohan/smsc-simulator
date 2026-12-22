# SMSC Simulator

Lightweight **SMPP v3.4 SMSC simulator** with a web dashboard. Test your ESME application locally without access to a real SMSC.

- Pure-asyncio SMPP server, no external SMPP library
- FastAPI web UI (vanilla HTML/CSS/JS, no Node.js)
- Live credential management, message search, pagination
- Built-in zero-dependency ESME test client

**Docs site:** see the GitHub Pages site for this repository (Settings → Pages).

## Features

| Area | Details |
|------|---------|
| SMPP PDUs | `bind_transmitter`, `bind_receiver`, `bind_transceiver`, `enquire_link`, `unbind`, `submit_sm`, `deliver_sm` |
| Dashboard tabs | **Info**, **Send SMS**, **Messages**, **Config** |
| Messages | MO/MT filter, search, pagination (50/page), clear all, system ID column |
| Storage | Last 1000 messages kept in memory and persisted to `data/messages.json` |
| Credentials | Defined in `config.yaml`, add/remove live from the Config tab (no restart) |
| Logging | Console + rotating `logs/simulator.log` (5 MB x 3) |

## Quick start

Requires Python 3.12.

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

- SMPP server: `0.0.0.0:2775`
- Web UI: <http://localhost:8080>

## Connect your ESME

| Setting | Value |
|---------|-------|
| Host | `localhost` (or server IP) |
| Port | `2775` |
| System ID | `testclient` |
| Password | `password123` |
| Bind type | `bind_transceiver` recommended (TX cannot receive `deliver_sm`) |

Bind type is chosen by the ESME in the bind PDU, not in the credential.

## Test client

```bash
python test_esme.py                                  # bind + 1 submit_sm
python test_esme.py --count 5                        # 5 messages
python test_esme.py --listen                         # stay bound, receive deliver_sm
python test_esme.py --host 10.0.0.5 --system-id testclient --password password123
```

## Configuration

`config.yaml`:

```yaml
smpp:
  host: 0.0.0.0
  port: 2775
web:
  host: 0.0.0.0
  port: 8080
users:
  - system_id: testclient
    password: password123
logging:
  level: INFO
```

## REST API

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/status` | uptime, sessions, message count |
| GET | `/api/sessions` | active sessions |
| GET | `/api/messages?page=1&page_size=50&direction=MO` | paginated messages |
| DELETE | `/api/messages` | clear all messages |
| POST | `/api/send` | send `deliver_sm` to a session |
| GET/POST | `/api/credentials` | list / add credential |
| DELETE | `/api/credentials/{system_id}` | remove credential |

Interactive docs at `/docs`.

`POST /api/send` body:

```json
{ "session_id": 1, "source": "94770000000", "destination": "94771111111", "message": "Hello" }
```

## Project layout

```
main.py             entry point (SMPP + web in one event loop)
smpp_server.py      SMPP PDU encode/decode + connection handler
session_manager.py  active ESME sessions
web_ui.py           FastAPI app + REST API
models.py           message store + persistence
config.py           YAML loader
logger.py           rotating logger
test_esme.py        ESME test client
templates/ static/  dashboard
docs/               GitHub Pages site
```

## Offline install

```bash
pip download --python-version 3.12 --platform manylinux2014_x86_64 --abi cp312 \
  --only-binary=:all: -d ./wheels -r requirements.txt
pip install --no-index --find-links=./wheels -r requirements.txt
```

## Security

For local development and testing only: no TLS, plain-text credentials, no rate limiting. Do not expose ports 2775/8080 to the internet.

## Limitations

ASCII text for outbound `deliver_sm`; no delivery receipts; no `query_sm`/`cancel_sm`/`data_sm`.
