import threading
from typing import Dict, Optional
from models import Session


class SessionManager:
    def __init__(self):
        self._sessions: Dict[int, Session] = {}
        self._next_id = 1
        self._lock = threading.Lock()

    def add_session(
        self, client_ip: str, system_id: str, bind_type: str, writer, connected_since: str
    ) -> Session:
        with self._lock:
            sid = self._next_id
            self._next_id += 1
            session = Session(
                session_id=sid,
                client_ip=client_ip,
                system_id=system_id,
                bind_type=bind_type,
                connected_since=connected_since,
                writer=writer,
            )
            self._sessions[sid] = session
            return session

    def remove_session(self, session_id: int):
        with self._lock:
            self._sessions.pop(session_id, None)

    def get_sessions(self) -> Dict[int, Session]:
        with self._lock:
            return dict(self._sessions)

    def get_session(self, session_id: int) -> Optional[Session]:
        with self._lock:
            return self._sessions.get(session_id)


session_manager = SessionManager()
