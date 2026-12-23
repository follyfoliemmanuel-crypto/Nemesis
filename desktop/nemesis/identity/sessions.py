from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

TOKEN_BYTES = 32
DEFAULT_IDLE_TIMEOUT = 300  # 5 minutes
DEFAULT_ABSOLUTE_TIMEOUT = 8 * 3600  # 8 heures


@dataclass(frozen=True)
class SessionContext:
    """Contexte de session ADMIN côté serveur. Ne contient jamais le jeton brut."""

    user_id: str
    username: str
    role: str
    created_at: float
    last_seen_at: float
    authenticated_at: float
    reauthenticated_at: float
    idle_expires_at: float
    absolute_expires_at: float


class SessionManager:
    """Registre de sessions en mémoire (jetons aléatoires, expiration inactivité + absolue).

    Utilisé uniquement pour la session du propriétaire dans NEMESIS ADMIN.
    """

    def __init__(
        self,
        *,
        now: Callable[[], float],
        idle_timeout_seconds: int | float = DEFAULT_IDLE_TIMEOUT,
        absolute_timeout_seconds: int | float = DEFAULT_ABSOLUTE_TIMEOUT,
    ) -> None:
        if idle_timeout_seconds <= 0 or absolute_timeout_seconds <= 0:
            raise ValueError("Durées de session invalides.")
        self._now = now
        self.idle_timeout_seconds = float(idle_timeout_seconds)
        self.absolute_timeout_seconds = float(absolute_timeout_seconds)
        self._lock = threading.RLock()
        self._records: Dict[str, Dict[str, object]] = {}

    def _context(self, record: Dict[str, object]) -> SessionContext:
        last_seen = float(record["last_seen_at"])
        return SessionContext(
            user_id=str(record["user_id"]),
            username=str(record["username"]),
            role=str(record["role"]),
            created_at=float(record["created_at"]),
            last_seen_at=last_seen,
            authenticated_at=float(record["authenticated_at"]),
            reauthenticated_at=float(record["reauthenticated_at"]),
            idle_expires_at=last_seen + self.idle_timeout_seconds,
            absolute_expires_at=float(record["absolute_expires_at"]),
        )

    def _active_record(self, token: str, now: float) -> Optional[Dict[str, object]]:
        record = self._records.get(token)
        if record is None:
            return None
        if now >= float(record["absolute_expires_at"]):
            self._records.pop(token, None)
            return None
        if now - float(record["last_seen_at"]) > self.idle_timeout_seconds:
            self._records.pop(token, None)
            return None
        return record

    def create(self, user_id: str, username: str) -> str:
        """Crée une session ADMIN pour le propriétaire et retourne le jeton brut (jamais stocké)."""
        now = float(self._now())
        token = secrets.token_urlsafe(TOKEN_BYTES)
        with self._lock:
            self._records[token] = {
                "user_id": str(user_id),
                "username": str(username),
                "role": "owner",
                "created_at": now,
                "last_seen_at": now,
                "authenticated_at": now,
                "reauthenticated_at": now,
                "absolute_expires_at": now + self.absolute_timeout_seconds,
            }
        return token

    def get(self, token: str, *, touch: bool = True) -> Optional[SessionContext]:
        if not isinstance(token, str) or not token:
            return None
        now = float(self._now())
        with self._lock:
            record = self._active_record(token, now)
            if record is None:
                return None
            if touch:
                record["last_seen_at"] = now
            return self._context(record)

    def mark_reauthenticated(self, token: str) -> Optional[SessionContext]:
        if not isinstance(token, str) or not token:
            return None
        now = float(self._now())
        with self._lock:
            record = self._active_record(token, now)
            if record is None:
                return None
            record["last_seen_at"] = now
            record["reauthenticated_at"] = now
            return self._context(record)

    def revoke(self, token: str) -> bool:
        if not isinstance(token, str) or not token:
            return False
        with self._lock:
            return self._records.pop(token, None) is not None

    def revoke_user(self, user_id: str) -> int:
        with self._lock:
            tokens: List[str] = [
                tok for tok, rec in self._records.items() if str(rec.get("user_id")) == str(user_id)
            ]
            for tok in tokens:
                self._records.pop(tok, None)
            return len(tokens)

    def revoke_all(self) -> int:
        with self._lock:
            count = len(self._records)
            self._records.clear()
            return count

    def active_tokens(self) -> int:
        with self._lock:
            now = float(self._now())
            for tok in list(self._records):
                self._active_record(tok, now)
            return len(self._records)
