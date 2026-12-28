from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from nemesis.core.db import LocalDatabase
from nemesis.engine.doc_processor import process_excel_file, process_pdf_file
from nemesis.engine.sorter import (
    classify_extension,
    organize_single_file,
    rename_single_file,
    sort_folder,
    undo_sort_batch,
)
from nemesis.security.permissions import PermissionManager
from nemesis.security.safety import is_safe_path, is_temporary_file

logger = logging.getLogger("nemesis.executor")

ALLOWED_ACTIONS = {
    "ping",
    "scan_folder",
    "sort_downloads",
    "undo_batch",
    "organize_file",
    "move_file",
    "rename_file",
    "process_pdf",
    "process_excel",
    "notify",
}

ACTION_LABELS = {
    "ping": "Vérification de l'assistant",
    "scan_folder": "Analyse d'un dossier",
    "sort_downloads": "Classement de fichiers",
    "undo_batch": "Annulation d'un lot de déplacements",
    "organize_file": "Organisation d'un fichier",
    "move_file": "Déplacement d'un fichier",
    "rename_file": "Renommage d'un fichier",
    "process_pdf": "Analyse d'un PDF",
    "process_excel": "Analyse d'un classeur Excel",
    "notify": "Notification",
}

STATUS_LABELS = {"completed": "réussi", "failed": "échec"}

SEVERITY = {"allowed": 0, "confirm": 1, "denied": 2}


