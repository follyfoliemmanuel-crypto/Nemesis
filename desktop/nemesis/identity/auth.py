from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from nemesis.core.db import utc_now_iso
from nemesis.identity import recovery, totp
from nemesis.identity.audit import AdminAudit
from nemesis.identity.passwords import hash_password, validate_password_policy, verify_password
from nemesis.identity.policy import (
    AuthenticationRequired,
    PolicyEngine,
    PolicyError,
    ReauthRequired,
    validate_ceiling,
)
from nemesis.identity.sessions import (
    DEFAULT_ABSOLUTE_TIMEOUT,
    DEFAULT_IDLE_TIMEOUT,
    SessionContext,
    SessionManager,
)
from nemesis.identity.store import IdentityStore
from nemesis.security.permissions import CAPABILITIES

INVALID_CREDENTIALS = "Identifiants invalides."
RECOVERY_ERROR = "Code de récupération invalide ou compte temporairement verrouillé."
DEFAULT_REAUTH_WINDOW = 120
MAX_FAILED_BEFORE_LOCK = 5
MIN_LOCK_SECONDS = 60
MAX_LOCK_SECONDS = 3600

_USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,31}$")


class AuthError(RuntimeError):
    """Erreur d'authentification ou de gestion des comptes (message générique côté appelant)."""


