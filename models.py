import json
import os
import threading
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import List, Optional

MAX_MESSAGES = 1000
DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "messages.json")

_lock = threading.Lock()


@dataclass
class Message:
    timestamp: str
    source: str
    destination: str
    text: str
    message_id: str
    sequence: int
    direction: str = "MO"  # MO = submit_sm from ESME, MT = deliver_sm from simulator
    system_id: str = ""    # ESME system_id bound on the session


@dataclass
class Session:
    session_id: int
    client_ip: str
    system_id: str
    bind_type: str
    connected_since: str
    writer: object = field(default=None, repr=False)  # asyncio StreamWriter


class MessageStore:
    def __init__(self):
        self._messages: List[Message] = []
        self._load()

    def _load(self):
        os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                self._messages = [Message(**m) for m in raw]
            except Exception:
                self._messages = []

    def _save(self):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump([asdict(m) for m in self._messages], f, indent=2)
        except Exception:
            pass

    def add(self, msg: Message):
        with _lock:
            self._messages.insert(0, msg)
            if len(self._messages) > MAX_MESSAGES:
                self._messages = self._messages[:MAX_MESSAGES]
            self._save()

    def all(self) -> List[dict]:
        with _lock:
            return [asdict(m) for m in self._messages]

    def count(self) -> int:
        with _lock:
            return len(self._messages)

    def clear(self):
        with _lock:
            self._messages = []
            self._save()


message_store = MessageStore()
