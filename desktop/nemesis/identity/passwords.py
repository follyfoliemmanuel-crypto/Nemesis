from __future__ import annotations

import base64
import hashlib
import hmac
import os
from typing import Optional

SCRYPT_N = 2 ** 14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SALT_BYTES = 16
_SCRYPT_MAXMEM = 128 * 1024 * 1024

# Bornes de sécurité pour refuser des paramètres forgés ou déraisonnables.
_MIN_N = 2 ** 10
_MAX_N = 2 ** 15
_MAX_R = 16
_MAX_P = 4

MIN_OWNER_PASSWORD_LEN = 12
MIN_USER_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 256

# Mots de passe triviaux refusés (comparaison en minuscules).
_COMMON_WORDS = (
    "password",
    "passw0rd",
    "motdepasse",
    "nemesis",
    "qwerty",
    "azerty",
    "123456",
    "admin",
    "letmein",
    "welcome",
    "bienvenue",
)


def _b64encode(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.b64decode(value.encode("ascii"), validate=True)


def hash_password(
    password: str,
    *,
    n: int = SCRYPT_N,
    r: int = SCRYPT_R,
    p: int = SCRYPT_P,
) -> str:
    """Hache un mot de passe avec scrypt (sel aléatoire, paramètres stockés avec l'empreinte)."""
    if not isinstance(password, str) or not password:
        raise ValueError("Mot de passe requis.")
    if len(password) > MAX_PASSWORD_LEN:
        raise ValueError("Mot de passe trop long.")
    salt = os.urandom(SALT_BYTES)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=SCRYPT_DKLEN,
        maxmem=_SCRYPT_MAXMEM,
    )
    return f"scrypt${n}${r}${p}${_b64encode(salt)}${_b64encode(digest)}"


def verify_password(password: str, encoded: str) -> bool:
    """Vérifie un mot de passe en temps constant. Toute empreinte malformée retourne False."""
    if not isinstance(password, str) or not password or len(password) > MAX_PASSWORD_LEN:
        return False
    if not isinstance(encoded, str):
        return False
    parts = encoded.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
    except ValueError:
        return False
    if (
        n < _MIN_N
        or n > _MAX_N
        or (n & (n - 1)) != 0
        or r < 1
        or r > _MAX_R
        or p < 1
        or p > _MAX_P
    ):
        return False
    try:
        salt = _b64decode(parts[4])
        expected = _b64decode(parts[5])
    except (ValueError, UnicodeEncodeError):
        return False
    if len(salt) < 8 or len(salt) > 64 or len(expected) != SCRYPT_DKLEN:
        return False
    try:
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
            maxmem=_SCRYPT_MAXMEM,
        )
    except (ValueError, MemoryError):
        return False
    return hmac.compare_digest(actual, expected)


def validate_password_policy(password: str, role: str, *, username: Optional[str] = None) -> None:
    """Applique la politique de robustesse des mots de passe. Lève ValueError si non conforme."""
    if not isinstance(password, str) or not password:
        raise ValueError("Mot de passe requis.")
    if role not in ("owner", "user"):
        raise ValueError("Rôle inconnu pour la politique de mot de passe.")
    if len(password) > MAX_PASSWORD_LEN:
        raise ValueError("Mot de passe trop long.")
    minimum = MIN_OWNER_PASSWORD_LEN if role == "owner" else MIN_USER_PASSWORD_LEN
    if len(password) < minimum:
        raise ValueError(f"Le mot de passe doit contenir au moins {minimum} caractères.")
    classes = sum(
        (
            any(ch.islower() for ch in password),
            any(ch.isupper() for ch in password),
            any(ch.isdigit() for ch in password),
            any(not ch.isalnum() for ch in password),
        )
    )
    required_classes = 3 if role == "owner" else 2
    if classes < required_classes:
        raise ValueError(
            f"Le mot de passe doit mélanger au moins {required_classes} types de caractères "
            "(minuscules, majuscules, chiffres, symboles)."
        )
    if len(set(password)) < 4:
        raise ValueError("Le mot de passe est trop répétitif.")
    lowered = password.lower()
    for word in _COMMON_WORDS:
        if word in lowered:
            raise ValueError("Le mot de passe contient un mot ou motif trop courant.")
    if username:
        uname = str(username).strip().lower()
        if len(uname) >= 3 and uname in lowered:
            raise ValueError("Le mot de passe ne doit pas contenir l'identifiant du compte.")
