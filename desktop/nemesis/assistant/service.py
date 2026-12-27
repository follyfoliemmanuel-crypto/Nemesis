"""Demande → plan → accord → exécution.

Un plan mémorise exactement ce qui a été montré : l'exécution ne porte que sur ces fichiers.
"""

from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from nemesis.assistant.planner import ParsedRequest, parse_request
from nemesis.security.safety import is_safe_path

PLAN_TTL_SECONDS = 30 * 60
MAX_PLANS = 20
MAX_FILES_SHOWN = 200

_HOME_FOLDERS = {
    "downloads": ("Téléchargements", ("Downloads", "Téléchargements")),
    "desktop": ("Bureau", ("Desktop", "Bureau", "OneDrive/Desktop", "OneDrive/Bureau")),
    "documents": ("Documents", ("Documents", "OneDrive/Documents")),
    "pictures": ("Images", ("Pictures", "Images", "OneDrive/Pictures", "OneDrive/Images")),
}


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'s' if count > 1 else ''}"


class AssistantPlanner:
    def __init__(self, service: Any) -> None:
        self._service = service
        self._plans: Dict[str, Dict[str, Any]] = {}

    # ------------------------------------------------------------------ préparation
    def prepare(self, text: str, folder: Optional[str] = None, timezone_name: Optional[str] = None) -> Dict[str, Any]:
        parsed = parse_request(text)
        if parsed.intent == "unknown":
            return self._answer(
                "unknown",
                "Je n'ai pas compris cette demande",
                "Essaie par exemple « Range mes téléchargements » ou « Chaque vendredi à 18 h, range les PDF ».",
            )
        if parsed.intent == "unsupported":
            return self._answer("unsupported", "Je ne peux pas faire ça pour le moment", parsed.message)
        if parsed.intent == "undo":
            return self._plan_undo()

        target, early = self._resolve_folder(parsed, folder)
        if early is not None:
            return early
        assert target is not None
        if parsed.intent == "scan":
            return self._scan(target)
        if parsed.intent == "automate":
            return self._plan_rule(parsed, target, timezone_name)
        return self._plan_sort(parsed, target)

    @staticmethod
    def _answer(status: str, title: str, message: str, **extra: Any) -> Dict[str, Any]:
        base: Dict[str, Any] = {
            "ok": True,
            "status": status,
            "title": title,
            "message": message,
            "plan_id": None,
            "kind": None,
            "steps": [],
            "files": [],
            "total": 0,
            "folder": None,
            "folders": [],
            "details": {},
        }
        base.update(extra)
        return base

    def _store(self, plan: Dict[str, Any]) -> str:
        now = time.monotonic()
        self._plans = {k: v for k, v in self._plans.items() if now - v["at"] < PLAN_TTL_SECONDS}
        while len(self._plans) >= MAX_PLANS:
            self._plans.pop(next(iter(self._plans)))
        plan_id = f"plan-{uuid.uuid4().hex[:12]}"
        self._plans[plan_id] = {**plan, "at": now}
        return plan_id

    def _resolve_folder(self, parsed: ParsedRequest, chosen: Optional[str]) -> tuple[Optional[Path], Optional[Dict[str, Any]]]:
        roots: List[Path] = self._service.executor.allowed_roots
        raw = chosen or parsed.folder_path
        target: Optional[Path] = None
        if raw:
            try:
                target = Path(raw).expanduser().resolve()
            except (OSError, RuntimeError):
                target = None
            if target is None or not target.is_dir():
                return None, self._answer("unsupported", "Dossier introuvable", f"Je ne trouve pas le dossier « {raw} ».")
        elif parsed.folder_key:
            label, names = _HOME_FOLDERS[parsed.folder_key]
            leaf_names = {name.split("/")[-1].lower() for name in names}
            target = next((r for r in roots if r.name.lower() in leaf_names and r.is_dir()), None)
            if target is None:
                target = next((p for p in (Path.home() / name for name in names) if p.is_dir()), None)
            if target is None:
                return None, self._answer("unsupported", "Dossier introuvable", f"Je ne trouve pas ton dossier {label}.")
        elif len(roots) == 1:
            target = roots[0]
        elif not roots:
            return None, self._answer(
                "needs_folder", "Quel dossier ?", "Aucun dossier n'est encore autorisé. Choisis celui que je peux ranger."
            )
        else:
            return None, self._answer(
                "needs_choice", "Quel dossier ?", "Choisis le dossier concerné.", folders=[str(r) for r in roots]
            )

        if not is_safe_path(target, roots):
            return None, self._answer(
                "needs_folder",
                "Ce dossier n'est pas encore autorisé",
                f"Je n'ai pas le droit de lire « {target} ». Tu peux l'ajouter à tes dossiers autorisés.",
                folder=str(target),
            )
        if not target.is_dir():
            return None, self._answer("unsupported", "Dossier introuvable", f"Je ne trouve pas le dossier « {target} ».")
        return target, None

    def _mode(self, capability: str, target: Optional[Path] = None) -> str:
        return self._service.permissions.check(
            capability, target_path=target, allowed_roots=self._service.executor.allowed_roots
        )

    def _blocked(self, *checks: tuple[str, Optional[Path]]) -> Optional[Dict[str, Any]]:
        for capability, target in checks:
            if self._mode(capability, target) == "denied":
                label = self._service.permissions.label(capability)
                return self._answer(
                    "blocked",
                    "Une autorisation bloque cette action",
                    f"« {label} » est refusé. Change-le dans Autorisations, ou demande à l'administrateur si c'est lui qui limite.",
                )
        return None

    def _scan(self, target: Path) -> Dict[str, Any]:
        task = self._service.scan_folder(str(target))
        result = task.get("result") or {}
        if task.get("status") != "completed":
            return self._answer("blocked", "Analyse impossible", str(result.get("error") or "Autorisation nécessaire."))
        total = int(result.get("total_files") or 0)
        categories = result.get("categories") or {}
        return self._answer(
            "info",
            f"{_plural(total, 'fichier')} dans « {target.name} »",
            "Lecture seule : rien n'a été modifié." if total else "Ce dossier ne contient aucun fichier à ranger.",
            kind="scan",
            folder=str(target),
            total=total,
            details={"categories": categories},
        )

    def _plan_sort(self, parsed: ParsedRequest, target: Path) -> Dict[str, Any]:
        blocked = self._blocked(("files.read", target), ("files.organize", target), ("files.move", target))
        if blocked:
            return blocked
        payload: Dict[str, Any] = {"folder": str(target), "dry_run": True}
        if parsed.extensions:
            payload["only_files"] = [
                p.name for p in target.iterdir() if p.is_file() and p.suffix.lower() in parsed.extensions
            ]
        task = self._service._run_task("sort_downloads", payload)
        result = task.get("result") or {}
        if task.get("status") != "completed":
            return self._answer("blocked", "Préparation impossible", str(result.get("error") or "Autorisation nécessaire."))
        operations = result.get("operations") or []
        what = parsed.type_label or "fichiers"
        if not operations:
            return self._answer(
                "info", "Rien à ranger", f"Je n'ai trouvé aucun élément à ranger ({what}) dans « {target.name} ».", folder=str(target)
            )
        categories: Dict[str, int] = {}
        for op in operations:
            categories[op["category"]] = categories.get(op["category"], 0) + 1
        duplicates = sum(1 for op in operations if op.get("is_duplicate"))
        renamed = sum(1 for op in operations if op["dest_name"] != op["original_name"])
        steps = [
            "Créer les sous-dossiers : " + ", ".join(sorted(categories)),
            f"Déplacer {_plural(len(operations), 'fichier')} dans ces sous-dossiers",
        ]
        if renamed:
            steps.append(f"Nettoyer le nom de {_plural(renamed, 'fichier')}")
        if duplicates:
            steps.append(f"Mettre {_plural(duplicates, 'doublon')} à part, sans rien supprimer")
        plan_id = self._store(
            {
                "kind": "sort",
                "action": "sort_downloads",
                "payload": {"folder": str(target), "dry_run": False, "only_files": [op["original_name"] for op in operations]},
            }
        )
        return self._answer(
            "ready",
            f"Ranger {_plural(len(operations), 'fichier')} dans « {target.name} »",
            "Rien n'est supprimé, rien n'est écrasé, et tu peux annuler ensuite.",
            plan_id=plan_id,
            kind="sort",
            steps=steps,
            files=[
                {
                    "name": op["original_name"],
                    "destination": f"{op['category']}\\{op['dest_name']}",
                    "duplicate": bool(op.get("is_duplicate")),
                }
                for op in operations[:MAX_FILES_SHOWN]
            ],
            total=len(operations),
            folder=str(target),
            details={"categories": categories, "errors": result.get("errors") or []},
        )

    def _plan_undo(self) -> Dict[str, Any]:
        batch_id = self._service.db.get_latest_active_batch_id()
        if not batch_id:
            return self._answer("info", "Rien à annuler", "Aucun déplacement récent n'est encore actif.")
        blocked = self._blocked(("files.move", None))
        if blocked:
            return blocked
        moves = self._service.db.get_batch_moves(batch_id)
        plan_id = self._store({"kind": "undo", "action": "undo_batch", "payload": {"batch_id": batch_id}})
        return self._answer(
            "ready",
            f"Remettre {_plural(len(moves), 'fichier')} à sa place" if len(moves) == 1 else f"Remettre {len(moves)} fichiers à leur place",
            "Un fichier dont la place d'origine est déjà occupée ne sera pas touché.",
            plan_id=plan_id,
            kind="undo",
            steps=["Reprendre le dernier rangement", "Remettre chaque fichier dans son dossier d'origine, avec son ancien nom"],
            files=[
                {"name": Path(m["dest_path"]).name, "destination": m["source_path"], "duplicate": False}
                for m in moves[:MAX_FILES_SHOWN]
            ],
            total=len(moves),
        )

    def _plan_rule(self, parsed: ParsedRequest, target: Path, timezone_name: Optional[str]) -> Dict[str, Any]:
        blocked = self._blocked(("files.read", target), ("files.organize", target), ("files.move", target))
        if blocked:
            return blocked
        what = f"les {parsed.type_label or 'fichiers'}"
        conditions: Dict[str, Any] = {}
        if parsed.extensions:
            conditions["extensions"] = parsed.extensions
        if parsed.trigger == "cron":
            trigger_type = "schedule.cron"
            trigger: Dict[str, Any] = {"cron": parsed.cron, "timezone": timezone_name or "UTC"}
        else:
            trigger_type = "folder.watch"
            trigger = {"events": ["created", "moved"]}
            conditions["source_folder"] = str(target)
        config = self._service.config
        draft = self._service.rules.validate_rule(
            {
                "name": f"Ranger {what} — {parsed.when_label}"[:80],
                "description": f"Créée depuis l'accueil pour « {target.name} ».",
                "trigger_type": trigger_type,
                "trigger": trigger,
                "conditions": conditions,
                "action_type": "organize",
                "action": {
                    "folder": str(target),
                    "clean_names": bool(config.get("clean_names", True)),
                    "detect_duplicates": bool(config.get("detect_duplicates", True)),
                },
                "scope": {"folders": [str(target)]},
                "policy": "inherit",
                "enabled": True,
            }
        )
        asks = "confirm" in (self._mode("files.move", target), self._mode("files.organize", target))
        plan_id = self._store({"kind": "rule", "rule": draft})
        return self._answer(
            "ready",
            f"Créer une automatisation : {parsed.when_label}",
            "À chaque passage, je te demanderai ton accord avant de déplacer."
            if asks
            else "Les déplacements se feront sans te demander, selon tes autorisations. Ils restent annulables.",
            plan_id=plan_id,
            kind="rule",
            steps=[
                f"Attendre : {parsed.when_label}",
                f"Regarder {what} dans « {target.name} »",
                "Les ranger par catégorie, sans rien supprimer",
            ],
            folder=str(target),
        )

    # ------------------------------------------------------------------ exécution
    def run(self, plan_id: str) -> Dict[str, Any]:
        """Exécute un plan montré à l'utilisateur. Son clic vaut accord pour ce plan, et lui seul."""
        plan = self._plans.pop(plan_id, None)
        if plan is None or time.monotonic() - plan["at"] >= PLAN_TTL_SECONDS:
            raise ValueError("Ce plan n'est plus valable. Prépare la demande à nouveau.")
        if plan["kind"] == "rule":
            rule = self._service.create_rule(plan["rule"])
            return {"ok": True, "kind": "rule", "message": "Automatisation créée et activée.", "undoable": False, "result": rule}

        task = self._service._run_task(plan["action"], plan["payload"])
        if task.get("status") == "pending_confirmation":
            confirmation_id = str((task.get("result") or {}).get("confirmation_id"))
            task = self._service.resolve_confirmation(confirmation_id, True).get("execution") or {}
        result = task.get("result") or {}
        if task.get("status") != "completed":
            return {
                "ok": False,
                "kind": plan["kind"],
                "message": str(result.get("error") or "L'action n'a pas abouti."),
                "undoable": False,
                "result": result,
            }
        errors = result.get("errors") or []
        if plan["kind"] == "undo":
            count = int(result.get("restored_count") or 0)
            message = f"{_plural(count, 'fichier')} remis en place."
        else:
            count = int(result.get("moved_count") or 0)
            missing = len(plan["payload"]["only_files"]) - count - len(errors)
            message = f"{_plural(count, 'fichier')} rangé{'s' if count > 1 else ''}."
            if missing > 0:
                message += f" {missing} avai{'ent' if missing > 1 else 't'} disparu entre-temps."
        if errors:
            message += f" {_plural(len(errors), 'problème')} : {errors[0]}"
        return {
            "ok": count > 0 or not errors,
            "kind": plan["kind"],
            "message": message,
            "undoable": plan["kind"] == "sort" and count > 0,
            "batch_id": result.get("batch_id"),
            "result": result,
        }
