import asyncio
import os
import threading
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional

from models import message_store
from session_manager import session_manager

import smpp_server as _smpp

_start_time = datetime.now(timezone.utc)

# Runtime-mutable credential store (populated from config in main.py)
_cred_lock = threading.Lock()
_credentials: dict = {}   # system_id -> password


def init_credentials(users):
    """Called from main.py after config load."""
    with _cred_lock:
        for u in users:
            _credentials[u.system_id] = u.password


def get_credentials():
    with _cred_lock:
        return dict(_credentials)


def check_credentials(system_id: str, password: str) -> bool:
    with _cred_lock:
        return _credentials.get(system_id) == password


app = FastAPI(title="SMSC Simulator")

BASE_DIR = os.path.dirname(__file__)
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ── Status ─────────────────────────────────────────────────────────────────────

@app.get("/api/status")
async def api_status():
    delta = datetime.now(timezone.utc) - _start_time
    total_seconds = int(delta.total_seconds())
    h, rem = divmod(total_seconds, 3600)
    m, s = divmod(rem, 60)
    uptime = f"{h:02d}:{m:02d}:{s:02d}"
    sessions = session_manager.get_sessions()
    return {
        "running": True,
        "uptime": uptime,
        "sessions": len(sessions),
        "message_count": message_store.count(),
    }


# ── Sessions ───────────────────────────────────────────────────────────────────

@app.get("/api/sessions")
async def api_sessions():
    sessions = session_manager.get_sessions()
    return [
        {
            "session_id": s.session_id,
            "system_id": s.system_id,
            "client_ip": s.client_ip,
            "bind_type": s.bind_type,
            "connected_since": s.connected_since,
        }
        for s in sessions.values()
    ]


# ── Messages ───────────────────────────────────────────────────────────────────

@app.get("/api/messages")
async def api_messages(
    direction: Optional[str] = None,   # MO | MT
    page: int = 1,
    page_size: int = 50,
):
    msgs = message_store.all()

    if direction in ("MO", "MT"):
        msgs = [m for m in msgs if m.get("direction") == direction]

    total = len(msgs)
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, -(-total // page_size)),   # ceil division
        "messages": msgs[start:end],
    }


@app.delete("/api/messages")
async def api_clear_messages():
    message_store.clear()
    return {"success": True}


# ── Send deliver_sm ────────────────────────────────────────────────────────────

class SendRequest(BaseModel):
    session_id: int
    source: str
    destination: str
    message: str


@app.post("/api/send")
async def api_send(req: SendRequest):
    handler = _smpp._handlers.get(req.session_id)
    if handler is None:
        raise HTTPException(status_code=404, detail="Session not found or not connected")

    session = session_manager.get_session(req.session_id)
    if session and session.bind_type == "TX":
        raise HTTPException(
            status_code=400,
            detail="Session is bind_transmitter only — cannot receive deliver_sm",
        )

    success = await handler.send_deliver_sm(req.source, req.destination, req.message)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to send deliver_sm")
    return {"success": True}


# ── Credentials ────────────────────────────────────────────────────────────────

@app.get("/api/credentials")
async def api_get_credentials():
    creds = get_credentials()
    return [{"system_id": sid, "password": pw} for sid, pw in creds.items()]


class CredRequest(BaseModel):
    system_id: str
    password: str


@app.post("/api/credentials")
async def api_add_credential(req: CredRequest):
    if not req.system_id.strip() or not req.password.strip():
        raise HTTPException(status_code=400, detail="system_id and password required")
    with _cred_lock:
        _credentials[req.system_id.strip()] = req.password.strip()
    return {"success": True}


@app.delete("/api/credentials/{system_id}")
async def api_delete_credential(system_id: str):
    with _cred_lock:
        if system_id not in _credentials:
            raise HTTPException(status_code=404, detail="Credential not found")
        del _credentials[system_id]
    return {"success": True}


# ── Dashboard ──────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    with open(os.path.join(TEMPLATES_DIR, "index.html"), encoding="utf-8") as f:
        return f.read()
