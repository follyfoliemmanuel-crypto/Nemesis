from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from nemesis.identity.store import IdentityStore

# Clés dont la valeur ne doit jamais entrer dans le journal d'audit.
_SENSITIVE_KEY_RE = re.compile(
    r"(pass(word|wd)?|pwd|secret|token|recovery|totp|hash|salt|api[_-]?key|credential|authorization|cookie|private[_-]?key)",
    re.IGNORECASE,
)
_MASK = "[masqué]"
_MAX_STRING = 300
_MAX_ITEMS = 30
_MAX_DEPTH = 4


def _sanitize(value: Any, depth: int = 0) -> Any:
    if depth > _MAX_DEPTH:
        return "[tronqué]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:_MAX_STRING]
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= _MAX_ITEMS:
                out["_tronque"] = True
                break
            key_str = str(key)[:80]
            if _SENSITIVE_KEY_RE.search(key_str):
                out[key_str] = _MASK
            else:
                out[key_str] = _sanitize(item, depth + 1)
        return out
    if isinstance(value, (list, tuple, set)):
        return [_sanitize(item, depth + 1) for item in list(value)[:_MAX_ITEMS]]
    return f"[{type(value).__name__}]"


def redact_details(details: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Expurge récursivement toute clé sensible et tronque les valeurs."""
    if not details:
        return {}
    if not isinstance(details, dict):
        return {"detail": _sanitize(details)}
    sanitized = _sanitize(details)
    return sanitized if isinstance(sanitized, dict) else {}


class AdminAudit:
    """Journal d'audit append-only (identité, sécurité, opérations d'administration)."""

    def __init__(self, store: IdentityStore) -> None:
        self.store = store

    def log(
        self,
        actor_id: Optional[str],
        actor_username: Optional[str],
        action: str,
        *,
        target: str = "",
        result: str = "ok",
        details: Optional[Dict[str, Any]] = None,
    ) -> int:
        clean_action = str(action or "").strip()[:80]
        if not clean_action:
            raise ValueError("Action d'audit requise.")
        clean_result = str(result or "").strip()[:32] or "ok"
        clean_target = str(target or "")[:160]
        clean_actor_name = str(actor_username or "")[:64] or None
        clean_actor_id = str(actor_id) if actor_id else None
        return self.store.append_audit(
            actor_id=clean_actor_id,
            actor_username=clean_actor_name,
            action=clean_action,
            target=clean_target,
            result=clean_result,
            details=redact_details(details),
        )

    def list(self, limit: int = 100) -> List[Dict[str, Any]]:
        return self.store.list_audit(limit=limit)
