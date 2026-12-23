from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
from typing import Optional
from urllib.parse import quote, urlencode

TOTP_DIGITS = 6
TOTP_PERIOD = 30
TOTP_ALGORITHM = "SHA1"
TOTP_WINDOW = 1
TOTP_SECRET_BYTES = 20
_TOTP_ISSUER = "NEMESIS"


def generate_secret() -> str:
    """Secret TOTP aléatoire (160 bits) encodé en base32 sans padding."""
    return base64.b32encode(secrets.token_bytes(TOTP_SECRET_BYTES)).decode("ascii").rstrip("=")


def _decode_secret(secret: str) -> bytes:
    clean = str(secret or "").strip().replace(" ", "").upper()
    if not clean:
        raise ValueError("Secret TOTP vide.")
    padded = clean + "=" * (-len(clean) % 8)
    return base64.b32decode(padded, casefold=True)


def build_uri(secret: str, account_name: str, issuer: str = _TOTP_ISSUER) -> str:
    """URI otpauth:// standard, compatible applications d'authentification."""
    label = f"{quote(issuer, safe='')}:{quote(account_name, safe='')}"
    params = urlencode(
        {
            "secret": secret,
            "issuer": issuer,
            "algorithm": TOTP_ALGORITHM,
            "digits": TOTP_DIGITS,
            "period": TOTP_PERIOD,
        }
    )
    return f"otpauth://totp/{label}?{params}"


def hotp(secret: str, counter: int, digits: int = TOTP_DIGITS) -> str:
    """HOTP (RFC 4226) sur un secret base32. Utilisé pour TOTP (RFC 6238)."""
    if counter < 0:
        raise ValueError("Compteur invalide.")
    key = _decode_secret(secret)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10 ** digits)).zfill(digits)


def time_step(now: float) -> int:
    return int(float(now) // TOTP_PERIOD)


def totp_at(secret: str, now: float, digits: int = TOTP_DIGITS) -> str:
    return hotp(secret, time_step(now), digits=digits)


def verify_code(
    secret: str,
    code: Optional[str],
    *,
    now: float,
    window: int = TOTP_WINDOW,
    last_used_step: Optional[int] = None,
) -> Optional[int]:
    """Vérifie un code TOTP dans la fenêtre ±window.

    Retourne le pas de temps accepté, ou None. Refuse tout pas déjà utilisé ou antérieur
    (protection anti-rejeu) et compare les codes en temps constant.
    """
    if not secret or code is None:
        return None
    candidate = str(code).strip().replace(" ", "")
    if len(candidate) != TOTP_DIGITS or not candidate.isdigit():
        return None
    current = time_step(now)
    last = int(last_used_step) if last_used_step is not None else None
    for offset in (0, -1, 1, -window, window):
        if abs(offset) > window:
            continue
        step = current + offset
        if step < 0:
            continue
        if last is not None and step <= last:
            continue
        try:
            expected = hotp(secret, step)
        except (ValueError, TypeError):
            return None
        if hmac.compare_digest(expected, candidate):
            return step
    return None
