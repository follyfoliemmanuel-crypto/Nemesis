from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from nemesis.core.db import utc_now_iso
from nemesis.identity.policy import ADMIN_CAPABILITIES

CORE_SCHEMA_VERSION = 1

_SCHEMA_V1: List[str] = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
        display_name TEXT NOT NULL DEFAULT '',
        role TEXT NOT NULL CHECK (role IN ('owner', 'user')),
        password_hash TEXT NOT NULL,
        disabled INTEGER NOT NULL DEFAULT 0,
        failed_attempts INTEGER NOT NULL DEFAULT 0,
        locked_until REAL,
        last_login_at TEXT,
        totp_confirmed_at TEXT,
        totp_last_step INTEGER,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_single_owner ON users(role) WHERE role = 'owner'",
    """
    CREATE TABLE IF NOT EXISTS roles (
        name TEXT PRIMARY KEY,
        label TEXT NOT NULL,
        builtin INTEGER NOT NULL DEFAULT 1
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS role_capabilities (
        role TEXT NOT NULL,
        capability TEXT NOT NULL,
        PRIMARY KEY (role, capability),
        FOREIGN KEY (role) REFERENCES roles(name) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS permission_ceilings (
        capability TEXT PRIMARY KEY,
        mode TEXT NOT NULL CHECK (mode IN ('allowed', 'confirm', 'denied')),
        scopes_json TEXT NOT NULL DEFAULT '[]',
        updated_at TEXT NOT NULL,
        updated_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS recovery_codes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        code_hash TEXT NOT NULL,
        used_at TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_recovery_user ON recovery_codes(user_id, used_at)",
    """
    CREATE TABLE IF NOT EXISTS admin_audit (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        actor_id TEXT,
        actor_username TEXT,
        action TEXT NOT NULL,
        target TEXT NOT NULL DEFAULT '',
        result TEXT NOT NULL,
        details_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_admin_audit_created ON admin_audit(created_at DESC)",
    """
    CREATE TRIGGER IF NOT EXISTS admin_audit_no_update
    BEFORE UPDATE ON admin_audit
    BEGIN
        SELECT RAISE(ABORT, 'admin_audit est append-only');
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS admin_audit_no_delete
    BEFORE DELETE ON admin_audit
    BEGIN
        SELECT RAISE(ABORT, 'admin_audit est append-only');
    END
    """,
]

_MIGRATIONS: Dict[int, List[str]] = {1: _SCHEMA_V1}
_UPDATE_COLUMNS = {
    "username",
    "display_name",
    "role",
    "password_hash",
    "disabled",
    "failed_attempts",
    "locked_until",
    "last_login_at",
    "totp_confirmed_at",
    "totp_last_step",
    "updated_at",
}


