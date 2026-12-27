from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from nemesis.core.db import LocalDatabase, utc_now_iso
from nemesis.engine.executor import TaskExecutor
from nemesis.engine.sorter import compute_sha256
from nemesis.rules.cron import next_cron_run, parse_cron
from nemesis.security.safety import is_safe_path

TRIGGER_TYPES = ("manual", "folder.watch", "schedule.cron")
ACTION_TYPES = (
    "organize",
    "move",
    "rename",
    "process_pdf",
    "process_excel",
    "scan_folder",
    "notify",
    "undo_last",
)
POLICIES = ("inherit", "auto")
ALLOWED_CONDITIONS = {
    "extensions",
    "name_contains",
    "name_regex",
    "min_size_bytes",
    "max_size_bytes",
    "older_than_minutes",
    "source_folder",
    "only_duplicates",
}


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


class RuleEngine:
    """Moteur de règles local : déclencheurs fichier/horaire/manuel + actions sûres."""

    def __init__(self, db: LocalDatabase, config: Dict[str, Any], executor: TaskExecutor) -> None:
        self.db = db
        self.config = config
        self.executor = executor

    # ------------------------------------------------------------------ CRUD
    def list_rules(self) -> List[Dict[str, Any]]:
        rules = self.db.list_rules()
        for rule in rules:
            rule["last_run"] = self._last_run(rule["id"])
        return rules

    def _last_run(self, rule_id: str) -> Optional[Dict[str, Any]]:
        runs = self.db.list_rule_runs(rule_id, limit=1)
        return runs[0] if runs else None

    def get_rule(self, rule_id: str) -> Optional[Dict[str, Any]]:
        rule = self.db.get_rule(rule_id)
        if rule:
            rule["last_run"] = self._last_run(rule_id)
            rule["runs"] = self.db.list_rule_runs(rule_id, limit=20)
        return rule

    def create_rule(self, data: Dict[str, Any]) -> Dict[str, Any]:
        clean = self._validate(data)
        rule_id = f"rule-{uuid.uuid4().hex[:10]}"
        now = utc_now_iso()
        next_run = self._compute_next_run(clean) if clean["trigger_type"] == "schedule.cron" else None
        self.db.execute(
            """
            INSERT INTO rules (id, name, description, trigger_type, trigger_json, conditions_json,
                action_type, action_json, scope_json, policy, enabled, last_run_at, next_run_at,
                created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)
            """,
            (
                rule_id,
                clean["name"],
                clean["description"],
                clean["trigger_type"],
                json.dumps(clean["trigger"], ensure_ascii=False),
                json.dumps(clean["conditions"], ensure_ascii=False),
                clean["action_type"],
                json.dumps(clean["action"], ensure_ascii=False),
                json.dumps(clean["scope"], ensure_ascii=False),
                clean["policy"],
                1 if clean["enabled"] else 0,
                next_run,
                now,
                now,
            ),
        )
        self.db.add_log("INFO", "rule_created", f"Règle créée : {clean['name']}", {"rule_id": rule_id})
        return self.get_rule(rule_id) or {}

    def update_rule(self, rule_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        existing = self.db.get_rule(rule_id)
        if not existing:
            raise ValueError("Règle introuvable.")
        merged = {
            "name": data.get("name", existing["name"]),
            "description": data.get("description", existing["description"]),
            "trigger_type": data.get("trigger_type", existing["trigger_type"]),
            "trigger": data.get("trigger", existing["trigger"]),
            "conditions": data.get("conditions", existing["conditions"]),
            "action_type": data.get("action_type", existing["action_type"]),
            "action": data.get("action", existing["action"]),
            "scope": data.get("scope", existing["scope"]),
            "policy": data.get("policy", existing["policy"]),
            "enabled": bool(data.get("enabled", existing["enabled"])),
        }
        clean = self._validate(merged)
        next_run = existing.get("next_run_at")
        if clean["trigger_type"] == "schedule.cron":
            # Recalcule si l'expression, le fuseau ou l'état change.
            if (
                data.get("trigger") is not None
                or data.get("trigger_type") is not None
                or not next_run
            ):
                next_run = self._compute_next_run(clean)
        else:
            next_run = None
        self.db.execute(
            """
            UPDATE rules SET name = ?, description = ?, trigger_type = ?, trigger_json = ?,
                conditions_json = ?, action_type = ?, action_json = ?, scope_json = ?,
                policy = ?, enabled = ?, next_run_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                clean["name"],
                clean["description"],
                clean["trigger_type"],
                json.dumps(clean["trigger"], ensure_ascii=False),
                json.dumps(clean["conditions"], ensure_ascii=False),
                clean["action_type"],
                json.dumps(clean["action"], ensure_ascii=False),
                json.dumps(clean["scope"], ensure_ascii=False),
                clean["policy"],
                1 if clean["enabled"] else 0,
                next_run,
                utc_now_iso(),
                rule_id,
            ),
        )
        return self.get_rule(rule_id) or {}

    def set_enabled(self, rule_id: str, enabled: bool) -> Dict[str, Any]:
        existing = self.db.get_rule(rule_id)
        if not existing:
            raise ValueError("Règle introuvable.")
        return self.update_rule(rule_id, {"enabled": bool(enabled)})

    def delete_rule(self, rule_id: str) -> bool:
        rowcount = self.db.execute("DELETE FROM rules WHERE id = ?", (rule_id,))
        if rowcount:
            self.db.add_log("INFO", "rule_deleted", f"Règle supprimée ({rule_id})", {"rule_id": rule_id})
        return bool(rowcount)

    # ------------------------------------------------------------------ validation
    def validate_rule(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Valide et normalise une règle (utilisé aussi pour les propositions IA)."""
        return self._validate(data)

    def _validate(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Règle invalide.")
        name = str(data.get("name") or "").strip()
        if not name or len(name) > 80:
            raise ValueError("Le nom de la règle est requis (80 caractères maximum).")
        description = str(data.get("description") or "").strip()[:500]
        trigger_type = str(data.get("trigger_type") or "manual")
        if trigger_type not in TRIGGER_TYPES:
            raise ValueError(f"Déclencheur invalide : {trigger_type}")
        trigger = data.get("trigger") if isinstance(data.get("trigger"), dict) else {}
        trigger = dict(trigger)
        if trigger_type == "schedule.cron":
            expr = str(trigger.get("cron") or "").strip()
            tz_name = str(trigger.get("timezone") or "UTC").strip() or "UTC"
            parse_cron(expr)
            try:
                next_cron_run(expr, tz_name=tz_name)
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
            trigger = {"cron": expr, "timezone": tz_name}

        conditions_raw = data.get("conditions") if isinstance(data.get("conditions"), dict) else {}
        conditions = self._validate_conditions(conditions_raw)

        action_type = str(data.get("action_type") or "organize")
        if action_type not in ACTION_TYPES:
            raise ValueError(f"Action invalide : {action_type}")
        action = self._validate_action(action_type, data.get("action") if isinstance(data.get("action"), dict) else {})

        scope_raw = data.get("scope") if isinstance(data.get("scope"), dict) else {}
        folders: List[str] = []
        for raw in scope_raw.get("folders", []) if isinstance(scope_raw.get("folders"), list) else []:
            try:
                folders.append(str(Path(str(raw)).expanduser().resolve()))
            except (OSError, RuntimeError):
                continue
        scope = {"folders": folders}

        policy = str(data.get("policy") or "inherit")
        if policy not in POLICIES:
            raise ValueError("Politique d'autorisation invalide.")
        enabled = bool(data.get("enabled", True))
        return {
            "name": name,
            "description": description,
            "trigger_type": trigger_type,
            "trigger": trigger,
            "conditions": conditions,
            "action_type": action_type,
            "action": action,
            "scope": scope,
            "policy": policy,
            "enabled": enabled,
        }

    def _validate_conditions(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        unknown = set(raw.keys()) - ALLOWED_CONDITIONS
        if unknown:
            raise ValueError(f"Condition(s) inconnue(s) : {', '.join(sorted(unknown))}")
        out: Dict[str, Any] = {}
        if "extensions" in raw:
            exts: List[str] = []
            for ext in raw["extensions"] if isinstance(raw["extensions"], list) else []:
                e = str(ext).strip().lower()
                if not e:
                    continue
                if not e.startswith("."):
                    e = f".{e}"
                if len(e) > 12 or any(ch in e for ch in "\\/:*?\"<>| "):
                    raise ValueError(f"Extension invalide : {ext}")
                exts.append(e)
            if exts:
                out["extensions"] = sorted(set(exts))
        if raw.get("name_contains"):
            out["name_contains"] = str(raw["name_contains"])[:100]
        if raw.get("name_regex"):
            pattern = str(raw["name_regex"])
            if len(pattern) > 200:
                raise ValueError("Expression régulière trop longue (200 caractères max).")
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"Expression régulière invalide : {exc}") from exc
            out["name_regex"] = pattern
        for key in ("min_size_bytes", "max_size_bytes"):
            if raw.get(key) not in (None, ""):
                try:
                    value = int(raw[key])
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"{key} doit être un entier.") from exc
                if value < 0:
                    raise ValueError(f"{key} ne peut pas être négatif.")
                out[key] = value
        if raw.get("older_than_minutes") not in (None, ""):
            try:
                value = int(raw["older_than_minutes"])
            except (TypeError, ValueError) as exc:
                raise ValueError("older_than_minutes doit être un entier.") from exc
            if value < 0:
                raise ValueError("older_than_minutes ne peut pas être négatif.")
            out["older_than_minutes"] = value
        if raw.get("source_folder"):
            try:
                out["source_folder"] = str(Path(str(raw["source_folder"])).expanduser().resolve())
            except (OSError, RuntimeError) as exc:
                raise ValueError("Dossier source invalide.") from exc
        if raw.get("only_duplicates"):
            out["only_duplicates"] = True
        return out

    def _validate_action(self, action_type: str, raw: Dict[str, Any]) -> Dict[str, Any]:
        action = dict(raw)
        if action_type == "organize":
            clean: Dict[str, Any] = {
                "clean_names": bool(action.get("clean_names", True)),
                "detect_duplicates": bool(action.get("detect_duplicates", True)),
                "isolate_duplicates": bool(action.get("isolate_duplicates", True)),
            }
            for key in ("folder", "destination_folder", "base_folder"):
                if action.get(key):
                    try:
                        clean[key] = str(Path(str(action[key])).expanduser().resolve())
                    except (OSError, RuntimeError) as exc:
                        raise ValueError(f"Chemin invalide ({key}).") from exc
            category = action.get("category")
            if category:
                clean["category"] = str(category)[:80]
            return clean
        if action_type == "move":
            if not action.get("destination_folder"):
                raise ValueError("Le dossier de destination est requis pour l'action 'move'.")
            try:
                dest = str(Path(str(action["destination_folder"])).expanduser().resolve())
            except (OSError, RuntimeError) as exc:
                raise ValueError("Dossier de destination invalide.") from exc
            return {"destination_folder": dest}
        if action_type == "rename":
            clean = {"clean_names": bool(action.get("clean_names", True))}
            if action.get("new_name"):
                clean["new_name"] = str(action["new_name"])[:200]
            if action.get("pattern"):
                if len(str(action["pattern"])) > 150:
                    raise ValueError("Motif de renommage trop long.")
                clean["pattern"] = str(action["pattern"])
            return clean
        if action_type == "process_pdf":
            return {"max_pages": max(1, min(200, int(action.get("max_pages", 10) or 10)))}
        if action_type == "process_excel":
            return {"sample_rows": max(1, min(100, int(action.get("sample_rows", 5) or 5)))}
        if action_type == "scan_folder":
            clean = {}
            if action.get("folder"):
                clean["folder"] = str(Path(str(action["folder"])).expanduser().resolve())
            return clean
        if action_type == "notify":
            message = str(action.get("message") or "").strip()
            if not message:
                raise ValueError("Le message de notification est requis.")
            return {"message": message[:300]}
        if action_type == "undo_last":
            return {}
        return {}

    def _compute_next_run(self, rule: Dict[str, Any], from_dt: Optional[datetime] = None) -> Optional[str]:
        if rule["trigger_type"] != "schedule.cron":
            return None
        try:
            nxt = next_cron_run(
                rule["trigger"]["cron"],
                from_dt=from_dt,
                tz_name=rule["trigger"].get("timezone"),
            )
            return nxt.astimezone(timezone.utc).isoformat()
        except ValueError:
            return None

    # ------------------------------------------------------------------ conditions
    def _scope_allows(self, rule: Dict[str, Any], file_path: Optional[Path]) -> bool:
        scope_folders = [Path(p) for p in rule.get("scope", {}).get("folders", [])]
        if not scope_folders:
            return True
        if file_path is None:
            return False
        return is_safe_path(file_path, scope_folders)

    def conditions_match(self, conditions: Dict[str, Any], file_path: Optional[Path]) -> bool:
        if not conditions:
            return True
        needs_file = any(k != "source_folder" for k in conditions)
        if needs_file and (file_path is None or not file_path.exists() or not file_path.is_file()):
            return False
        if file_path is None:
            return False
        name = file_path.name
        if "extensions" in conditions:
            if file_path.suffix.lower() not in conditions["extensions"]:
                return False
        if "name_contains" in conditions:
            if conditions["name_contains"].lower() not in name.lower():
                return False
        if "name_regex" in conditions:
            try:
                if re.search(conditions["name_regex"], name) is None:
                    return False
            except re.error:
                return False
        try:
            stat = file_path.stat()
        except OSError:
            return False
        if "min_size_bytes" in conditions and stat.st_size < conditions["min_size_bytes"]:
            return False
        if "max_size_bytes" in conditions and stat.st_size > conditions["max_size_bytes"]:
            return False
        if "older_than_minutes" in conditions:
            threshold = _now_utc().timestamp() - conditions["older_than_minutes"] * 60
            if stat.st_mtime > threshold:
                return False
        if "source_folder" in conditions:
            if not is_safe_path(file_path, [Path(conditions["source_folder"])]):
                return False
        if conditions.get("only_duplicates"):
            if not self._is_duplicate(file_path):
                return False
        return True

    def _is_duplicate(self, file_path: Path) -> bool:
        """Vrai si un autre fichier du même dossier (hors sous-dossiers de catégorie) a le même SHA-256."""
        try:
            target_hash = compute_sha256(file_path)
        except OSError:
            return False
        try:
            for sibling in file_path.parent.iterdir():
                if sibling == file_path or not sibling.is_file():
                    continue
                if sibling.parent.name in {"Doublons"}:
                    continue
                try:
                    if sibling.stat().st_size != file_path.stat().st_size:
                        continue
                    if compute_sha256(sibling) == target_hash:
                        return True
                except OSError:
                    continue
        except OSError:
            return False
        return False

    # ------------------------------------------------------------------ execution
    def _build_task(
        self, rule: Dict[str, Any], file_path: Optional[Path], folder: Optional[Path]
    ) -> tuple[str, Dict[str, Any]]:
        action_type = rule["action_type"]
        action = rule.get("action", {})
        if action_type == "organize":
            if file_path is not None:
                payload: Dict[str, Any] = {
                    "file_path": str(file_path),
                    "clean_names": action.get("clean_names", True),
                    "detect_duplicates": action.get("detect_duplicates", True),
                    "isolate_duplicates": action.get("isolate_duplicates", True),
                }
                if action.get("destination_folder"):
                    payload["destination_folder"] = action["destination_folder"]
                elif action.get("base_folder"):
                    payload["base_folder"] = action["base_folder"]
                return "organize_file", payload
            target = folder or (Path(action["folder"]) if action.get("folder") else None)
            if target is None:
                roots = self.executor.allowed_roots
                if not roots:
                    raise ValueError("Aucun dossier surveillé configuré.")
                target = roots[0]
            payload = {
                "folder": str(target),
                "dry_run": False,
                "clean_names": action.get("clean_names", True),
                "detect_duplicates": action.get("detect_duplicates", True),
            }
            conditions = rule.get("conditions") or {}
            if conditions and target.is_dir() and is_safe_path(target, self.executor.allowed_roots):
                # Sans fichier déclencheur, les conditions choisissent les fichiers du dossier à classer.
                payload["only_files"] = [
                    item.name for item in target.iterdir() if item.is_file() and self.conditions_match(conditions, item)
                ]
            return "sort_downloads", payload
        if action_type == "move":
            if file_path is None:
                raise ValueError("L'action 'move' nécessite un fichier déclencheur.")
            return "move_file", {
                "file_path": str(file_path),
                "destination_folder": action["destination_folder"],
            }
        if action_type == "rename":
            if file_path is None:
                raise ValueError("L'action 'rename' nécessite un fichier déclencheur.")
            payload = {"file_path": str(file_path), "clean_names": action.get("clean_names", True)}
            if action.get("new_name"):
                payload["new_name"] = action["new_name"]
            if action.get("pattern"):
                payload["pattern"] = action["pattern"]
            return "rename_file", payload
        if action_type in ("process_pdf", "process_excel"):
            if file_path is None:
                raise ValueError("L'action d'analyse nécessite un fichier déclencheur.")
            payload = {"file_path": str(file_path)}
            if action_type == "process_pdf":
                payload["max_pages"] = action.get("max_pages", 10)
            else:
                payload["sample_rows"] = action.get("sample_rows", 5)
            return action_type, payload
        if action_type == "scan_folder":
            target = folder or (Path(action["folder"]) if action.get("folder") else None)
            if target is None and file_path is not None:
                target = file_path.parent
            if target is None:
                roots = self.executor.allowed_roots
                if not roots:
                    raise ValueError("Aucun dossier surveillé configuré.")
                target = roots[0]
            return "scan_folder", {"folder": str(target)}
        if action_type == "notify":
            return "notify", {"message": action.get("message", "Notification NEMESIS")}
        if action_type == "undo_last":
            return "undo_batch", {}
        raise ValueError(f"Action non prise en charge : {action_type}")

    def run_rule(
        self,
        rule_id: str,
        *,
        trigger: str = "manual",
        file_path: Optional[Path] = None,
        folder: Optional[Path] = None,
        slot: Optional[str] = None,
        respect_enabled: bool = True,
    ) -> Dict[str, Any]:
        rule = self.db.get_rule(rule_id)
        if not rule:
            raise ValueError("Règle introuvable.")
        started = utc_now_iso()
        if respect_enabled and not rule["enabled"]:
            run_id = self.db.add_rule_run(rule_id, trigger, "skipped", "Règle désactivée.", {}, started)
            return {"rule_id": rule_id, "run_id": run_id, "status": "skipped", "message": "Règle désactivée."}

        event_file = Path(file_path).expanduser().resolve() if file_path else None
        if event_file is not None:
            if not is_safe_path(event_file, self.executor.allowed_roots):
                msg = "Fichier hors des dossiers surveillés : refusé."
                self.db.add_rule_run(rule_id, trigger, "rejected", msg, {"file": str(event_file)}, started)
                self.db.add_log("WARNING", "rule_blocked", msg, {"rule_id": rule_id, "file": str(event_file)})
                return {"rule_id": rule_id, "status": "rejected", "message": msg}
            if not self._scope_allows(rule, event_file):
                msg = "Fichier hors du périmètre de la règle."
                self.db.add_rule_run(rule_id, trigger, "skipped", msg, {"file": str(event_file)}, started)
                return {"rule_id": rule_id, "status": "skipped", "message": msg}
            if not self.conditions_match(rule.get("conditions", {}), event_file):
                msg = "Conditions non remplies."
                self.db.add_rule_run(rule_id, trigger, "skipped", msg, {"file": str(event_file)}, started)
                return {"rule_id": rule_id, "status": "skipped", "message": msg}

        try:
            action, payload = self._build_task(rule, event_file, folder)
        except ValueError as exc:
            self.db.add_rule_run(rule_id, trigger, "skipped", str(exc), {}, started)
            return {"rule_id": rule_id, "status": "skipped", "message": str(exc)}

        # Périmètre de la règle : le dossier cible doit rester dans les dossiers surveillés.
        target_folder = payload.get("folder")
        if target_folder and not is_safe_path(Path(target_folder), self.executor.allowed_roots):
            msg = f"Dossier hors du périmètre autorisé : {target_folder}"
            self.db.add_rule_run(rule_id, trigger, "rejected", msg, payload, started)
            return {"rule_id": rule_id, "status": "rejected", "message": msg}
        if target_folder and not self._scope_allows(rule, Path(target_folder)):
            msg = "Dossier hors du périmètre de la règle."
            self.db.add_rule_run(rule_id, trigger, "rejected", msg, payload, started)
            return {"rule_id": rule_id, "status": "rejected", "message": msg}

        payload["_rule_id"] = rule_id
        run_key = slot or f"rule:{rule_id}:{trigger}:{uuid.uuid4().hex}"
        task_id = f"rule-{rule_id[-6:]}-{uuid.uuid4().hex[:8]}"
        result = self.executor.execute(
            run_key,
            task_id,
            action,
            payload,
            auto_approved=(rule.get("policy") == "auto"),
        )
        status = result.get("status", "failed")
        message = self._summarize(action, status, result.get("result", {}))
        now = utc_now_iso()
        extra: Dict[str, Any] = {"task": result}
        if rule["trigger_type"] == "schedule.cron" and trigger != "manual":
            next_run = self._compute_next_run(rule)
            self.db.execute(
                "UPDATE rules SET last_run_at = ?, next_run_at = ?, updated_at = ? WHERE id = ?",
                (now, next_run, now, rule_id),
            )
            extra["next_run_at"] = next_run
        else:
            self.db.execute(
                "UPDATE rules SET last_run_at = ?, updated_at = ? WHERE id = ?",
                (now, now, rule_id),
            )
        run_id = self.db.add_rule_run(rule_id, trigger, status, message, extra, started)
        level = "INFO" if status in ("completed", "pending_confirmation") else "WARNING"
        self.db.add_log(
            level,
            "rule_run",
            f"Règle « {rule['name']} » : {message}",
            {"rule_id": rule_id, "trigger": trigger, "action": action, "status": status, "run_id": run_id},
        )
        return {
            "rule_id": rule_id,
            "run_id": run_id,
            "status": status,
            "message": message,
            "task": result,
            "next_run_at": extra.get("next_run_at"),
        }

    def _summarize(self, action: str, status: str, result: Dict[str, Any]) -> str:
        if status == "pending_confirmation":
            return "Confirmation utilisateur requise."
        if status == "rejected":
            return str(result.get("error") or "Action refusée.")
        if status == "failed":
            return str(result.get("error") or "Échec de l'action.")
        if result.get("error"):
            return str(result["error"])
        if action == "notify":
            return str(result.get("message") or "Notification envoyée.")
        if action == "scan_folder":
            return f"{result.get('total_files', 0)} fichier(s) analysé(s)."
        if action == "sort_downloads":
            return (
                f"{result.get('total_processed', 0)} fichier(s) traité(s), "
                f"{result.get('moved_count', 0)} déplacé(s)."
            )
        if action == "undo_batch":
            return f"{result.get('restored_count', 0)} fichier(s) restauré(s)."
        if action == "organize_file" or action == "move_file":
            if result.get("skipped"):
                return f"Ignoré : {result.get('reason', 'aucune action')}"
            return f"Fichier déplacé vers {result.get('dest_path', 'destination')}."
        if action == "rename_file":
            if result.get("skipped"):
                return f"Ignoré : {result.get('reason', 'aucune action')}"
            return f"Renommé en {result.get('new_name', '')}."
        return "Action terminée."

    # ------------------------------------------------------------------ triggers
    def handle_file_event(self, file_path: Path, event: str = "created") -> List[Dict[str, Any]]:
        """Évalue les règles folder.watch pour un fichier détecté."""
        results: List[Dict[str, Any]] = []
        resolved = Path(file_path).expanduser().resolve()
        for rule in self.db.list_rules():
            if not rule["enabled"] or rule["trigger_type"] != "folder.watch":
                continue
            trigger_cfg = rule.get("trigger", {})
            wanted = trigger_cfg.get("events") or ["created", "moved"]
            if event not in wanted and event != "manual":
                continue
            results.append(
                self.run_rule(
                    rule["id"],
                    trigger="folder.watch",
                    file_path=resolved,
                    slot=f"rule:{rule['id']}:watch:{uuid.uuid4().hex}",
                    respect_enabled=True,
                )
            )
        return results

    def run_due(self, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """Exécute les règles planifiées échues. Retourne la liste des exécutions."""
        current = (now or _now_utc()).astimezone(timezone.utc)
        results: List[Dict[str, Any]] = []
        for rule in self.db.list_rules():
            if not rule["enabled"] or rule["trigger_type"] != "schedule.cron":
                continue
            due_at = _parse_iso(rule.get("next_run_at"))
            if due_at is None:
                next_iso = self._compute_next_run(rule, current)
                self.db.execute(
                    "UPDATE rules SET next_run_at = ?, updated_at = ? WHERE id = ?",
                    (next_iso, utc_now_iso(), rule["id"]),
                )
                continue
            if due_at > current:
                continue
            slot = f"rule:{rule['id']}:cron:{due_at.isoformat()}"
            # Claim atomique avant exécution pour éviter un double déclenchement.
            next_iso = self._compute_next_run(rule, current)
            claimed = self.db.execute(
                "UPDATE rules SET next_run_at = ?, updated_at = ? WHERE id = ? AND next_run_at = ?",
                (next_iso, utc_now_iso(), rule["id"], rule["next_run_at"]),
            )
            if not claimed:
                continue
            results.append(
                self.run_rule(rule["id"], trigger="schedule.cron", slot=slot, respect_enabled=True)
            )
        return results

    def list_runs(self, limit: int = 50) -> List[Dict[str, Any]]:
        return self.db.list_rule_runs(None, limit)

    # ------------------------------------------------------------------ serialization
    def export_rule(self, rule: Dict[str, Any]) -> Dict[str, Any]:
        keys = (
            "name",
            "description",
            "trigger_type",
            "trigger",
            "conditions",
            "action_type",
            "action",
            "scope",
            "policy",
            "enabled",
        )
        return {k: rule.get(k) for k in keys}

    def create_default_rules(self) -> List[Dict[str, Any]]:
        """Crée (si absent) un jeu de règles de départ désactivées, sans rien automatiser."""
        if self.db.table_count("rules") > 0:
            return []
        defaults = [
            {
                "name": "Classer les PDF des Téléchargements",
                "description": "Déplace les nouveaux PDF vers le dossier Documents PDF du dossier surveillé.",
                "trigger_type": "folder.watch",
                "trigger": {"events": ["created", "moved"]},
                "conditions": {"extensions": [".pdf"]},
                "action_type": "organize",
                "action": {"clean_names": True, "detect_duplicates": True, "isolate_duplicates": True},
                "scope": {"folders": []},
                "policy": "inherit",
                "enabled": False,
            },
            {
                "name": "Analyser les nouveaux classeurs Excel",
                "description": "Génère un rapport d'analyse pour chaque nouveau fichier .xlsx.",
                "trigger_type": "folder.watch",
                "trigger": {"events": ["created", "moved"]},
                "conditions": {"extensions": [".xlsx"]},
                "action_type": "process_excel",
                "action": {"sample_rows": 5},
                "scope": {"folders": []},
                "policy": "inherit",
                "enabled": False,
            },
        ]
        created = []
        for item in defaults:
            try:
                created.append(self.create_rule(item))
            except ValueError:
                continue
        return created