class AuthService:
    """Service d'identité du CORE : propriétaire, comptes, sessions, TOTP, récupération, permissions."""

    def __init__(
        self,
        db_path: Path | str,
        secrets_store: Any,
        *,
        idle_timeout: int | float = DEFAULT_IDLE_TIMEOUT,
        absolute_timeout: int | float = DEFAULT_ABSOLUTE_TIMEOUT,
        reauth_window: int | float = DEFAULT_REAUTH_WINDOW,
        now: Optional[Callable[[], float]] = None,
    ) -> None:
        self.store = IdentityStore(Path(db_path))
        self.secrets = secrets_store
        self._now = now or time.time
        self.reauth_window = float(reauth_window)
        self.audit = AdminAudit(self.store)
        self.sessions = SessionManager(
            now=self._now,
            idle_timeout_seconds=idle_timeout,
            absolute_timeout_seconds=absolute_timeout,
        )
        self.policy = PolicyEngine(self.audit, reauth_window_seconds=self.reauth_window)

    # ------------------------------------------------------------------ helpers
    def now(self) -> float:
        return float(self._now())

    def close(self) -> None:
        self.store.close()

    @staticmethod
    def _totp_key(user_id: str) -> str:
        return f"identity.totp.{user_id}"

    @staticmethod
    def _validate_username(username: Any) -> str:
        clean = str(username or "").strip()
        if not _USERNAME_RE.match(clean):
            raise ValueError(
                "Identifiant invalide (3 à 32 caractères : lettres non accentuées, chiffres, point, tiret, underscore)."
            )
        return clean

    @staticmethod
    def _clean_display_name(display_name: Any, fallback: str) -> str:
        clean = " ".join(str(display_name or "").split())[:64]
        return clean or fallback

    def public_user(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Projection publique d'un compte : aucun hachage, sel, secret TOTP ou compteur interne."""
        return {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "role": row["role"],
            "disabled": bool(row["disabled"]),
            "totp_enabled": bool(row.get("totp_confirmed_at")),
            "recovery_codes_remaining": self.store.count_unused_recovery_codes(row["id"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "last_login_at": row.get("last_login_at"),
        }

    def _issue_enrollment(self, user_id: str, username: str) -> Dict[str, Any]:
        """Génère un secret TOTP (chiffré via le coffre fourni) et de nouveaux codes de récupération."""
        secret = totp.generate_secret()
        self.secrets.set(self._totp_key(user_id), secret)
        codes = recovery.generate_recovery_codes()
        hashes = [recovery.hash_recovery_code(code) for code in codes]
        self.store.delete_recovery_codes(user_id)
        self.store.add_recovery_codes(user_id, hashes)
        return {
            "totp_secret": secret,
            "totp_uri": totp.build_uri(secret, username),
            "totp_algorithm": totp.TOTP_ALGORITHM,
            "totp_digits": totp.TOTP_DIGITS,
            "totp_period": totp.TOTP_PERIOD,
            "recovery_codes": codes,
        }

    @staticmethod
    def _is_locked(user: Dict[str, Any], now: float) -> bool:
        locked_until = user.get("locked_until")
        if locked_until is None:
            return False
        try:
            return float(locked_until) > now
        except (TypeError, ValueError):
            return True

    def _register_failure(self, user: Dict[str, Any], now: float, *, reason: str, audit_action: str) -> None:
        attempts = int(user.get("failed_attempts") or 0) + 1
        lock_seconds = 0.0
        locked_until = user.get("locked_until")
        if attempts >= MAX_FAILED_BEFORE_LOCK:
            exponent = min(attempts - MAX_FAILED_BEFORE_LOCK, 10)
            lock_seconds = min(float(MAX_LOCK_SECONDS), float(MIN_LOCK_SECONDS) * (2 ** exponent))
            locked_until = now + lock_seconds
        self.store.update_user(
            user["id"],
            failed_attempts=attempts,
            locked_until=locked_until,
            updated_at=utc_now_iso(),
        )
        self.audit.log(
            user["id"],
            user["username"],
            audit_action,
            target=user["username"],
            result="denied",
            details={"reason": reason, "attempts": attempts, "lock_seconds": int(lock_seconds)},
        )

    def _verify_credentials(
        self,
        user: Dict[str, Any],
        password: Any,
        totp_code: Any,
        now: float,
    ) -> Tuple[bool, Optional[str], Optional[int]]:
        if not verify_password(str(password or ""), user["password_hash"]):
            return False, "bad_password", None
        if user["role"] == "owner":
            if not user.get("totp_confirmed_at"):
                return False, "totp_not_configured", None
            secret = self.secrets.get(self._totp_key(user["id"]))
            if not secret:
                return False, "totp_missing", None
            step = totp.verify_code(
                secret,
                totp_code,
                now=now,
                last_used_step=user.get("totp_last_step"),
            )
            if step is None:
                return False, "bad_totp", None
            return True, None, step
        return True, None, None

    def _active_session(self, token: str) -> Tuple[SessionContext, Dict[str, Any]]:
        ctx = self.sessions.get(token)
        if ctx is None:
            raise AuthenticationRequired("Session expirée ou invalide.")
        user = self.store.get_user(ctx.user_id)
        if user is None or user["disabled"] or user["role"] != ctx.role:
            self.sessions.revoke(token)
            raise AuthenticationRequired("Session expirée ou invalide.")
        return ctx, user

    # ------------------------------------------------------------------ owner enrollment
    def begin_owner_enrollment(self, username: str, password: str, display_name: str = "") -> Dict[str, Any]:
        """Crée (ou recommence) l'enrôlement du propriétaire unique. Retourne TOTP + codes une seule fois."""
        clean_username = self._validate_username(username)
        validate_password_policy(password, "owner", username=clean_username)
        clean_display = self._clean_display_name(display_name, clean_username)
        existing = self.store.get_owner()
        password_hash = hash_password(password)
        now_iso = utc_now_iso()
        if existing is not None:
            if existing.get("totp_confirmed_at"):
                raise AuthError("Un propriétaire est déjà configuré.")
            other = self.store.get_user_by_username(clean_username)
            if other is not None and other["id"] != existing["id"]:
                raise AuthError("Identifiant déjà utilisé.")
            user_id = existing["id"]
            self.store.update_user(
                user_id,
                username=clean_username,
                display_name=clean_display,
                password_hash=password_hash,
                totp_confirmed_at=None,
                totp_last_step=None,
                failed_attempts=0,
                locked_until=None,
                updated_at=now_iso,
            )
            self.sessions.revoke_user(user_id)
            action = "owner.enrollment_restarted"
        else:
            if self.store.username_exists(clean_username):
                raise AuthError("Identifiant déjà utilisé.")
            user_id = uuid.uuid4().hex
            try:
                self.store.insert_user(
                    user_id=user_id,
                    username=clean_username,
                    display_name=clean_display,
                    role="owner",
                    password_hash=password_hash,
                    created_at=now_iso,
                    updated_at=now_iso,
                )
            except sqlite3.IntegrityError as exc:
                raise AuthError("Impossible de créer le propriétaire (conflit d'identifiant).") from exc
            action = "owner.enrollment_started"
        bundle = self._issue_enrollment(user_id, clean_username)
        user = self.store.get_user(user_id)
        assert user is not None
        self.audit.log(
            user_id,
            clean_username,
            action,
            target=clean_username,
            result="pending",
            details={"user_id": user_id, "role": "owner"},
        )
        return {"user": self.public_user(user), **bundle}

    def confirm_owner_enrollment(self, totp_code: str) -> Dict[str, Any]:
        owner = self.store.get_owner()
        if owner is None:
            raise AuthError("Aucun propriétaire à confirmer.")
        if owner.get("totp_confirmed_at"):
            raise AuthError("Le propriétaire est déjà confirmé.")
        secret = self.secrets.get(self._totp_key(owner["id"]))
        if not secret:
            raise AuthError("Configuration TOTP absente.")
        now = self.now()
        step = totp.verify_code(
            secret,
            totp_code,
            now=now,
            last_used_step=owner.get("totp_last_step"),
        )
        if step is None:
            self.audit.log(
                owner["id"],
                owner["username"],
                "owner.enrollment_confirm",
                target=owner["username"],
                result="denied",
                details={"reason": "bad_totp"},
            )
            raise AuthError("Code d'authentification invalide.")
        now_iso = utc_now_iso()
        self.store.update_user(
            owner["id"],
            totp_confirmed_at=now_iso,
            totp_last_step=step,
            failed_attempts=0,
            locked_until=None,
            updated_at=now_iso,
        )
        self.audit.log(
            owner["id"],
            owner["username"],
            "owner.enrolled",
            target=owner["username"],
            result="ok",
            details={"user_id": owner["id"]},
        )
        updated = self.store.get_user(owner["id"])
        assert updated is not None
        return {"user": self.public_user(updated), "confirmed": True}

    # ------------------------------------------------------------------ login / sessions
    def login(self, username: str, password: str, totp_code: Optional[str] = None) -> Dict[str, Any]:
        now = self.now()
        uname = str(username or "").strip()[:64]
        user = self.store.get_user_by_username(uname) if uname else None
        if user is None:
            self.audit.log(
                None,
                uname or None,
                "auth.login",
                target=uname,
                result="denied",
                details={"reason": "unknown_user"},
            )
            raise AuthError(INVALID_CREDENTIALS)
        if user["disabled"]:
            self.audit.log(
                user["id"],
                user["username"],
                "auth.login",
                target=user["username"],
                result="denied",
                details={"reason": "disabled"},
            )
            raise AuthError(INVALID_CREDENTIALS)
        if self._is_locked(user, now):
            self.audit.log(
                user["id"],
                user["username"],
                "auth.login",
                target=user["username"],
                result="denied",
                details={"reason": "locked"},
            )
            raise AuthError(INVALID_CREDENTIALS)
        ok, reason, step = self._verify_credentials(user, password, totp_code, now)
        if not ok:
            if reason == "totp_not_configured":
                self.audit.log(
                    user["id"],
                    user["username"],
                    "auth.login",
                    target=user["username"],
                    result="denied",
                    details={"reason": reason},
                )
                raise AuthError("Configuration du propriétaire incomplète.")
            self._register_failure(user, now, reason=reason or "error", audit_action="auth.login")
            raise AuthError(INVALID_CREDENTIALS)
        now_iso = utc_now_iso()
        updates: Dict[str, Any] = {
            "failed_attempts": 0,
            "locked_until": None,
            "last_login_at": now_iso,
            "updated_at": now_iso,
        }
        if step is not None:
            updates["totp_last_step"] = step
        self.store.update_user(user["id"], **updates)
        token = self.sessions.create(user["id"], user["username"], user["role"])
        self.audit.log(
            user["id"],
            user["username"],
            "auth.login",
            target=user["username"],
            result="ok",
            details={"role": user["role"]},
        )
        return {"token": token, "session": self.session_info(token)}

    def session_info(self, token: str) -> Dict[str, Any]:
        ctx, user = self._active_session(token)
        return {
            "user": self.public_user(user),
            "session": {
                "created_at": ctx.created_at,
                "last_seen_at": ctx.last_seen_at,
                "authenticated_at": ctx.authenticated_at,
                "reauthenticated_at": ctx.reauthenticated_at,
                "idle_expires_at": ctx.idle_expires_at,
                "absolute_expires_at": ctx.absolute_expires_at,
                "reauth_required_after": ctx.reauthenticated_at + self.reauth_window,
            },
        }

    def logout(self, token: str) -> Dict[str, Any]:
        ctx = self.sessions.get(token, touch=False)
        if ctx is not None:
            self.sessions.revoke(token)
            self.audit.log(ctx.user_id, ctx.username, "auth.logout", target=ctx.username, result="ok")
        return {"ok": True}

    def reauthenticate(self, token: str, password: str, totp_code: Optional[str] = None) -> Dict[str, Any]:
        ctx, user = self._active_session(token)
        now = self.now()
        if self._is_locked(user, now):
            self.audit.log(
                user["id"],
                user["username"],
                "auth.reauth",
                target=user["username"],
                result="denied",
                details={"reason": "locked"},
            )
            raise AuthError(INVALID_CREDENTIALS)
        ok, reason, step = self._verify_credentials(user, password, totp_code, now)
        if not ok:
            if reason == "totp_not_configured":
                raise AuthError("Configuration du propriétaire incomplète.")
            self._register_failure(user, now, reason=reason or "error", audit_action="auth.reauth")
            raise AuthError(INVALID_CREDENTIALS)
        updates: Dict[str, Any] = {
            "failed_attempts": 0,
            "locked_until": None,
            "updated_at": utc_now_iso(),
        }
        if step is not None:
            updates["totp_last_step"] = step
        self.store.update_user(user["id"], **updates)
        ctx_after = self.sessions.mark_reauthenticated(token)
        if ctx_after is None:
            raise AuthenticationRequired("Session expirée ou invalide.")
        self.audit.log(
            user["id"],
            user["username"],
            "auth.reauth",
            target=user["username"],
            result="ok",
        )
        updated = self.store.get_user(user["id"])
        assert updated is not None
        return {"token": token, "user": self.public_user(updated), "session": self.session_info(token)["session"]}

    def change_password(
        self,
        token: str,
        current_password: str,
        new_password: str,
        totp_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        ctx, user = self._active_session(token)
        now = self.now()
        if self._is_locked(user, now):
            raise AuthError(INVALID_CREDENTIALS)
        ok, reason, step = self._verify_credentials(user, current_password, totp_code, now)
        if not ok:
            if reason == "totp_not_configured":
                raise AuthError("Configuration du propriétaire incomplète.")
            self._register_failure(user, now, reason=reason or "error", audit_action="auth.password_changed")
            raise AuthError(INVALID_CREDENTIALS)
        validate_password_policy(new_password, user["role"], username=user["username"])
        new_hash = hash_password(new_password)
        now_iso = utc_now_iso()
        updates: Dict[str, Any] = {
            "password_hash": new_hash,
            "failed_attempts": 0,
            "locked_until": None,
            "updated_at": now_iso,
        }
        if step is not None:
            updates["totp_last_step"] = step
        self.store.update_user(user["id"], **updates)
        revoked = self.sessions.revoke_user(user["id"])
        self.audit.log(
            user["id"],
            user["username"],
            "auth.password_changed",
            target=user["username"],
            result="ok",
            details={"sessions_revoked": revoked},
        )
        return {"ok": True, "sessions_revoked": revoked}

    # ------------------------------------------------------------------ policy / admin
    def require(self, token: str, capability: str) -> SessionContext:
        ctx, _user = self._active_session(token)
        self.policy.require(ctx, capability, now=self.now())
        return ctx

    def ceilings_map(self) -> Dict[str, str]:
        return self.store.get_ceilings()

    def set_permission_ceiling(
        self,
        token: str,
        capability: str,
        mode: str,
        scopes: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        ctx = self.require(token, "admin.roles")
        validate_ceiling(capability, mode)
        clean_scopes: List[str] = []
        for raw in scopes or []:
            try:
                clean_scopes.append(str(Path(str(raw)).expanduser().resolve()))
            except (OSError, RuntimeError):
                continue
        self.store.set_ceiling(
            capability,
            mode,
            json.dumps(clean_scopes, ensure_ascii=False),
            updated_by=ctx.user_id,
        )
        self.audit.log(
            ctx.user_id,
            ctx.username,
            "admin.ceiling_changed",
            target=capability,
            result="ok",
            details={"capability": capability, "mode": mode, "scopes": clean_scopes},
        )
        return {"ceilings": self.ceilings_map()}

    def clear_permission_ceiling(self, token: str, capability: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.roles")
        if capability not in CAPABILITIES:
            raise ValueError(f"Permission inconnue : {capability}")
        self.store.delete_ceiling(capability)
        self.audit.log(
            ctx.user_id,
            ctx.username,
            "admin.ceiling_cleared",
            target=capability,
            result="ok",
            details={"capability": capability},
        )
        return {"ceilings": self.ceilings_map()}

    # ------------------------------------------------------------------ account management
    def create_user(self, token: str, username: str, password: str, display_name: str = "") -> Dict[str, Any]:
        ctx = self.require(token, "admin.users")
        clean_username = self._validate_username(username)
        validate_password_policy(password, "user", username=clean_username)
        if self.store.username_exists(clean_username):
            raise AuthError("Identifiant déjà utilisé.")
        clean_display = self._clean_display_name(display_name, clean_username)
        user_id = uuid.uuid4().hex
        now_iso = utc_now_iso()
        try:
            self.store.insert_user(
                user_id=user_id,
                username=clean_username,
                display_name=clean_display,
                role="user",
                password_hash=hash_password(password),
                created_at=now_iso,
                updated_at=now_iso,
            )
        except sqlite3.IntegrityError as exc:
            raise AuthError("Identifiant déjà utilisé.") from exc
        self.audit.log(
            ctx.user_id,
            ctx.username,
            "admin.user_created",
            target=clean_username,
            result="ok",
            details={"user_id": user_id, "role": "user"},
        )
        created = self.store.get_user(user_id)
        assert created is not None
        return self.public_user(created)

    def list_users(self, token: str) -> List[Dict[str, Any]]:
        self.require(token, "admin.users")
        return [self.public_user(row) for row in self.store.list_users()]

    def set_user_disabled(self, token: str, user_id: str, disabled: bool = True) -> Dict[str, Any]:
        ctx = self.require(token, "admin.users")
        target = self.store.get_user(user_id)
        if target is None:
            raise AuthError("Utilisateur introuvable.")
        if target["role"] == "owner":
            raise AuthError("Le propriétaire ne peut pas être désactivé.")
        self.store.update_user(user_id, disabled=bool(disabled), updated_at=utc_now_iso())
        revoked = self.sessions.revoke_user(user_id) if disabled else 0
        self.audit.log(
            ctx.user_id,
            ctx.username,
            "admin.user_disabled" if disabled else "admin.user_enabled",
            target=target["username"],
            result="ok",
            details={"user_id": user_id, "sessions_revoked": revoked},
        )
        updated = self.store.get_user(user_id)
        assert updated is not None
        return self.public_user(updated)

    # ------------------------------------------------------------------ recovery
    def recover_owner(self, recovery_code: str, new_password: str) -> Dict[str, Any]:
        """Réinitialise le propriétaire avec un code de récupération à usage unique.

        Consomme le code, invalide les autres codes, révoque toutes les sessions, remplace le mot de
        passe et le secret TOTP, et retourne un nouvel enrôlement (à confirmer avec un code TOTP).
        """
        now = self.now()
        owner = self.store.get_owner()
        if owner is None or owner["disabled"] or not owner.get("totp_confirmed_at"):
            self.audit.log(
                owner["id"] if owner else None,
                owner["username"] if owner else None,
                "auth.recovery",
                target="owner",
                result="denied",
                details={"reason": "unavailable"},
            )
            raise AuthError(RECOVERY_ERROR)
        if self._is_locked(owner, now):
            self.audit.log(
                owner["id"],
                owner["username"],
                "auth.recovery",
                target=owner["username"],
                result="denied",
                details={"reason": "locked"},
            )
            raise AuthError(RECOVERY_ERROR)
        matched: Optional[Dict[str, Any]] = None
        for row in self.store.unused_recovery_codes(owner["id"]):
            if recovery.verify_recovery_code(recovery_code, row["code_hash"]):
                matched = row
                break
        if matched is None:
            self._register_failure(owner, now, reason="bad_recovery", audit_action="auth.recovery")
            raise AuthError(RECOVERY_ERROR)
        validate_password_policy(new_password, "owner", username=owner["username"])
        new_hash = hash_password(new_password)
        now_iso = utc_now_iso()
        self.store.mark_recovery_code_used(int(matched["id"]), used_at=now_iso)
        self.store.update_user(
            owner["id"],
            password_hash=new_hash,
            totp_confirmed_at=None,
            totp_last_step=None,
            failed_attempts=0,
            locked_until=None,
            updated_at=now_iso,
        )
        revoked = self.sessions.revoke_user(owner["id"])
        bundle = self._issue_enrollment(owner["id"], owner["username"])
        self.audit.log(
            owner["id"],
            owner["username"],
            "auth.recovery_used",
            target=owner["username"],
            result="ok",
            details={"user_id": owner["id"], "totp_reset": True, "sessions_revoked": revoked},
        )
        updated = self.store.get_user(owner["id"])
        assert updated is not None
        return {
            "user": self.public_user(updated),
            "requires_enrollment": True,
            "sessions_revoked": revoked,
            **bundle,
        }

    # ------------------------------------------------------------------ audit
    def list_audit(self, token: str, limit: int = 100) -> List[Dict[str, Any]]:
        self.require(token, "admin.logs")
        return self.audit.list(limit=limit)
