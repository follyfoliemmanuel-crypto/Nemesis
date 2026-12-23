from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class LocalDatabase:
    """Base SQLite locale (mode WAL) pour file hors-ligne, anti-doublon et audit."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA synchronous=NORMAL;")

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_tasks (
                    idempotency_key TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    executed_at TEXT NOT NULL
                );
                """
            )

            cur.execute(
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
                );
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS file_moves (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    batch_id TEXT NOT NULL,
                    source_path TEXT NOT NULL,
                    dest_path TEXT NOT NULL,
                    file_hash TEXT,
                    undone INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS sync_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    level TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    synced INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def is_already_processed(self, idempotency_key: str) -> Optional[Dict[str, Any]]:
        """Vérifie si une tâche a déjà été exécutée pour éviter tout doublon."""
        with self._lock:
            row = self._conn.execute(
                "SELECT task_id, action, status, result_json, executed_at FROM processed_tasks WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if not row:
                return None
            return {
                "task_id": row["task_id"],
                "action": row["action"],
                "status": row["status"],
                "result": json.loads(row["result_json"]),
                "executed_at": row["executed_at"],
            }

    def mark_processed(
        self,
        idempotency_key: str,
        task_id: str,
        action: str,
        status: str,
        result: Dict[str, Any],
    ) -> None:
        """Enregistre le résultat d'une tâche exécutée de façon idempotente."""
        with self._lock:
            self._conn.execute(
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
                    json.dumps(result, ensure_ascii=False),
                    utc_now_iso(),
                ),
            )
            self._conn.commit()

    def enqueue_task(
        self,
        idempotency_key: str,
        task_id: str,
        action: str,
        payload: Dict[str, Any],
    ) -> bool:
        """Ajoute une tâche dans la file locale si absente (retourne True si insérée)."""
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
                    json.dumps(payload, ensure_ascii=False),
                    utc_now_iso(),
                ),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def fetch_pending_queue(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Récupère les tâches locales en attente d'exécution."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, idempotency_key, task_id, action, payload_json, attempts
                FROM local_queue
                WHERE status = 'pending'
                ORDER BY id ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "idempotency_key": r["idempotency_key"],
                    "task_id": r["task_id"],
                    "action": r["action"],
                    "payload": json.loads(r["payload_json"]),
                    "attempts": r["attempts"],
                }
                for r in rows
            ]

    def update_queue_status(self, queue_id: int, status: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE local_queue SET status = ?, attempts = attempts + 1 WHERE id = ?",
                (status, queue_id),
            )
            self._conn.commit()

    def add_log(
        self,
        level: str,
        event_type: str,
        message: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Ajoute un événement d'audit local à synchroniser vers le Hub."""
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO sync_logs (level, event_type, message, details_json, synced, created_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (
                    level.upper(),
                    event_type,
                    message,
                    json.dumps(details or {}, ensure_ascii=False),
                    utc_now_iso(),
                ),
            )
            self._conn.commit()

    def get_unsynced_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, level, event_type, message, details_json, created_at
                FROM sync_logs
                WHERE synced = 0
                ORDER BY id ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "level": r["level"],
                    "event_type": r["event_type"],
                    "message": r["message"],
                    "details": json.loads(r["details_json"]),
                    "created_at": r["created_at"],
                }
                for r in rows
            ]

    def mark_logs_synced(self, log_ids: List[int]) -> None:
        if not log_ids:
            return
        placeholders = ",".join("?" for _ in log_ids)
        with self._lock:
            self._conn.execute(
                f"UPDATE sync_logs SET synced = 1 WHERE id IN ({placeholders})",
                log_ids,
            )
            self._conn.commit()

    def record_file_move(
        self,
        batch_id: str,
        source_path: str,
        dest_path: str,
        file_hash: str,
    ) -> None:
        """Enregistre un déplacement de fichier pour permettre l'annulation (Undo)."""
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO file_moves (batch_id, source_path, dest_path, file_hash, undone, created_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (batch_id, source_path, dest_path, file_hash, utc_now_iso()),
            )
            self._conn.commit()

    def get_batch_moves(self, batch_id: str) -> List[Dict[str, Any]]:
        """Retourne les déplacements non annulés d'un lot donné (ordre inverse)."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, batch_id, source_path, dest_path, file_hash, created_at
                FROM file_moves
                WHERE batch_id = ? AND undone = 0
                ORDER BY id DESC
                """,
                (batch_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_latest_active_batch_id(self) -> Optional[str]:
        """Retourne l'identifiant du dernier lot de classement encore annulable."""
        with self._lock:
            row = self._conn.execute(
                "SELECT batch_id FROM file_moves WHERE undone = 0 ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return str(row["batch_id"]) if row else None

    def mark_move_undone(self, move_id: int) -> None:
        with self._lock:
            self._conn.execute("UPDATE file_moves SET undone = 1 WHERE id = ?", (move_id,))
            self._conn.commit()

    def backup_to(self, backup_dir: Path) -> Path:
        """Crée une sauvegarde cohérente à chaud de la base SQLite locale."""
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        target = backup_dir / f"nemesis_agent_{stamp}.db"
        with self._lock:
            dest_conn = sqlite3.connect(str(target))
            try:
                self._conn.backup(dest_conn)
            finally:
                dest_conn.close()
        return target

    def close(self) -> None:
        with self._lock:
            self._conn.close()