class TaskExecutor:
    """Exécute uniquement les actions autorisées, avec permissions et idempotence."""

    def __init__(
        self,
        config: Dict[str, Any],
        db: LocalDatabase,
        permissions: PermissionManager,
        reports_dir: Path,
    ) -> None:
        self.config = config
        self.db = db
        self.permissions = permissions
        self.reports_dir = Path(reports_dir)
        # Notification Windows (titre, message), fournie par le service.
        self.notifier: Optional[Callable[[str, str], Any]] = None

    # ------------------------------------------------------------------ public
    def execute(
        self,
        idempotency_key: str,
        task_id: str,
        action: str,
        payload: Optional[Dict[str, Any]] = None,
        *,
        auto_approved: bool = False,
        user_confirmed: bool = False,
    ) -> Dict[str, Any]:
        payload = dict(payload or {})
        rule_id = payload.pop("_rule_id", None)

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
        if action not in ALLOWED_ACTIONS:
            result = {"error": f"Action refusée par la politique de sécurité : {action}"}
            self.db.add_log("WARNING", "security_block", result["error"], {"task_id": task_id})
            self.db.mark_processed(idempotency_key, task_id, action, "rejected", result)
            return {"task_id": task_id, "status": "rejected", "result": result}

        # 3. Préparation / validation des chemins
        try:
            normalized, prep_error = self._preflight(action, payload)
        except (OSError, RuntimeError, ValueError):
            normalized, prep_error = payload, "Chemin de fichier ou de dossier invalide."
        if prep_error:
            result = {"error": prep_error}
            self.db.mark_processed(idempotency_key, task_id, action, "failed", result)
            self.db.add_log("WARNING", f"task_{action}", prep_error, {"task_id": task_id})
            return {"task_id": task_id, "status": "failed", "result": result}

        # 4. Contrôle des permissions (le mode le plus restrictif gagne)
        required = self._required_permissions(action, normalized)
        decision = "allowed"
        denied_cap = None
        for capability, target in required:
            verdict = self.permissions.check(
                capability,
                target_path=target,
                allowed_roots=self.allowed_roots,
                override="auto" if auto_approved else None,
            )
            if SEVERITY.get(verdict, 2) > SEVERITY.get(decision, 0):
                decision = verdict
                if verdict == "denied":
                    denied_cap = capability

        if decision == "denied":
            label = denied_cap or "permission"
            result = {"error": f"Permission refusée : {label}"}
            self.permissions.record(
                label, "task_blocked", "denied", {"task_id": task_id, "action": action}
            )
            self.db.mark_processed(idempotency_key, task_id, action, "rejected", result)
            self.db.add_log("WARNING", "permission_denied", result["error"], {"task_id": task_id, "action": action})
            return {"task_id": task_id, "status": "rejected", "result": result}

        # `auto_approved` (règle automatique) ne lève que la confirmation demandée par l'utilisateur ;
        # une confirmation exigée par l'administrateur attend toujours un accord explicite.
        if decision == "confirm" and not user_confirmed:
            confirmation = self._request_task_confirmation(
                idempotency_key, task_id, action, normalized, rule_id
            )
            result = {
                "confirmation_required": True,
                "confirmation_id": confirmation["id"],
                "message": "Confirmation de l'utilisateur requise avant exécution.",
            }
            self.db.mark_processed(idempotency_key, task_id, action, "pending_confirmation", result)
            return {"task_id": task_id, "status": "pending_confirmation", "result": result}

        # 5. Dispatch sécurisé
        try:
            result, status = self._dispatch(action, normalized, rule_id)
        except Exception as exc:  # garde-fou : aucune exception ne doit tuer la boucle locale
            logger.exception("Erreur d'exécution de %s", action)
            result, status = {"error": f"Erreur interne : {exc}"}, "failed"

        self.db.mark_processed(idempotency_key, task_id, action, status, result)
        errors = result.get("errors") if isinstance(result.get("errors"), list) else []
        level = "INFO" if status == "completed" and not errors else "WARNING"
        label = STATUS_LABELS.get(status, status)
        if status == "completed" and errors:
            label = f"réussi en partie, {len(errors)} fichier(s) laissé(s) de côté"
        self.db.add_log(level, f"task_{action}", f"{ACTION_LABELS.get(action, action)} ({label})", result)
        return {"task_id": task_id, "status": status, "result": result}

    # ------------------------------------------------------------------ helpers
    @property
    def allowed_roots(self) -> List[Path]:
        roots: List[Path] = []
        for raw in self.config.get("watched_folders", []):
            try:
                roots.append(Path(str(raw)).expanduser().resolve())
            except (OSError, RuntimeError):
                continue
        return roots

    def _move_scope_roots(self) -> List[Path]:
        roots = list(self.allowed_roots)
        for scope in self.permissions.get("files.move").get("scopes", []):
            try:
                roots.append(Path(str(scope)).expanduser().resolve())
            except (OSError, RuntimeError):
                continue
        return roots

    def _ignored(self) -> Tuple[List[str], List[str]]:
        return (
            list(self.config.get("ignored_extensions", [])),
            list(self.config.get("ignored_prefixes", [])),
        )

    def _preflight(self, action: str, payload: Dict[str, Any]) -> Tuple[Dict[str, Any], Optional[str]]:
        normalized = dict(payload)
        if action in ("ping", "notify"):
            return normalized, None

        if action in ("scan_folder", "sort_downloads"):
            roots = self.allowed_roots
            raw_folder = payload.get("folder")
            if raw_folder:
                target = Path(str(raw_folder)).expanduser().resolve()
            elif roots:
                target = roots[0]
            else:
                return normalized, "Aucun dossier surveillé n'est configuré."
            if not is_safe_path(target, roots):
                return normalized, f"Accès refusé hors des dossiers autorisés : {target}"
            if not target.exists() or not target.is_dir():
                return normalized, f"Dossier introuvable : {target}"
            normalized["folder"] = str(target)
            if action == "sort_downloads":
                normalized["dry_run"] = bool(payload.get("dry_run", self.config.get("dry_run_default", True)))
                only_files = payload.get("only_files")
                if only_files is not None:
                    if not isinstance(only_files, list) or any(not isinstance(n, str) for n in only_files):
                        return normalized, "Sélection de fichiers invalide."
                    normalized["only_files"] = list(only_files)
            return normalized, None

        if action in ("process_pdf", "process_excel"):
            raw_path = payload.get("file_path")
            if not raw_path:
                return normalized, "Paramètre 'file_path' requis."
            target = Path(str(raw_path)).expanduser().resolve()
            if not is_safe_path(target, self.allowed_roots):
                return normalized, f"Accès refusé hors des dossiers autorisés : {target}"
            if not target.exists() or not target.is_file():
                return normalized, f"Fichier introuvable : {target}"
            if action == "process_pdf":
                try:
                    normalized["max_pages"] = max(1, min(200, int(payload.get("max_pages", 10))))
                except (TypeError, ValueError):
                    normalized["max_pages"] = 10
            else:
                try:
                    normalized["sample_rows"] = max(1, min(100, int(payload.get("sample_rows", 5))))
                except (TypeError, ValueError):
                    normalized["sample_rows"] = 5
            normalized["file_path"] = str(target)
            return normalized, None

        if action == "organize_file":
            raw_path = payload.get("file_path")
            if not raw_path:
                return normalized, "Paramètre 'file_path' requis."
            target = Path(str(raw_path)).expanduser().resolve()
            if not is_safe_path(target, self.allowed_roots):
                return normalized, f"Accès refusé hors des dossiers autorisés : {target}"
            if not target.exists() or not target.is_file():
                return normalized, f"Fichier introuvable : {target}"
            dest = payload.get("destination_folder")
            if dest:
                dest_path = Path(str(dest)).expanduser().resolve()
                scope_roots = self._move_scope_roots()
                if not is_safe_path(dest_path, scope_roots):
                    return normalized, f"Destination hors du périmètre autorisé : {dest_path}"
                normalized["destination_folder"] = str(dest_path)
            base = payload.get("base_folder")
            if base:
                base_path = Path(str(base)).expanduser().resolve()
                if not is_safe_path(base_path, self._move_scope_roots()):
                    return normalized, f"Destination hors du périmètre autorisé : {base_path}"
                normalized["base_folder"] = str(base_path)
            normalized["file_path"] = str(target)
            return normalized, None

        if action == "move_file":
            raw_path = payload.get("file_path")
            dest = payload.get("destination_folder")
            if not raw_path or not dest:
                return normalized, "Paramètres 'file_path' et 'destination_folder' requis."
            target = Path(str(raw_path)).expanduser().resolve()
            if not is_safe_path(target, self.allowed_roots):
                return normalized, f"Accès refusé hors des dossiers autorisés : {target}"
            if not target.exists() or not target.is_file():
                return normalized, f"Fichier introuvable : {target}"
            dest_path = Path(str(dest)).expanduser().resolve()
            scope_roots = self._move_scope_roots()
            if not is_safe_path(dest_path, scope_roots):
                return normalized, f"Destination hors du périmètre autorisé : {dest_path}"
            normalized["file_path"] = str(target)
            normalized["destination_folder"] = str(dest_path)
            return normalized, None

        if action == "rename_file":
            raw_path = payload.get("file_path")
            if not raw_path:
                return normalized, "Paramètre 'file_path' requis."
            target = Path(str(raw_path)).expanduser().resolve()
            if not is_safe_path(target, self.allowed_roots):
                return normalized, f"Accès refusé hors des dossiers autorisés : {target}"
            if not target.exists() or not target.is_file():
                return normalized, f"Fichier introuvable : {target}"
            normalized["file_path"] = str(target)
            return normalized, None

        if action == "undo_batch":
            batch_id = payload.get("batch_id") or self.db.get_latest_active_batch_id()
            if not batch_id:
                return normalized, "Aucun lot de déplacements à annuler."
            moves = self.db.get_batch_moves(str(batch_id))
            if not moves:
                return normalized, f"Aucun déplacement actif pour le lot '{batch_id}'."
            for move in moves:
                # Le fichier peut être allé dans un « autre dossier autorisé » : il doit pouvoir en revenir.
                if not is_safe_path(Path(move["source_path"]), self.allowed_roots) or not is_safe_path(
                    Path(move["dest_path"]), self._move_scope_roots()
                ):
                    return normalized, "Le lot contient des chemins hors du périmètre autorisé."
            normalized["batch_id"] = str(batch_id)
            return normalized, None

        return normalized, f"Action non prise en charge : {action}"

    def _required_permissions(self, action: str, payload: Dict[str, Any]) -> List[Tuple[str, Optional[Path]]]:
        if action in ("ping", "notify"):
            return []
        if action == "scan_folder":
            return [("files.read", Path(payload["folder"]))]
        if action == "sort_downloads":
            target = Path(payload["folder"])
            if payload.get("dry_run", True):
                return [("files.read", target)]
            return [
                ("files.read", target),
                ("files.organize", target),
                ("files.move", target),
            ]
        if action == "undo_batch":
            return [("files.move", None)]
        if action == "process_pdf" or action == "process_excel":
            return [("files.read", Path(payload["file_path"]))]
        if action == "organize_file":
            target = Path(payload["file_path"])
            caps: List[Tuple[str, Optional[Path]]] = [
                ("files.read", target),
                ("files.organize", target),
            ]
            if payload.get("destination_folder"):
                dest = Path(payload["destination_folder"])
                if Path(dest).resolve() != target.parent.resolve():
                    caps.append(("files.move", dest))
                else:
                    caps.append(("files.move", target))
            else:
                caps.append(("files.move", Path(payload.get("base_folder") or target)))
            return caps
        if action == "move_file":
            return [
                ("files.read", Path(payload["file_path"])),
                ("files.move", Path(payload["destination_folder"])),
            ]
        if action == "rename_file":
            return [
                ("files.read", Path(payload["file_path"])),
                ("files.rename", Path(payload["file_path"])),
            ]
        return [("system.settings", None)]

    def _request_task_confirmation(
        self,
        idempotency_key: str,
        task_id: str,
        action: str,
        payload: Dict[str, Any],
        rule_id: Optional[str],
    ) -> Dict[str, Any]:
        description = (
            f"Action demandée : {ACTION_LABELS.get(action, action)}. "
            "Vérifie les chemins concernés avant d'autoriser."
        )
        if rule_id and self.notifier is not None:
            self.notifier("Une automatisation attend ton accord", ACTION_LABELS.get(action, action))
        details = {"action": action, "payload": payload}
        return self.permissions.request_confirmation(
            kind="task",
            capability="files.move" if action in ("move_file", "undo_batch", "sort_downloads", "organize_file") else "files.rename",
            title=f"Confirmer : {ACTION_LABELS.get(action, action)}",
            description=description,
            payload={
                "idempotency_key": f"{idempotency_key}:confirmed",
                "original_key": idempotency_key,
                "task_id": task_id,
                "action": action,
                "payload": payload,
                "rule_id": rule_id,
                "details": details,
            },
        )

    def approve_confirmation(self, confirmation: Dict[str, Any]) -> Dict[str, Any]:
        """Exécute une confirmation approuvée (kind='task')."""
        if confirmation.get("kind") != "task":
            return {"status": "ignored", "result": {"message": "Confirmation non exécutable."}}
        payload = confirmation.get("payload", {})
        inner = dict(payload.get("payload") or {})
        if payload.get("rule_id"):
            inner["_rule_id"] = payload["rule_id"]
        return self.execute(
            str(payload["idempotency_key"]),
            str(payload.get("task_id") or "task"),
            str(payload["action"]),
            inner,
            auto_approved=True,
            user_confirmed=True,
        )

    def _dispatch(
        self, action: str, payload: Dict[str, Any], rule_id: Optional[str]
    ) -> Tuple[Dict[str, Any], str]:
        ignored_ext, ignored_prefix = self._ignored()
        categories = self.config.get("categories", {})

        if action == "ping":
            return {"pong": True, "assistant": self.config.get("assistant_name", "NEMESIS")}, "completed"

        if action == "notify":
            message = str(payload.get("message") or "Notification NEMESIS")
            self.db.add_log("INFO", "notification", message, {"rule_id": rule_id})
            shown = bool(self.notifier("NEMESIS", message)) if self.notifier is not None else False
            return {"message": message, "notified": shown}, "completed"

        if action == "scan_folder":
            target = Path(payload["folder"])
            summary: Dict[str, int] = {}
            total_files = 0
            ignored_temp = 0
            for item in target.iterdir():
                if not item.is_file():
                    continue
                if is_temporary_file(item, ignored_ext, ignored_prefix):
                    ignored_temp += 1
                    continue
                cat = classify_extension(item.suffix, categories)
                summary[cat] = summary.get(cat, 0) + 1
                total_files += 1
            return {
                "folder": str(target),
                "total_files": total_files,
                "ignored_temporary": ignored_temp,
                "categories": summary,
            }, "completed"

        if action == "sort_downloads":
            result = sort_folder(
                target_dir=Path(payload["folder"]),
                categories=categories,
                db=self.db,
                reports_dir=self.reports_dir,
                ignored_extensions=ignored_ext,
                ignored_prefixes=ignored_prefix,
                dry_run=bool(payload.get("dry_run", True)),
                clean_names=bool(payload.get("clean_names", self.config.get("clean_names", True))),
                detect_duplicates=bool(
                    payload.get("detect_duplicates", self.config.get("detect_duplicates", True))
                ),
                only_files=payload.get("only_files"),
            )
            return result, ("completed" if "error" not in result else "failed")

        if action == "undo_batch":
            result = undo_sort_batch(payload.get("batch_id"), self.db)
            return result, ("completed" if "error" not in result else "failed")

        if action == "organize_file":
            target = Path(payload["file_path"])
            action_cfg = {
                "base_folder": payload.get("base_folder") or str(target.parent),
                "destination_folder": payload.get("destination_folder"),
                "clean_names": bool(payload.get("clean_names", self.config.get("clean_names", True))),
                "detect_duplicates": bool(
                    payload.get("detect_duplicates", self.config.get("detect_duplicates", True))
                ),
                "isolate_duplicates": bool(payload.get("isolate_duplicates", True)),
            }
            result = organize_single_file(
                file_path=target,
                action_cfg=action_cfg,
                categories=categories,
                db=self.db,
                reports_dir=self.reports_dir,
                ignored_extensions=ignored_ext,
                ignored_prefixes=ignored_prefix,
                dry_run=bool(payload.get("dry_run", False)),
            )
            return result, ("completed" if "error" not in result else "failed")

        if action == "move_file":
            target = Path(payload["file_path"])
            action_cfg = {
                "destination_folder": payload["destination_folder"],
                "clean_names": False,
                "detect_duplicates": False,
                "isolate_duplicates": False,
            }
            result = organize_single_file(
                file_path=target,
                action_cfg=action_cfg,
                categories=categories,
                db=self.db,
                reports_dir=self.reports_dir,
                ignored_extensions=ignored_ext,
                ignored_prefixes=ignored_prefix,
                dry_run=bool(payload.get("dry_run", False)),
            )
            return result, ("completed" if "error" not in result else "failed")

        if action == "rename_file":
            result = rename_single_file(
                Path(payload["file_path"]),
                self.db,
                new_name=payload.get("new_name"),
                clean_names=bool(payload.get("clean_names", self.config.get("clean_names", True))),
                pattern=payload.get("pattern"),
                dry_run=bool(payload.get("dry_run", False)),
            )
            return result, ("completed" if "error" not in result else "failed")

        if action == "process_pdf":
            result = process_pdf_file(
                Path(payload["file_path"]),
                reports_dir=self.reports_dir,
                max_pages=int(payload.get("max_pages", 10)),
            )
            return result, ("completed" if "error" not in result else "failed")

        if action == "process_excel":
            result = process_excel_file(
                Path(payload["file_path"]),
                reports_dir=self.reports_dir,
                sample_rows=int(payload.get("sample_rows", 5)),
            )
            return result, ("completed" if "error" not in result else "failed")

        return {"error": f"Action non implémentée : {action}"}, "failed"