class IdentityStore:
    """Base globale du CORE (`core/core.db`) : comptes, rôles, plafonds, audit append-only."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        try:
            self._init_schema()
        except Exception:
            # Ne jamais laisser une connexion ouverte si l'initialisation échoue.
            self._conn.close()
            raise

    # ------------------------------------------------------------------ schema
    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA synchronous=NORMAL;")
            cur.execute("PRAGMA busy_timeout=5000;")
            cur.execute("PRAGMA foreign_keys=ON;")
            version = int(cur.execute("PRAGMA user_version").fetchone()[0])
            if version > CORE_SCHEMA_VERSION:
                raise RuntimeError(
                    f"Base core plus récente que l'application (schéma {version} > {CORE_SCHEMA_VERSION})."
                )
            if version == CORE_SCHEMA_VERSION:
                return
            cur.execute("BEGIN IMMEDIATE")
            try:
                for target in range(version + 1, CORE_SCHEMA_VERSION + 1):
                    for statement in _MIGRATIONS[target]:
                        cur.execute(statement)
                    self._seed_builtin_roles(cur)
                    cur.execute(f"PRAGMA user_version = {target}")
                cur.execute("COMMIT")
            except Exception:
                cur.execute("ROLLBACK")
                raise

    @staticmethod
    def _seed_builtin_roles(cur: sqlite3.Cursor) -> None:
        cur.execute("INSERT OR IGNORE INTO roles(name, label, builtin) VALUES ('owner', 'Propriétaire', 1)")
        cur.execute("INSERT OR IGNORE INTO roles(name, label, builtin) VALUES ('user', 'Utilisateur', 1)")
        for capability in ADMIN_CAPABILITIES:
            cur.execute(
                "INSERT OR IGNORE INTO role_capabilities(role, capability) VALUES ('owner', ?)",
                (capability,),
            )

    @property
    def schema_version(self) -> int:
        with self._lock:
            return int(self._conn.execute("PRAGMA user_version").fetchone()[0])

    # ------------------------------------------------------------------ low level
    def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        with self._lock:
            cur = self._conn.execute(sql, tuple(params))
            return int(cur.lastrowid or 0)

    def query(self, sql: str, params: Iterable[Any] = ()) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(sql, tuple(params)).fetchone()
            return dict(row) if row is not None else None

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass

    # ------------------------------------------------------------------ users
    def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        return self.query_one("SELECT * FROM users WHERE id = ?", (str(user_id),))

    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        return self.query_one("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (str(username).strip(),))

    def get_owner(self) -> Optional[Dict[str, Any]]:
        return self.query_one("SELECT * FROM users WHERE role = 'owner'")

    def username_exists(self, username: str) -> bool:
        row = self.query_one("SELECT id FROM users WHERE username = ? COLLATE NOCASE", (str(username).strip(),))
        return row is not None

    def list_users(self) -> List[Dict[str, Any]]:
        return self.query("SELECT * FROM users ORDER BY CASE role WHEN 'owner' THEN 0 ELSE 1 END, username COLLATE NOCASE")

    def count_users(self) -> int:
        row = self.query_one("SELECT COUNT(*) AS total FROM users")
        return int(row["total"]) if row else 0

    def insert_user(
        self,
        *,
        user_id: str,
        username: str,
        display_name: str,
        role: str,
        password_hash: str,
        created_at: Optional[str] = None,
        updated_at: Optional[str] = None,
        totp_confirmed_at: Optional[str] = None,
    ) -> None:
        now = utc_now_iso()
        self.execute(
            """
            INSERT INTO users
            (id, username, display_name, role, password_hash, disabled, failed_attempts,
             locked_until, last_login_at, totp_confirmed_at, totp_last_step, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 0, 0, NULL, NULL, ?, NULL, ?, ?)
            """,
            (
                str(user_id),
                str(username),
                str(display_name or ""),
                str(role),
                str(password_hash),
                totp_confirmed_at,
                created_at or now,
                updated_at or now,
            ),
        )

    def update_user(self, user_id: str, **fields: Any) -> None:
        if not fields:
            return
        unknown = set(fields) - _UPDATE_COLUMNS
        if unknown:
            raise ValueError(f"Champs utilisateur inconnus : {sorted(unknown)}")
        columns = sorted(fields)
        values: List[Any] = []
        for column in columns:
            value = fields[column]
            if isinstance(value, bool):
                value = int(value)
            values.append(value)
        assignments = ", ".join(f"{column} = ?" for column in columns)
        values.append(str(user_id))
        self.execute(f"UPDATE users SET {assignments} WHERE id = ?", values)

    # ------------------------------------------------------------------ recovery codes
    def add_recovery_codes(self, user_id: str, code_hashes: List[str], created_at: Optional[str] = None) -> None:
        now = created_at or utc_now_iso()
        with self._lock:
            self._conn.executemany(
                "INSERT INTO recovery_codes(user_id, code_hash, used_at, created_at) VALUES (?, ?, NULL, ?)",
                [(str(user_id), str(code_hash), now) for code_hash in code_hashes],
            )

    def unused_recovery_codes(self, user_id: str) -> List[Dict[str, Any]]:
        return self.query(
            "SELECT id, code_hash, created_at FROM recovery_codes WHERE user_id = ? AND used_at IS NULL ORDER BY id",
            (str(user_id),),
        )

    def count_unused_recovery_codes(self, user_id: str) -> int:
        row = self.query_one(
            "SELECT COUNT(*) AS total FROM recovery_codes WHERE user_id = ? AND used_at IS NULL",
            (str(user_id),),
        )
        return int(row["total"]) if row else 0

    def mark_recovery_code_used(self, code_id: int, used_at: Optional[str] = None) -> None:
        self.execute(
            "UPDATE recovery_codes SET used_at = ? WHERE id = ? AND used_at IS NULL",
            (used_at or utc_now_iso(), int(code_id)),
        )

    def delete_recovery_codes(self, user_id: str) -> None:
        self.execute("DELETE FROM recovery_codes WHERE user_id = ?", (str(user_id),))

    # ------------------------------------------------------------------ ceilings
    def get_ceilings(self) -> Dict[str, str]:
        rows = self.query("SELECT capability, mode FROM permission_ceilings")
        return {str(row["capability"]): str(row["mode"]) for row in rows}

    def list_ceilings(self) -> List[Dict[str, Any]]:
        rows = self.query("SELECT * FROM permission_ceilings ORDER BY capability")
        for row in rows:
            try:
                row["scopes"] = json.loads(row.pop("scopes_json") or "[]")
            except ValueError:
                row["scopes"] = []
        return rows

    def set_ceiling(
        self,
        capability: str,
        mode: str,
        scopes_json: str,
        updated_by: Optional[str],
        updated_at: Optional[str] = None,
    ) -> None:
        self.execute(
            """
            INSERT INTO permission_ceilings(capability, mode, scopes_json, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(capability) DO UPDATE SET mode = excluded.mode,
                scopes_json = excluded.scopes_json, updated_at = excluded.updated_at,
                updated_by = excluded.updated_by
            """,
            (str(capability), str(mode), scopes_json, updated_at or utc_now_iso(), updated_by),
        )

    def delete_ceiling(self, capability: str) -> None:
        self.execute("DELETE FROM permission_ceilings WHERE capability = ?", (str(capability),))

    # ------------------------------------------------------------------ audit
    def append_audit(
        self,
        *,
        actor_id: Optional[str],
        actor_username: Optional[str],
        action: str,
        target: str,
        result: str,
        details: Dict[str, Any],
        created_at: Optional[str] = None,
    ) -> int:
        return self.execute(
            """
            INSERT INTO admin_audit
            (actor_id, actor_username, action, target, result, details_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                actor_id,
                actor_username,
                str(action),
                str(target or ""),
                str(result),
                json.dumps(details or {}, ensure_ascii=False, default=str),
                created_at or utc_now_iso(),
            ),
        )

    def list_audit(self, limit: int = 100) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 1000))
        rows = self.query("SELECT * FROM admin_audit ORDER BY id DESC LIMIT ?", (safe_limit,))
        for row in rows:
            try:
                row["details"] = json.loads(row.pop("details_json") or "{}")
            except ValueError:
                row["details"] = {}
        return rows
