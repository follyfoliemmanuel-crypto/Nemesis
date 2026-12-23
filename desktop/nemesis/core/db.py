from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SCHEMA_VERSION = 2

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS processed_tasks (
        idempotency_key TEXT PRIMARY KEY,
        task_id TEXT NOT NULL,
        action TEXT NOT NULL,
        status TEXT NOT NULL,
        result_json TEXT NOT NULL,
        executed_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS local_queue (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        idempotency_key TEXT UNIQUE NOT NULL,
        task_id TEXT NOT NULL,
        action TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        attempts INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS file_moves (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        batch_id TEXT NOT NULL,
        source_path TEXT NOT NULL,
        dest_path TEXT NOT NULL,
        file_hash TEXT,
        undone INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS activity_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        level TEXT NOT NULL,
        event_type TEXT NOT NULL,
        message TEXT NOT NULL,
        details_json TEXT NOT NULL DEFAULT '{}',
        synced INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS rules (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        trigger_type TEXT NOT NULL,
        trigger_json TEXT NOT NULL DEFAULT '{}',
        conditions_json TEXT NOT NULL DEFAULT '{}',
        action_type TEXT NOT NULL,
        action_json TEXT NOT NULL DEFAULT '{}',
        scope_json TEXT NOT NULL DEFAULT '{}',
        policy TEXT NOT NULL DEFAULT 'inherit',
        enabled INTEGER NOT NULL DEFAULT 1,
        last_run_at TEXT,
        next_run_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS rule_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        rule_id TEXT NOT NULL,
        trigger TEXT NOT NULL,
        status TEXT NOT NULL,
        message TEXT NOT NULL DEFAULT '',
        details_json TEXT NOT NULL DEFAULT '{}',
        started_at TEXT NOT NULL,
        finished_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS permissions (
        capability TEXT PRIMARY KEY,
        mode TEXT NOT NULL,
        scopes_json TEXT NOT NULL DEFAULT '[]',
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS permission_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        capability TEXT NOT NULL,
        action TEXT NOT NULL,
        outcome TEXT NOT NULL,
        details_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS pending_confirmations (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        capability TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        payload_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL,
        resolved_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS integrations (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        name TEXT NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 0,
        config_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS ai_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        provider TEXT NOT NULL DEFAULT 'none',
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_activity_created ON activity_logs (created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_moves_batch ON file_moves (batch_id)",
    "CREATE INDEX IF NOT EXISTS idx_rule_runs_rule ON rule_runs (rule_id, id DESC)",
    "CREATE INDEX IF NOT EXISTS idx_queue_status ON local_queue (status, id)",
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class LocalDatabase:
    """Base SQLite locale (WAL) : idempotence, historique, règles, permissions, logs."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA synchronous=NORMAL;")
            cur.execute("PRAGMA foreign_keys=ON;")
            existing = self._column_names("activity_logs")
            for stmt in SCHEMA_STATEMENTS:
                cur.execute(stmt)
            # Migration additive : anciennes bases sans colonne synced.
            if existing and "synced" not in existing:
                cur.execute("ALTER TABLE activity_logs ADD COLUMN synced INTEGER NOT NULL DEFAULT 0")
            cur.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self._conn.commit()

    def _column_names(self, table: str) -> set[str]:
        try:
            rows = self._conn.execute(f"PRAGMA table_info({table})").fetchall()
            return {str(r["name"]) for r in rows}
        except sqlite3.Error:
            return set()

    # ------------------------------------------------------------------ basics
    def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        with self._lock:
            cur = self._conn.execute(sql, tuple(params))
            self._conn.commit()
            return cur.rowcount

    def query(self, sql: str, params: Iterable[Any] = ()) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(sql, tuple(params)).fetchall()
            return [dict(r) for r in rows]

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(sql, tuple(params)).fetchone()
            return dict(row) if row else None

    def get_setting(self, key: str) -> Optional[str]:
        row = self.query_one("SELECT value FROM settings WHERE key = ?", (key,))
        return row["value"] if row else None

    def set_setting(self, key: str, value: str) -> None:
        self.execute(
            """
            INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (key, value, utc_now_iso()),
        )

    def table_count(self, table: str) -> int:
        allowed = {
            "processed_tasks",
            "local_queue",
            "file_moves",
            "activity_logs",
            "rules",
            "rule_runs",
            "permissions",
            "permission_events",
            "pending_confirmations",
            "settings",
            "integrations",
            "ai_messages",
        }
        if table not in allowed:
            raise ValueError("Table inconnue")
        row = self.query_one(f"SELECT COUNT(*) AS c FROM {table}")
        return int(row["c"]) if row else 0

    # ------------------------------------------------------------------ logs
    def add_log(
        self,
        level: str,
        event_type: str,
        message: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO activity_logs (level, event_type, message, details_json, synced, created_at) "
                "VALUES (?, ?, ?, ?, 0, ?)",
                (
                    level.upper(),
                    event_type,
                    message,
                    json.dumps(details or {}, ensure_ascii=False, default=str),
                    utc_now_iso(),
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def _decode_log(self, row: Dict[str, Any]) -> Dict[str, Any]:
        try:
            row["details"] = json.loads(row.pop("details_json") or "{}")
        except ValueError:
            row["details"] = {}
        return row

    def list_logs(
        self,
        limit: int = 100,
        event_prefix: Optional[str] = None,
        level: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if event_prefix:
            clauses.append("event_type LIKE ?")
            params.append(f"{event_prefix}%")
        if level:
            clauses.append("level = ?")
            params.append(level.upper())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.query(
            f"SELECT * FROM activity_logs {where} ORDER BY id DESC LIMIT ?",
            (*params, max(1, min(limit, 1000))),
        )
        return [self._decode_log(r) for r in rows]

    def get_unsynced_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        rows = self.query(
            "SELECT * FROM activity_logs WHERE synced = 0 ORDER BY id ASC LIMIT ?",
            (max(1, min(limit, 500)),),
        )
        return [self._decode_log(r) for r in rows]

    def mark_logs_synced(self, log_ids: List[int]) -> None:
        if not log_ids:
            return
        placeholders = ",".join("?" for _ in log_ids)
        with self._lock:
            self._conn.execute(
                f"UPDATE activity_logs SET synced = 1 WHERE id IN ({placeholders})", tuple(log_ids)
            )
            self._conn.commit()

    # ------------------------------------------------------------------ tasks / queue
    def is_already_processed(self, idempotency_key: str) -> Optional[Dict[str, Any]]:
        row = self.query_one(
            "SELECT task_id, action, status, result_json, executed_at FROM processed_tasks "
            "WHERE idempotency_key = ?",
            (idempotency_key,),
        )
        if not row:
            return None
        try:
            result = json.loads(row.pop("result_json"))
        except ValueError:
            result = {}
        row["result"] = result
        return row

    def mark_processed(
        self,
        idempotency_key: str,
        task_id: str,
        action: str,
        status: str,
        result: Dict[str, Any],
    ) -> None:
        self.execute(
            """
            INSERT OR REPLACE INTO processed_tasks
            (idempotency_key, task_id, action, status, result_json, executed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                idempotency_key,
                task_id,
                action,
                status,
                json.dumps(result, ensure_ascii=False, default=str),
                utc_now_iso(),
            ),
        )

    def enqueue_task(
        self,
        idempotency_key: str,
        task_id: str,
        action: str,
        payload: Dict[str, Any],
    ) -> bool:
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO local_queue
                (idempotency_key, task_id, action, payload_json, status, attempts, created_at)
                VALUES (?, ?, ?, ?, 'pending', 0, ?)
                """,
                (
                    idempotency_key,
                    task_id,
                    action,
                    json.dumps(payload, ensure_ascii=False, default=str),
                    utc_now_iso(),
                ),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def fetch_pending_queue(self, limit: int = 20) -> List[Dict[str, Any]]:
        rows = self.query(
            """
            SELECT id, idempotency_key, task_id, action, payload_json, attempts
            FROM local_queue
            WHERE status = 'pending'
            ORDER BY id ASC
            LIMIT ?
            """,
            (max(1, min(limit, 100)),),
        )
        out: List[Dict[str, Any]] = []
        for r in rows:
            try:
                payload = json.loads(r.pop("payload_json"))
            except ValueError:
                payload = {}
            r["payload"] = payload if isinstance(payload, dict) else {}
            out.append(r)
        return out

    def update_queue_status(self, queue_id: int, status: str) -> None:
        self.execute(
            "UPDATE local_queue SET status = ?, attempts = attempts + 1 WHERE id = ?",
            (status, queue_id),
        )

    # ------------------------------------------------------------------ file moves / undo
    def record_file_move(
        self,
        batch_id: str,
        source_path: str,
        dest_path: str,
        file_hash: str,
    ) -> None:
        self.execute(
            "INSERT INTO file_moves (batch_id, source_path, dest_path, file_hash, undone, created_at) "
            "VALUES (?, ?, ?, ?, 0, ?)",
            (batch_id, source_path, dest_path, file_hash, utc_now_iso()),
        )

    def get_batch_moves(self, batch_id: str) -> List[Dict[str, Any]]:
        return self.query(
            "SELECT id, batch_id, source_path, dest_path, file_hash, created_at FROM file_moves "
            "WHERE batch_id = ? AND undone = 0 ORDER BY id DESC",
            (batch_id,),
        )

    def get_latest_active_batch_id(self) -> Optional[str]:
        row = self.query_one(
            "SELECT batch_id FROM file_moves WHERE undone = 0 ORDER BY id DESC LIMIT 1"
        )
        return str(row["batch_id"]) if row else None

    def mark_move_undone(self, move_id: int) -> None:
        self.execute("UPDATE file_moves SET undone = 1 WHERE id = ?", (move_id,))

    def list_batches(self, limit: int = 15) -> List[Dict[str, Any]]:
        return self.query(
            """
            SELECT batch_id, COUNT(*) AS total, SUM(CASE WHEN undone = 0 THEN 1 ELSE 0 END) AS active,
                   MAX(created_at) AS created_at
            FROM file_moves
            GROUP BY batch_id
            ORDER BY MAX(id) DESC
            LIMIT ?
            """,
            (max(1, min(limit, 100)),),
        )

    # ------------------------------------------------------------------ rules
    def list_rules(self) -> List[Dict[str, Any]]:
        rows = self.query("SELECT * FROM rules ORDER BY created_at DESC")
        for row in rows:
            for key in ("trigger", "conditions", "action", "scope"):
                source = f"{key}_json"
                raw = row.pop(source, "{}")
                try:
                    row[key] = json.loads(raw or "{}")
                except ValueError:
                    row[key] = {}
            row["enabled"] = bool(row.get("enabled"))
        return rows

    def get_rule(self, rule_id: str) -> Optional[Dict[str, Any]]:
        row = self.query_one("SELECT * FROM rules WHERE id = ?", (rule_id,))
        if not row:
            return None
        for key in ("trigger", "conditions", "action", "scope"):
            raw = row.pop(f"{key}_json", "{}")
            try:
                row[key] = json.loads(raw or "{}")
            except ValueError:
                row[key] = {}
        row["enabled"] = bool(row.get("enabled"))
        return row

    def add_rule_run(
        self,
        rule_id: str,
        trigger: str,
        status: str,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        started_at: Optional[str] = None,
    ) -> int:
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO rule_runs (rule_id, trigger, status, message, details_json, started_at, finished_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    rule_id,
                    trigger,
                    status,
                    message,
                    json.dumps(details or {}, ensure_ascii=False, default=str),
                    started_at or now,
                    now,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def list_rule_runs(self, rule_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        if rule_id:
            rows = self.query(
                "SELECT * FROM rule_runs WHERE rule_id = ? ORDER BY id DESC LIMIT ?",
                (rule_id, max(1, min(limit, 500))),
            )
        else:
            rows = self.query(
                "SELECT * FROM rule_runs ORDER BY id DESC LIMIT ?", (max(1, min(limit, 500)),)
            )
        for row in rows:
            try:
                row["details"] = json.loads(row.pop("details_json") or "{}")
            except ValueError:
                row["details"] = {}
        return rows

    # ------------------------------------------------------------------ AI memory
    def add_ai_message(self, role: str, content: str, provider: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO ai_messages (role, content, provider, created_at) VALUES (?, ?, ?, ?)",
                (role, content, provider, utc_now_iso()),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def list_ai_messages(self, limit: int = 100) -> List[Dict[str, Any]]:
        rows = self.query(
            "SELECT id, role, content, provider, created_at FROM ai_messages ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 500)),),
        )
        rows.reverse()
        return rows

    def clear_ai_messages(self) -> None:
        self.execute("DELETE FROM ai_messages")

    # ------------------------------------------------------------------ backup
    def backup_to(self, backup_dir: Path) -> Path:
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = backup_dir / f"nemesis_backup_{stamp}.db"
        with self._lock:
            dest_conn = sqlite3.connect(str(target))
            try:
                self._conn.backup(dest_conn)
            finally:
                dest_conn.close()
        return target

    def dump_tables(self) -> Dict[str, Any]:
        tables = [
            "processed_tasks",
            "file_moves",
            "activity_logs",
            "rules",
            "rule_runs",
            "permissions",
            "permission_events",
            "pending_confirmations",
            "settings",
            "integrations",
            "ai_messages",
        ]
        return {table: self.query(f"SELECT * FROM {table}") for table in tables}

    def wipe_user_data(self) -> None:
        """Efface les données applicatives locales (la config est gérée par l'appelant)."""
        with self._lock:
            for table in (
                "ai_messages",
                "rule_runs",
                "rules",
                "permission_events",
                "permissions",
                "pending_confirmations",
                "integrations",
                "activity_logs",
                "file_moves",
                "processed_tasks",
                "local_queue",
                "settings",
            ):
                self._conn.execute(f"DELETE FROM {table}")
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------ legacy import
    def import_legacy_agent_data(self, legacy_db: Path) -> Dict[str, int]:
        """Importe les données de l'ancien agent Windows sans les modifier."""
        result = {"moves": 0, "logs": 0, "processed_tasks": 0}
        if not legacy_db.exists():
            return result
        if self.get_setting("legacy_imported") == "1":
            return result
        src = sqlite3.connect(f"file:{legacy_db.as_posix()}?mode=ro", uri=True)
        src.row_factory = sqlite3.Row
        try:
            tables = {
                row["name"]
                for row in src.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            with self._lock:
                if "processed_tasks" in tables:
                    for row in src.execute("SELECT * FROM processed_tasks").fetchall():
                        cur = self._conn.execute(
                            "INSERT OR IGNORE INTO processed_tasks VALUES (?, ?, ?, ?, ?, ?)",
                            (
                                row["idempotency_key"],
                                row["task_id"],
                                row["action"],
                                row["status"],
                                row["result_json"],
                                row["executed_at"],
                            ),
                        )
                        result["processed_tasks"] += cur.rowcount
                if "file_moves" in tables:
                    existing_moves = self._conn.execute("SELECT COUNT(*) AS c FROM file_moves").fetchone()["c"]
                    if existing_moves == 0:
                        for row in src.execute("SELECT * FROM file_moves ORDER BY id ASC").fetchall():
                            self._conn.execute(
                                "INSERT INTO file_moves (batch_id, source_path, dest_path, file_hash, undone, created_at) "
                                "VALUES (?, ?, ?, ?, ?, ?)",
                                (
                                    row["batch_id"],
                                    row["source_path"],
                                    row["dest_path"],
                                    row["file_hash"],
                                    row["undone"],
                                    row["created_at"],
                                ),
                            )
                            result["moves"] += 1
                if "sync_logs" in tables:
                    for row in src.execute(
                        "SELECT level, event_type, message, details_json, created_at FROM sync_logs "
                        "ORDER BY id DESC LIMIT 500"
                    ).fetchall():
                        self._conn.execute(
                            "INSERT INTO activity_logs (level, event_type, message, details_json, synced, created_at) "
                            "VALUES (?, ?, ?, ?, 1, ?)",
                            (
                                row["level"],
                                f"legacy_{row['event_type']}",
                                row["message"],
                                row["details_json"] or "{}",
                                row["created_at"],
                            ),
                        )
                        result["logs"] += 1
                self._conn.execute(
                    "INSERT INTO settings (key, value, updated_at) VALUES ('legacy_imported', '1', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = '1', updated_at = excluded.updated_at",
                    (utc_now_iso(),),
                )
                self._conn.commit()
        finally:
            src.close()
        return result
