from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List

from agent_config import AgentConfig
from doc_processor import process_excel_file, process_pdf_file
from file_sorter import classify_extension, sort_folder, undo_sort_batch
from local_db import LocalDatabase
from security import is_action_allowed, is_safe_path, is_temporary_file

logger = logging.getLogger("nemesis.executor")


class TaskExecutor:
    """Exécute uniquement les actions autorisées avec idempotence stricte."""

    def __init__(self, config: AgentConfig, db: LocalDatabase) -> None:
        self.config = config
        self.db = db

    def execute(
        self,
        idempotency_key: str,
        task_id: str,
        action: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        # 1. Anti-doublon strict
        existing = self.db.is_already_processed(idempotency_key)
        if existing is not None:
            logger.info("Tâche déjà exécutée (idempotence) : %s", idempotency_key)
            return {
                "task_id": task_id,
                "status": existing["status"],
                "deduplicated": True,
                "result": existing["result"],
            }

        # 2. Liste blanche stricte
        if not is_action_allowed(action):
            result = {"error": f"Action refusée par la politique de sécurité : {action}"}
            self.db.add_log("WARNING", "security_block", result["error"], {"task_id": task_id})
            self.db.mark_processed(idempotency_key, task_id, action, "rejected", result)
            return {"task_id": task_id, "status": "rejected", "result": result}

        # 3. Dispatch sécurisé
        if action == "ping":
            result = {"pong": True, "agent_id": self.config.agent_id}
            status = "completed"
        elif action == "scan_folder":
            result = self._scan_folder(payload)
            status = "completed" if "error" not in result else "failed"
        elif action == "sort_downloads":
            result = self._sort_downloads(payload)
            status = "completed" if "error" not in result else "failed"
        elif action == "undo_batch":
            batch_id = payload.get("batch_id")
            result = undo_sort_batch(str(batch_id) if batch_id else None, self.db)
            status = "completed" if "error" not in result else "failed"
        elif action == "process_pdf":
            result = self._process_document("pdf", payload)
            status = "completed" if "error" not in result else "failed"
        elif action == "process_excel":
            result = self._process_document("excel", payload)
            status = "completed" if "error" not in result else "failed"
        else:
            result = {"error": f"Action non implémentée : {action}"}
            status = "failed"

        self.db.mark_processed(idempotency_key, task_id, action, status, result)
        self.db.add_log("INFO", f"task_{action}", f"Tâche {action} ({status})", result)
        return {"task_id": task_id, "status": status, "result": result}

    def _scan_folder(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        allowed_roots = self.config.resolved_watched_folders()
        raw_folder = payload.get("folder")
        target = Path(raw_folder).expanduser().resolve() if raw_folder else allowed_roots[0]

        if not is_safe_path(target, allowed_roots):
            return {"error": f"Accès refusé hors des dossiers autorisés : {target}"}

        if not target.exists() or not target.is_dir():
            return {"error": f"Dossier introuvable : {target}"}

        summary: Dict[str, int] = {}
        total_files = 0
        ignored_temp = 0

        for item in target.iterdir():
            if not item.is_file():
                continue
            if is_temporary_file(
                item,
                self.config.ignored_extensions,
                self.config.ignored_prefixes,
            ):
                ignored_temp += 1
                continue

            cat = classify_extension(item.suffix)
            summary[cat] = summary.get(cat, 0) + 1
            total_files += 1

        return {
            "folder": str(target),
            "total_files": total_files,
            "ignored_temporary": ignored_temp,
            "categories": summary,
        }

    def _sort_downloads(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        allowed_roots = self.config.resolved_watched_folders()
        raw_folder = payload.get("folder")
        target = Path(raw_folder).expanduser().resolve() if raw_folder else allowed_roots[0]

        if not is_safe_path(target, allowed_roots):
            return {"error": f"Accès refusé hors des dossiers autorisés : {target}"}

        if not target.exists() or not target.is_dir():
            return {"error": f"Dossier introuvable : {target}"}

        dry_run = bool(payload.get("dry_run", self.config.dry_run_default))
        clean_names = bool(payload.get("clean_names", True))
        detect_duplicates = bool(payload.get("detect_duplicates", True))

        return sort_folder(
            target_dir=target,
            config=self.config,
            db=self.db,
            dry_run=dry_run,
            clean_names=clean_names,
            detect_duplicates=detect_duplicates,
        )

    def _process_document(self, kind: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        raw_path = payload.get("file_path")
        if not raw_path:
            return {"error": "Paramètre 'file_path' requis."}

        allowed_roots = self.config.resolved_watched_folders()
        target = Path(str(raw_path)).expanduser().resolve()
        if not is_safe_path(target, allowed_roots):
            return {"error": f"Accès refusé hors des dossiers autorisés : {target}"}

        if kind == "pdf":
            max_pages = int(payload.get("max_pages", 10))
            return process_pdf_file(target, max_pages=max_pages)
        sample_rows = int(payload.get("sample_rows", 5))
        return process_excel_file(target, sample_rows=sample_rows)
