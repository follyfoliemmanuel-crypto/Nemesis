from __future__ import annotations

import secrets
from typing import List

from nemesis.identity.passwords import hash_password, verify_password

RECOVERY_CODE_COUNT = 10
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 32 caractères sans ambiguïté (I/O/0/1 exclus)
_GROUPS = 3
_GROUP_LEN = 4  # 12 caractères = ~60 bits par code


def generate_recovery_codes(count: int = RECOVERY_CODE_COUNT) -> List[str]:
    """Génère des codes de récupération à usage unique, affichables une seule fois."""
    codes: List[str] = []
    seen = set()
    while len(codes) < count:
        raw = "".join(secrets.choice(_ALPHABET) for _ in range(_GROUPS * _GROUP_LEN))
        formatted = "-".join(raw[i : i + _GROUP_LEN] for i in range(0, len(raw), _GROUP_LEN))
        if formatted not in seen:
            seen.add(formatted)
            codes.append(formatted)
    return codes


def normalize_code(code: str) -> str:
    return str(code or "").strip().upper().replace("-", "").replace(" ", "")


def hash_recovery_code(code: str) -> str:
    normalized = normalize_code(code)
    if not normalized:
        raise ValueError("Code de récupération vide.")
    return hash_password(normalized)


def verify_recovery_code(code: str, encoded_hash: str) -> bool:
    normalized = normalize_code(code)
    if not normalized:
        return False
    return verify_password(normalized, encoded_hash)
