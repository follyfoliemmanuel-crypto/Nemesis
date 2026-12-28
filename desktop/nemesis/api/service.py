from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
import uuid
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx

from nemesis import APP_NAME, __version__
from nemesis.ai.providers import AIError, AIManager
from nemesis.assistant.service import AssistantPlanner
from nemesis.cloud.connector import CloudConnector, CloudError
from nemesis.core import autostart as autostart_module
from nemesis.core import backup as backup_module
from nemesis.core import updates as updates_module
from nemesis.core import notifications as notifications_module
from nemesis.core import self_update
from nemesis.core.config import (
    DEFAULT_CONFIG,
    import_legacy_config,
    load_config,
    public_config,
    resolved_folders,
    save_config,
)
from nemesis.core.connectivity import NetworkMonitor
from nemesis.core.db import LocalDatabase, utc_now_iso
from nemesis.core.paths import app_data_dir, ensure_dirs, legacy_agent_dir
from nemesis.engine.executor import TaskExecutor
from nemesis.engine.sorter import is_own_move
from nemesis.engine.watcher import FolderWatcher
from nemesis.rules.engine import RuleEngine
from nemesis.security.dpapi import SecretStore
from nemesis.security.permissions import PermissionManager

logger = logging.getLogger("nemesis.service")


def _parse_iso(value: str) -> Optional[datetime]:
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


UPDATE_FIRST_CHECK_SECONDS = 15.0
UPDATE_CHECK_SECONDS = 1800.0
UPDATE_RETRY_SECONDS = 600.0

CLOUD_SYNC_SECONDS = 15.0


class NemesisService:
    """Façade unique entre l'interface Desktop et le noyau local (testable sans UI)."""

    def __init__(
        self,
        data_dir: Optional[Path] = None,
        *,
        auto_legacy: bool = True,
        legacy_dir: Optional[Path] = None,
        ceilings_provider: Optional[Callable[[], Dict[str, str]]] = None,
        ai_gateway: Optional[Any] = None,
        profile_id: str = "local",
        update_settings_provider: Optional[Callable[[], Dict[str, Any]]] = None,
        cloud_secrets: Optional[Any] = None,
    ) -> None:
        self._update_settings_provider = update_settings_provider
        self._profile_id = str(profile_id or "local")
        self.paths = ensure_dirs(data_dir or app_data_dir())
        self.config_path = self.paths["config"]
        self.config: Dict[str, Any] = load_config(self.config_path)
        self.db = LocalDatabase(self.paths["db"])

        legacy_root = legacy_dir if legacy_dir is not None else (legacy_agent_dir() if auto_legacy else None)
        if legacy_root is not None:
            self._maybe_migrate(legacy_root)

        self.secrets = SecretStore(self.paths["secrets"])
        self.network = NetworkMonitor(on_change=self._on_network_change)
        self.permissions = PermissionManager(
            self.db, self.config, ceilings_provider=ceilings_provider
        )
        self.executor = TaskExecutor(self.config, self.db, self.permissions, self.paths["reports"])
        self.executor.notifier = self.notify_user
        self._last_notification = 0.0
        self.rules = RuleEngine(self.db, self.config, self.executor)
        self.assistant = AssistantPlanner(self)
        self.ai = AIManager(
            self.db,
            self.config,
            self.secrets,
            self.permissions,
            self.network,
            self._save_config,
            gateway=ai_gateway,
            profile_id=self._profile_id,
        )
        self.cloud = CloudConnector(
            self.db,
            self.config,
            self.secrets,
            self.permissions,
            self.network,
            self._save_config,
            self._execute_cloud_task,
            admin_settings=update_settings_provider if cloud_secrets is not None else None,
            admin_secrets=cloud_secrets,
        )
        self._seed_defaults()
        self._reconcile_confirmations()

        self.watcher: Optional[FolderWatcher] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._window: Any = None
        self._latest_update: Optional[Dict[str, Any]] = None
        # Fournis par la fenêtre Windows : notification système et fermeture propre de l'application.
        self.desktop_notifier: Optional[Callable[[str, str], None]] = None
        self.quit_callback: Optional[Callable[[], None]] = None
        self._update_thread: Optional[threading.Thread] = None
        self._cloud_thread: Optional[threading.Thread] = None
        self._install_lock = threading.Lock()
        self._update_progress: Dict[str, Any] = {"phase": "idle", "received": 0, "total": 0}
        previous = self.db.get_setting("last_version")
        self._updated_from = previous if previous and previous != __version__ else None
        if previous != __version__:
            self.db.set_setting("last_version", __version__)
        self._last_cloud_log_error: Optional[str] = None
        self.paths["updates"] = self.paths["root"] / "updates"
        self.paths["exports"] = self.paths["root"] / "exports"
        self.paths["updates"].mkdir(parents=True, exist_ok=True)
        self.paths["exports"].mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ setup
    def _save_config(self) -> None:
        save_config(self.config, self.config_path)

    def _maybe_migrate(self, legacy_root: Path) -> None:
        """Importe une seule fois les préférences et données de l'ancien agent, sans le modifier."""
        try:
            legacy_root = Path(legacy_root)
            if not legacy_root.exists():
                return
            if self.db.get_setting("legacy_config_imported") != "1":
                changed = import_legacy_config(self.config, legacy_root)
                self.db.set_setting("legacy_config_imported", "1")
                if changed:
                    self._save_config()
            legacy_db = legacy_root / "data" / "nemesis_agent.db"
            if legacy_db.exists() and self.db.get_setting("legacy_imported") != "1":
                self.db.backup_to(self.paths["backups"])
                result = self.db.import_legacy_agent_data(legacy_db)
                self.db.add_log(
                    "INFO",
                    "legacy_imported",
                    "Données de l'ancien agent importées (copie, original intact)",
                    result,
                )
        except Exception:
            logger.exception("Migration des données de l'ancien agent impossible")

    def _seed_defaults(self) -> None:
        if self.db.get_setting("default_rules_seeded") != "1":
            self.rules.create_default_rules()
            self.db.set_setting("default_rules_seeded", "1")

    def set_window(self, window: Any) -> None:
        self._window = window

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> Dict[str, Any]:
        """Démarre la surveillance, le planificateur local et la détection réseau."""
        if self._thread and self._thread.is_alive():
            return self.get_state()
        self.network.start()
        self.watcher = FolderWatcher(self.config, self._on_file_event)
        watched = self.watcher.start()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="nemesis-core", daemon=True)
        self._thread.start()
        self._update_thread = threading.Thread(target=self._update_loop, name="nemesis-updates", daemon=True)
        self._update_thread.start()
        self._cloud_thread = threading.Thread(target=self._cloud_loop, name="nemesis-cloud", daemon=True)
        self._cloud_thread.start()
        self.db.add_log(
            "INFO",
            "desktop_started",
            f"{APP_NAME} démarré — {len(watched)} dossier(s) surveillé(s)",
            {"watcher_mode": self.watcher.mode, "version": __version__},
        )
        return self.get_state()

    def stop(self) -> None:
        self._stop_event.set()
        if self.watcher is not None:
            self.watcher.stop()
            self.watcher = None
        self.network.stop()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
        self._thread = None
        if self._update_thread and self._update_thread.is_alive():
            self._update_thread.join(timeout=3)
        self._update_thread = None
        if self._cloud_thread and self._cloud_thread.is_alive():
            self._cloud_thread.join(timeout=3)
        self._cloud_thread = None
        try:
            self.db.close()
        except Exception:
            pass

    def _loop(self) -> None:
        last_rules = 0.0
        while not self._stop_event.wait(1.0):
            try:
                self.process_local_queue()
            except Exception:
                logger.exception("Erreur file locale")
            now = time.time()
            if now - last_rules >= 2.0:
                last_rules = now
                try:
                    self.rules.run_due()
                except Exception:
                    logger.exception("Erreur planificateur de règles")

    def _cloud_loop(self) -> None:
        """Liaison au hub, à part : un hub lent ou en panne ne retarde jamais les automatisations locales."""
        while not self._stop_event.wait(CLOUD_SYNC_SECONDS):
            try:
                status = self.cloud.status()
                if status["cloud_enabled"] and status["network"]["online"] and status["network_permission"] == "allowed":
                    summary = self.cloud.sync_once(
                        len(self.watcher.watched) if self.watcher else 0, version=__version__
                    )
                    if not summary.get("ok") and summary.get("error"):
                        if summary["error"] != self._last_cloud_log_error:
                            self.db.add_log("WARNING", "cloud_sync_failed", summary["error"])
                            self._last_cloud_log_error = summary["error"]
                    else:
                        self._last_cloud_log_error = None
            except Exception:
                logger.exception("Erreur synchronisation Cloud")

    def _watching_allowed(self) -> bool:
        return self.permissions.check("files.watch") == "allowed"

    def _auto_sort_waiting(self, folder: str) -> bool:
        """Un classement automatique de ce dossier attend déjà : inutile d'en empiler un autre."""
        waiting = [item["payload"] for item in self.db.fetch_pending_queue(100)]
        waiting += [(conf["payload"].get("payload") or {}) for conf in self.permissions.list_pending(True)]
        return any(p.get("trigger") == "auto_organize" and p.get("folder") == folder for p in waiting)

    def _on_file_event(self, path: Path, event: str) -> None:
        # Un fichier que NEMESIS vient de renommer ou de remettre en place ne relance rien.
        if is_own_move(path) or not self._watching_allowed():
            return
        try:
            self.rules.handle_file_event(path, event)
        except Exception:
            logger.exception("Erreur évaluation des règles pour %s", path)
        events = self.config.get("watcher_events") or ["created", "moved"]
        if self.config.get("auto_organize") and event in events and not self._auto_sort_waiting(str(path.parent)):
            folder = path.parent
            task_id = f"auto-{uuid.uuid4().hex[:10]}"
            self.db.enqueue_task(
                idempotency_key=f"auto-sort:{uuid.uuid4().hex}",
                task_id=task_id,
                action="sort_downloads",
                payload={"folder": str(folder), "dry_run": False, "trigger": "auto_organize"},
            )

    def _execute_cloud_task(self, idem: str, task_id: str, action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self.executor.execute(idem, task_id, action, payload, auto_approved=False)

    def process_local_queue(self) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for item in self.db.fetch_pending_queue(10):
            res = self.executor.execute(
                item["idempotency_key"], item["task_id"], item["action"], item["payload"]
            )
            status = res.get("status", "failed")
            queue_status = {
                "completed": "done",
                "pending_confirmation": "awaiting_confirmation",
                "rejected": "rejected",
            }.get(status, "failed")
            self.db.update_queue_status(int(item["id"]), queue_status)
            results.append(res)
        return results

    def _on_network_change(self, online: bool) -> None:
        try:
            self.db.add_log(
                "INFO",
                "network_changed",
                "Mode connecté disponible" if online else "Mode local (hors ligne)",
            )
        except Exception:
            pass

    def _refresh_watcher(self) -> None:
        if self.watcher is not None:
            try:
                self.watcher.config = self.config
                self.watcher.refresh()
            except Exception:
                logger.exception("Redémarrage de la surveillance impossible")

    @staticmethod
    def _safe(obj: Any) -> Any:
        return json.loads(json.dumps(obj, ensure_ascii=False, default=str))

    def _run_task(self, action: str, payload: Dict[str, Any], task_id: Optional[str] = None) -> Dict[str, Any]:
        key = f"ui:{action}:{uuid.uuid4().hex}"
        result = self.executor.execute(key, task_id or f"ui-{uuid.uuid4().hex[:10]}", action, payload)
        return self._safe(result)

    # ------------------------------------------------------------------ state / dashboard
    def get_state(self) -> Dict[str, Any]:
        return self._safe(
            {
                "app": self._app_info(),
                "onboarding_completed": bool(self.config.get("onboarding_completed")),
                "config": public_config(self.config),
                "network": self.network.status(),
                "autostart_enabled": autostart_module.is_enabled(),
                "notifications": self.notifications_status(),
                "watcher": {
                    "mode": self.watcher.mode if self.watcher and self._watching_allowed() else "stopped",
                    "watched_folders": [str(p) for p in resolved_folders(self.config)],
                    "last_error": self.watcher.last_error if self.watcher else None,
                },
            }
        )

    # ------------------------------------------------------------------ notifications Windows
    def notifications_status(self) -> Dict[str, Any]:
        state = self.config.get("notifications")
        return {
            "state": state if state in ("on", "off") else "ask",
            "blocked_by_windows": not notifications_module.windows_allows(),
        }

    def set_notifications(self, enabled: bool) -> Dict[str, Any]:
        self._require_setting("system.settings")
        self.config["notifications"] = "on" if enabled else "off"
        self._save_config()
        self.db.add_log("INFO", "settings_updated", "Notifications autorisées" if enabled else "Notifications coupées")
        if enabled:
            self.test_notification()
        return self.notifications_status()

    def test_notification(self) -> Dict[str, Any]:
        sent = self._send_notification("Notifications activées", "NEMESIS te préviendra ici.")
        return {"ok": sent}

    def _send_notification(self, title: str, message: str) -> bool:
        if self.config.get("notifications") != "on" or self.desktop_notifier is None:
            return False
        try:
            self.desktop_notifier(title, message)
            return True
        except Exception:
            logger.exception("Notification Windows impossible")
            return False

    def notify_user(self, title: str, message: str) -> bool:
        """Notification d'une automatisation : au plus une toutes les 10 secondes."""
        now = time.monotonic()
        if self._last_notification and now - self._last_notification < 10:
            return False
        sent = self._send_notification(title, message)
        if sent:
            self._last_notification = now
        return sent

    def _app_info(self) -> Dict[str, Any]:
        return {
            "name": APP_NAME,
            "version": __version__,
            "data_dir": str(self.paths["root"]),
            "config_path": str(self.config_path),
            "db_path": str(self.paths["db"]),
            "platform": sys.platform,
            "debug": bool(__debug__),
        }

    def get_dashboard(self) -> Dict[str, Any]:
        logs = self.db.list_logs(limit=2000)
        today = date.today()
        buckets: Dict[str, int] = {(today - timedelta(days=i)).isoformat(): 0 for i in range(6, -1, -1)}
        today_count = 0
        for log in logs:
            dt = _parse_iso(log["created_at"])
            if not dt:
                continue
            local_day = dt.astimezone().date()
            if local_day == today:
                today_count += 1
            key = local_day.isoformat()
            if key in buckets:
                buckets[key] += 1
        series = [{"day": day, "count": count} for day, count in buckets.items()]
        status_counts = {
            row["status"]: int(row["c"])
            for row in self.db.query("SELECT status, COUNT(*) AS c FROM processed_tasks "
                "WHERE idempotency_key NOT LIKE '%:confirmed' GROUP BY status"
            )
        }
        rules = self.db.list_rules()
        permissions = self.permissions.list_all()
        moves_row = self.db.query_one("SELECT COUNT(*) AS c FROM file_moves WHERE undone = 0")
        batches_row = self.db.query_one("SELECT COUNT(DISTINCT batch_id) AS c FROM file_moves")
        return self._safe(
            {
                "assistant_name": self.config.get("assistant_name", "NEMESIS"),
                "today_events": today_count,
                "total_events": len(logs),
                "tasks": {
                    "total": sum(status_counts.values()),
                    "completed": status_counts.get("completed", 0),
                    "failed": status_counts.get("failed", 0),
                    "rejected": status_counts.get("rejected", 0),
                    "pending_confirmation": status_counts.get("pending_confirmation", 0),
                },
                "rules": {
                    "total": len(rules),
                    "active": sum(1 for r in rules if r["enabled"]),
                    "folder_watch": sum(1 for r in rules if r["trigger_type"] == "folder.watch"),
                    "scheduled": sum(1 for r in rules if r["trigger_type"] == "schedule.cron"),
                    "manual": sum(1 for r in rules if r["trigger_type"] == "manual"),
                },
                "files": {
                    "active_moves": int(moves_row["c"] if moves_row else 0),
                    "batches": int(batches_row["c"] if batches_row else 0),
                },
                "permissions": {
                    "allowed": sum(1 for p in permissions if p["mode"] == "allowed"),
                    "confirm": sum(1 for p in permissions if p["mode"] == "confirm"),
                    "denied": sum(1 for p in permissions if p["mode"] == "denied"),
                },
                "confirmations_pending": len(self.permissions.list_pending(True)),
                "activity_series": series,
                "recent_activity": logs[:8],
                "recent_runs": self.db.list_rule_runs(None, 6),
                "network": self.network.status(),
                "watcher": {
                    "mode": self.watcher.mode if self.watcher and self._watching_allowed() else "stopped",
                    "watched_folders": [str(p) for p in resolved_folders(self.config)],
                },
                "ai": {
                    "provider": self.ai.status()["provider"],
                    "provider_label": self.ai.status()["provider_label"],
                    "available": self.ai.status()["available"],
                },
                "cloud": {
                    "enabled": self.cloud.status()["cloud_enabled"],
                    "configured": self.cloud.status()["configured"],
                    "online": self.network.status()["online"],
                },
            }
        )

    # ------------------------------------------------------------------ settings / onboarding
    def _normalize_folders(self, raw_folders: Any) -> List[str]:
        if not isinstance(raw_folders, list):
            raise ValueError("La liste des dossiers surveillés est invalide.")
        out: List[str] = []
        for raw in raw_folders:
            text = str(raw).strip()
            if not text:
                continue
            try:
                path = Path(text).expanduser().resolve()
            except (OSError, RuntimeError) as exc:
                raise ValueError(f"Chemin invalide : {text}") from exc
            if not path.exists() or not path.is_dir():
                raise ValueError(f"Dossier introuvable : {path}")
            if str(path) not in out:
                out.append(str(path))
        return out

    def _require_setting(self, capability: str) -> None:
        if self.permissions.check(capability) != "allowed":
            raise ValueError(
                f"« {self.permissions.label(capability)} » est refusé. Change-le dans Autorisations, "
                "ou demande à l'administrateur si c'est lui qui limite."
            )

    @staticmethod
    def _clean_events(raw: Any) -> List[str]:
        events = [e for e in ("created", "moved", "modified") if isinstance(raw, list) and e in raw]
        if not events:
            raise ValueError("Choisis au moins un moment pour ranger automatiquement.")
        return events

    def update_settings(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Tout est vérifié avant d'être appliqué : un réglage invalide n'en modifie aucun."""
        if not isinstance(data, dict):
            raise ValueError("Paramètres invalides.")
        if set(data) - {"autostart"}:
            self._require_setting("system.settings")
        changed: List[str] = []
        new: Dict[str, Any] = {}
        if "assistant_name" in data:
            name = str(data["assistant_name"] or "").strip()
            if not name or len(name) > 40:
                raise ValueError("Le nom de l'assistant doit contenir entre 1 et 40 caractères.")
            new["assistant_name"] = name
            changed.append("assistant_name")
        if "theme" in data:
            theme = str(data["theme"])
            if theme not in ("dark", "light"):
                raise ValueError("Thème invalide.")
            new["theme"] = theme
            changed.append("theme")
        if "watched_folders" in data:
            folders = self._normalize_folders(data["watched_folders"])
            if not folders:
                raise ValueError("Sélectionne au moins un dossier à surveiller.")
            new["watched_folders"] = folders
            changed.append("watched_folders")
        for key in ("auto_organize", "clean_names", "detect_duplicates", "dry_run_default"):
            if key in data:
                if not isinstance(data[key], bool):
                    raise ValueError("Réglage invalide : oui ou non attendu.")
                new[key] = data[key]
                changed.append(key)
        if "watched_events" in data:
            new["watcher_events"] = self._clean_events(data["watched_events"])
            changed.append("watched_events")
        if "autostart" in data:
            desired = data["autostart"]
            if not isinstance(desired, bool):
                raise ValueError("Réglage invalide : oui ou non attendu.")
            if desired:  # Couper le démarrage automatique reste toujours possible.
                self._require_setting("system.autostart")
            ok = autostart_module.set_enabled(desired)
            if not ok and sys.platform == "win32":
                raise ValueError("Impossible de configurer le démarrage automatique Windows.")
            new["autostart"] = desired if ok else False
            changed.append("autostart")
        previous = {key: deepcopy(self.config[key]) for key in new if key in self.config}
        self.config.update(new)
        try:
            self._save_config()
        except OSError as exc:
            for key in new:
                self.config.pop(key, None)
            self.config.update(previous)
            raise ValueError("Réglages non enregistrés : le fichier est inaccessible ou le disque est plein.") from exc
        if "watched_folders" in data:
            self._refresh_watcher()
        self.db.add_log("INFO", "settings_updated", "Paramètres mis à jour", {"keys": changed})
        return self._safe({"ok": True, "config": public_config(self.config), "state": self.get_state()})

    def complete_onboarding(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Données d'assistant de configuration invalides.")
        self._require_setting("system.settings")
        payload = dict(data)
        if payload.get("autostart"):
            self._require_setting("system.autostart")
        events = self._clean_events(payload["watched_events"]) if "watched_events" in payload else None
        folder_input = payload.get("watched_folders") or self.config.get("watched_folders") or ["~/Downloads"]
        folders = self._normalize_folders(folder_input)
        if not folders:
            raise ValueError("Sélectionne au moins un dossier à surveiller pour continuer.")
        name = str(payload.get("assistant_name") or "NEMESIS").strip()[:40] or "NEMESIS"
        theme = str(payload.get("theme") or self.config.get("theme") or "dark")
        if theme not in ("dark", "light"):
            theme = "dark"
        ai_provider = str(payload.get("ai_provider") or "none")
        if self.ai.uses_gateway:
            # NEMESIS USER : aucun fournisseur, modèle ou clé API n'est stocké dans le profil.
            # Seules les préférences personnelles (consentement, mémoire) sont enregistrées.
            prefs: Dict[str, Any] = {}
            if "ai_consent" in payload:
                prefs["consent"] = bool(payload.get("ai_consent", False))
            if "ai_memory" in payload:
                prefs["memory_enabled"] = bool(payload.get("ai_memory", False))
            if prefs:
                self.ai.set_preferences(**prefs)
        else:
            if ai_provider not in ("none", "ollama", "gemini", "groq", "openai"):
                raise ValueError("Fournisseur IA invalide.")
            if ai_provider != "none":
                self.ai.configure(
                    provider=ai_provider,
                    model=str(payload.get("ai_model") or "").strip() or None,
                    api_key=str(payload.get("ai_api_key") or "") or None,
                    consent=bool(payload.get("ai_consent", False)),
                    memory_enabled=bool(payload.get("ai_memory", False)),
                )
        autostart_ok = autostart_module.is_enabled()
        if "autostart" in payload and bool(payload["autostart"]) != autostart_ok:
            if autostart_module.set_enabled(bool(payload["autostart"])):
                autostart_ok = bool(payload["autostart"])

        self.config["assistant_name"] = name
        self.config["theme"] = theme
        self.config["watched_folders"] = folders
        self.config["auto_organize"] = bool(payload.get("auto_organize", False))
        self.config["autostart"] = bool(autostart_ok)
        self.config["onboarding_completed"] = True
        if events is not None:
            self.config["watcher_events"] = events
        self._save_config()
        self._refresh_watcher()
        self.db.add_log(
            "INFO",
            "onboarding_completed",
            "Assistant de configuration terminé",
            {"assistant_name": name, "watched_folders": folders, "auto_organize": self.config["auto_organize"]},
        )
        return self.get_bootstrap()

    def reset_onboarding(self) -> Dict[str, Any]:
        self.config["onboarding_completed"] = False
        self._save_config()
        return self.get_bootstrap()

    def skip_onboarding(self) -> Dict[str, Any]:
        """Termine l'assistant avec les valeurs par défaut, sans rien activer (mode local)."""
        folders = []
        for raw in self.config.get("watched_folders", []):
            try:
                path = Path(str(raw)).expanduser().resolve()
            except (OSError, RuntimeError):
                continue
            if path.exists() and path.is_dir() and str(path) not in folders:
                folders.append(str(path))
        if folders:
            self.config["watched_folders"] = folders
        self.config["onboarding_completed"] = True
        self.config["auto_organize"] = False
        self._save_config()
        self._refresh_watcher()
        self.db.add_log("INFO", "onboarding_skipped", "Assistant de configuration passé (mode local par défaut)")
        return self.get_bootstrap()

    def get_bootstrap(self) -> Dict[str, Any]:
        return self._safe(
            {
                **self.get_state(),
                "dashboard": self.get_dashboard(),
                "permissions": self.permissions.list_all(),
                "rules": self.rules.list_rules(),
                "confirmations": self.permissions.list_pending(True),
                "ai": self.ai.status(),
                "services": self.services_status(),
                "activity": self.list_activity(80),
            }
        )

    # ------------------------------------------------------------------ permissions / confirmations
    def set_permission(self, capability: str, mode: str, scopes: Optional[List[str]] = None) -> Dict[str, Any]:
        permission = self.permissions.set(capability, mode, scopes)
        if capability == "network.access" and mode != "allowed":
            # Par cohérence, le mode connecté ne peut rester actif sans accès réseau autorisé.
            if self.config.get("services", {}).get("cloud_enabled"):
                self.config["services"]["cloud_enabled"] = False
                self._save_config()
        self.db.add_log(
            "INFO",
            "permission_updated",
            f"Autorisation « {self.permissions.label(capability)} » : "
            + {"allowed": "autorisé", "confirm": "demander", "denied": "refusé"}[mode],
            {"capability": capability, "mode": mode, "scopes": permission.get("scopes") or []},
        )
        return self._safe({"ok": True, "permission": permission, "permissions": self.permissions.list_all()})

    def list_confirmations(self, include_resolved: bool = False) -> List[Dict[str, Any]]:
        return self._safe(self.permissions.list_pending(not include_resolved))

    def resolve_confirmation(self, conf_id: str, approve: bool) -> Dict[str, Any]:
        existing = self.permissions.get_pending(conf_id)
        if not existing:
            raise ValueError("Confirmation introuvable.")
        if existing["status"] != "pending":
            raise ValueError("Cette confirmation a déjà été traitée.")
        resolved = self.permissions.resolve(conf_id, approve)
        if not resolved:
            raise ValueError("Confirmation introuvable.")
        outcome: Dict[str, Any] = {"ok": True, "approved": bool(approve), "confirmation_id": conf_id}
        if approve and existing["kind"] == "task":
            outcome["execution"] = self._safe(self.executor.approve_confirmation(resolved))
        if existing["kind"] == "task":
            done = outcome.get("execution") or {"status": "rejected", "result": {"error": "Tu as refusé cette action."}}
            self._close_task(existing, str(done.get("status") or "failed"), done.get("result") or {})
        self.db.add_log(
            "INFO",
            "confirmation_resolved",
            f"Confirmation {'approuvée' if approve else 'refusée'} : {existing['title']}",
            {"confirmation_id": conf_id, "approve": bool(approve)},
        )
        return outcome

    def _close_task(self, confirmation: Dict[str, Any], status: str, result: Dict[str, Any]) -> None:
        """Reporte l'issue d'une confirmation sur la tâche, la file et l'exécution de règle d'origine."""
        payload = confirmation.get("payload") or {}
        key, task_id = str(payload.get("original_key") or ""), str(payload.get("task_id") or "")
        self.db.execute(
            "UPDATE processed_tasks SET status = ?, result_json = ? "
            "WHERE idempotency_key = ? AND status = 'pending_confirmation'",
            (status, json.dumps(result, ensure_ascii=False, default=str), key),
        )
        self.db.execute(
            "UPDATE local_queue SET status = ? WHERE idempotency_key = ? AND status = 'awaiting_confirmation'",
            ({"completed": "done", "rejected": "rejected"}.get(status, "failed"), key),
        )
        if payload.get("rule_id"):
            message = self.rules._summarize(str(payload.get("action") or ""), status, result)
            for run in self.db.list_rule_runs(str(payload["rule_id"]), 500):
                task = run["details"].get("task") or {}
                if run["status"] == "pending_confirmation" and task.get("task_id") == task_id:
                    self.db.execute(
                        "UPDATE rule_runs SET status = ?, message = ? WHERE id = ?", (status, message, run["id"])
                    )

    def _reconcile_confirmations(self) -> None:
        """Au démarrage : aucune tâche ne reste « en attente » si sa question a déjà reçu une réponse."""
        rows = self.db.query("SELECT result_json FROM processed_tasks WHERE status = 'pending_confirmation'")
        for row in rows:
            try:
                conf = self.permissions.get_pending(str(json.loads(row["result_json"]).get("confirmation_id")))
            except (ValueError, AttributeError):
                continue
            if conf is None or conf["status"] == "pending":
                continue
            if conf["status"] == "denied":
                self._close_task(conf, "rejected", {"error": "Tu as refusé cette action."})
                continue
            done = self.db.is_already_processed(str((conf["payload"] or {}).get("idempotency_key")))
            if done:
                self._close_task(conf, done["status"], done["result"])
            else:
                self._close_task(conf, "failed", {"error": "Action interrompue par l'arrêt de NEMESIS."})

    # ------------------------------------------------------------------ assistant (demande → plan → accord)
    def assistant_prepare(
        self, text: str, folder: Optional[str] = None, timezone_name: Optional[str] = None
    ) -> Dict[str, Any]:
        return self._safe(self.assistant.prepare(text, folder, timezone_name))

    def assistant_run(self, plan_id: str) -> Dict[str, Any]:
        return self._safe(self.assistant.run(plan_id))

    # ------------------------------------------------------------------ files
    def scan_folder(self, folder: Optional[str] = None) -> Dict[str, Any]:
        return self._run_task("scan_folder", {"folder": folder} if folder else {})

    def sort_folder(
        self,
        folder: Optional[str] = None,
        dry_run: bool = True,
        clean_names: Optional[bool] = None,
        detect_duplicates: Optional[bool] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"dry_run": bool(dry_run)}
        if folder:
            payload["folder"] = folder
        if clean_names is not None:
            payload["clean_names"] = bool(clean_names)
        if detect_duplicates is not None:
            payload["detect_duplicates"] = bool(detect_duplicates)
        return self._run_task("sort_downloads", payload)

    def undo_last_batch(self, batch_id: Optional[str] = None) -> Dict[str, Any]:
        return self._run_task("undo_batch", {"batch_id": batch_id} if batch_id else {})

    def organize_file(
        self,
        file_path: str,
        destination_folder: Optional[str] = None,
        clean_names: Optional[bool] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"file_path": file_path, "dry_run": dry_run}
        if clean_names is not None:
            payload["clean_names"] = bool(clean_names)
        if destination_folder:
            payload["destination_folder"] = destination_folder
        return self._run_task("organize_file", payload)

    def move_file(self, file_path: str, destination_folder: str, dry_run: bool = False) -> Dict[str, Any]:
        return self._run_task(
            "move_file", {"file_path": file_path, "destination_folder": destination_folder, "dry_run": dry_run}
        )

    def rename_file(
        self,
        file_path: str,
        new_name: Optional[str] = None,
        pattern: Optional[str] = None,
        clean_names: bool = True,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"file_path": file_path, "clean_names": clean_names, "dry_run": dry_run}
        if new_name:
            payload["new_name"] = new_name
        if pattern:
            payload["pattern"] = pattern
        return self._run_task("rename_file", payload)

    def process_document(self, kind: str, file_path: str) -> Dict[str, Any]:
        if kind not in ("pdf", "excel"):
            raise ValueError("Type de document invalide (pdf ou excel).")
        return self._run_task(f"process_{kind}", {"file_path": file_path})

    def list_batches(self) -> List[Dict[str, Any]]:
        return self._safe(self.db.list_batches(20))

    def list_reports(self) -> List[Dict[str, Any]]:
        reports: List[Dict[str, Any]] = []
        if self.paths["reports"].exists():
            files = sorted(
                (p for p in self.paths["reports"].iterdir() if p.is_file()),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            for p in files[:30]:
                reports.append({"name": p.name, "path": str(p), "size": p.stat().st_size, "modified_at": p.stat().st_mtime})
        return self._safe(reports)

    # ------------------------------------------------------------------ rules
    def list_rules(self) -> List[Dict[str, Any]]:
        return self._safe(self.rules.list_rules())

    def get_rule(self, rule_id: str) -> Optional[Dict[str, Any]]:
        return self._safe(self.rules.get_rule(rule_id))

    def create_rule(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self._safe(self.rules.create_rule(data))

    def update_rule(self, rule_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        rule = self.rules.update_rule(rule_id, data)
        self.db.add_log("INFO", "rule_updated", f"Règle modifiée : {rule['name']}", {"rule_id": rule_id})
        return self._safe(rule)

    def delete_rule(self, rule_id: str) -> Dict[str, Any]:
        return {"ok": self.rules.delete_rule(rule_id)}

    def toggle_rule(self, rule_id: str, enabled: bool) -> Dict[str, Any]:
        rule = self.rules.set_enabled(rule_id, bool(enabled))
        state = "activée" if enabled else "mise en pause"
        self.db.add_log("INFO", "rule_toggled", f"Règle {state} : {rule['name']}", {"rule_id": rule_id})
        return self._safe(rule)

    def run_rule(self, rule_id: str) -> Dict[str, Any]:
        return self._safe(self.rules.run_rule(rule_id, trigger="manual", respect_enabled=False))

    def validate_rule(self, data: Dict[str, Any]) -> Dict[str, Any]:
        try:
            return self._safe({"valid": True, "rule": self.rules.validate_rule(data), "error": None})
        except ValueError as exc:
            return {"valid": False, "rule": None, "error": str(exc)}

    def list_rule_runs(self, rule_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        return self._safe(self.db.list_rule_runs(rule_id, limit))

    # ------------------------------------------------------------------ activity
    def list_activity(self, limit: int = 100, level: Optional[str] = None) -> Dict[str, Any]:
        return self._safe(
            {
                "logs": self.db.list_logs(limit=max(1, min(int(limit), 500)), level=level),
                "permission_events": self.permissions.history(60),
                "rule_runs": self.db.list_rule_runs(None, 40),
                "batches": self.db.list_batches(15),
                "confirmations": self.permissions.list_pending(False),
            }
        )

    # ------------------------------------------------------------------ AI
    def ai_status(self) -> Dict[str, Any]:
        return self._safe(self.ai.status())

    def ai_set_preferences(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Préférences IA personnelles (consentement, mémoire) — jamais de clé ni de fournisseur."""
        if not isinstance(data, dict):
            raise ValueError("Préférences IA invalides.")
        status = self.ai.set_preferences(
            consent=data.get("consent") if "consent" in data else None,
            memory_enabled=data.get("memory_enabled") if "memory_enabled" in data else None,
        )
        return self._safe({"ok": True, "ai": status})

    def ai_configure(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Configuration IA invalide.")
        status = self.ai.configure(
            provider=str(data.get("provider") or "none"),
            model=data.get("model") if "model" in data else None,
            api_key=data.get("api_key") if "api_key" in data else None,
            consent=data.get("consent") if "consent" in data else None,
            memory_enabled=data.get("memory_enabled") if "memory_enabled" in data else None,
            ollama_url=data.get("ollama_url") if "ollama_url" in data else None,
        )
        return self._safe({"ok": True, "ai": status})

    def ai_probe(self, provider: Optional[str] = None) -> Dict[str, Any]:
        return self._safe(self.ai.probe(provider))

    def ai_chat(
        self,
        message: str,
        history: Optional[List[Dict[str, str]]] = None,
        explicit_consent: bool = False,
    ) -> Dict[str, Any]:
        return self._safe(self.ai.chat(message, history=history, explicit_consent=bool(explicit_consent)))

    def ai_generate_rule(self, prompt: str, explicit_consent: bool = False) -> Dict[str, Any]:
        generated = self.ai.generate_rule(prompt, explicit_consent=bool(explicit_consent))
        draft = generated["draft"]
        try:
            clean = self.rules.validate_rule(draft)
            valid, error = True, None
        except ValueError as exc:
            clean, valid, error = draft, False, str(exc)
        return self._safe(
            {
                "provider": generated["provider"],
                "draft": clean,
                "raw": draft if not valid else None,
                "valid": valid,
                "error": error,
            }
        )

    def ai_clear_memory(self) -> Dict[str, Any]:
        self.ai.clear_memory()
        return {"ok": True}

    # ------------------------------------------------------------------ services / cloud / updates
    def services_status(self) -> Dict[str, Any]:
        return self._safe(
            {
                "cloud": self.cloud.status(),
                "ai": self.ai.status(),
                "network": self.network.status(),
                "update": {
                    "enabled": bool(self._update_settings().get("check_updates")),
                    "repo": self._update_settings().get("update_repo", ""),
                    "permission": self.permissions.check("updates.check"),
                    "updated_from": self._updated_from,
                    "current_version": __version__,
                    "latest": self._latest_update,
                },
                "app": self._app_info(),
            }
        )

    def configure_services(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Configuration des services invalide.")
        self.cloud.configure(
            enabled=bool(data["enabled"]) if "enabled" in data else None,
            hub_url=data.get("hub_url") if "hub_url" in data else None,
            agent_id=data.get("agent_id") if "agent_id" in data else None,
            token=data.get("token") if "token" in data else None,
            hmac_secret=data.get("hmac_secret") if "hmac_secret" in data else None,
            consent=bool(data.get("consent", False)),
        )
        if "check_updates" in data or "update_repo" in data:
            svc = self.config.setdefault("services", {})
            if "check_updates" in data:
                svc["check_updates"] = bool(data["check_updates"])
            if "update_repo" in data:
                repo = str(data["update_repo"] or "").strip()
                if repo and updates_module._repo_slug(repo) is None:
                    raise ValueError("Dépôt GitHub invalide (format proprietaire/depot).")
                svc["update_repo"] = repo
            self._save_config()
        return self.services_status()

    def test_cloud(self) -> Dict[str, Any]:
        return self.cloud.test_connection()

    def sync_cloud_now(self) -> Dict[str, Any]:
        status = self.cloud.status()
        if not status["cloud_enabled"]:
            raise ValueError("Le mode connecté est désactivé.")
        if status["network_permission"] != "allowed":
            raise ValueError("Autorise « Accès réseau » avant de synchroniser.")
        self.network.check_now()
        if not self.network.status().get("online"):
            return {"ok": False, "error": "Hors ligne : le mode local continue de fonctionner."}
        summary = self.cloud.sync_once(len(self.watcher.watched) if self.watcher else len(resolved_folders(self.config)), version=__version__)
        if summary.get("ok"):
            self.db.add_log("INFO", "cloud_sync_manual", "Synchronisation manuelle réussie", summary)
        return self._safe({**summary, "status": self.cloud.status()})

    def _update_settings(self) -> Dict[str, Any]:
        """Réglages de mise à jour : ceux de l'administrateur (globaux), sinon ceux du profil."""
        if self._update_settings_provider is not None:
            try:
                return dict(self._update_settings_provider() or {})
            except Exception:
                logger.exception("Réglages de mise à jour illisibles")
                return {}
        return self.config.get("services", {})

    def _update_loop(self) -> None:
        delay = UPDATE_FIRST_CHECK_SECONDS
        while not self._stop_event.wait(delay):
            if self._install_lock.acquire(blocking=False):
                try:
                    self_update.clean_up(self.paths["updates"])
                finally:
                    self._install_lock.release()
            delay = UPDATE_CHECK_SECONDS if self.auto_check_update() else UPDATE_RETRY_SECONDS

    def auto_check_update(self) -> bool:
        """Vérification de fond. Prévient une seule fois par version. Faux si elle doit être retentée."""
        if not self._update_settings().get("check_updates") or self.permissions.check("updates.check") != "allowed":
            return False
        try:
            info = self.check_updates(log=False)
            if not info.get("update_available"):
                return True
            version = str(info.get("latest_version") or "").lstrip("vV")
            self._refresh_interface()
            if self.db.get_setting("update_notified_version") != version and self.config.get("notifications") == "on":
                if not self._send_notification(
                    f"NEMESIS {version} est disponible", "Clique ici pour ouvrir NEMESIS et faire la mise à jour."
                ):
                    return False
                self.db.set_setting("update_notified_version", version)
                self.db.add_log("INFO", "update_notified", f"Nouvelle version annoncée : {version}")
            return True
        except Exception as exc:
            logger.info("Vérification automatique des mises à jour impossible : %s", exc)
            return False

    def _refresh_interface(self) -> None:
        if self._window is not None:
            try:
                self._window.evaluate_js("window.dispatchEvent(new Event('nemesis:refresh'))")
            except Exception:
                logger.debug("Interface non prête pour un rafraîchissement")

    def install_update(self) -> Dict[str, Any]:
        """Télécharge, vérifie, puis confie l'installation à la fenêtre de mise à jour (après un clic)."""
        if sys.platform != "win32" or not getattr(sys, "frozen", False):
            raise ValueError("La mise à jour ne fonctionne que dans l'application installée.")
        if not self._install_lock.acquire(blocking=False):
            raise ValueError("L'installation est déjà en cours.")
        try:
            done = self.download_update()
            self._set_progress("prepare")
            version = str(done["version"] or "").lstrip("vV")
            self_update.start_helper(self.paths["updates"], Path(done["path"]), done["sha256"], version)
            self._set_progress("restart")
        except OSError as exc:
            raise RuntimeError("Impossible de préparer la mise à jour (espace disque ou accès refusé).") from exc
        finally:
            self._install_lock.release()
        self.db.add_log("INFO", "update_install_started", f"Installation de la version {done['version']} lancée")
        if self.quit_callback is not None:
            timer = threading.Timer(1.5, self.quit_callback)
            timer.daemon = True
            timer.start()
        return {"ok": True, "version": done["version"]}

    def _set_progress(self, phase: str, received: int = 0, total: int = 0) -> None:
        self._update_progress = {"phase": phase, "received": received, "total": total}

    def update_progress(self) -> Dict[str, Any]:
        return dict(self._update_progress)

    def check_updates(self, log: bool = True) -> Dict[str, Any]:
        svc = self._update_settings()
        if not svc.get("check_updates"):
            return {"enabled": False, "message": "La vérification des mises à jour est désactivée."}
        repo = str(svc.get("update_repo") or "")
        if not repo:
            raise ValueError("Renseigne le dépôt GitHub des releases.")
        if self.permissions.check("updates.check") == "denied":
            raise ValueError("Permission « Mises à jour de NEMESIS » refusée.")
        if not self.network.status().get("online"):
            self.network.check_now()
        if not self.network.status().get("online"):
            raise ValueError("Hors ligne : impossible de vérifier les mises à jour.")
        release = updates_module.fetch_latest_release(repo)
        info = updates_module.evaluate_update(release, __version__)
        checksums_text = ""
        checksums_asset = next(
            (a for a in release["assets"] if a["name"] == info.get("checksums_asset_name")), None
        )
        if checksums_asset:
            try:
                with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                    res = client.get(checksums_asset["url"])
                if res.status_code == 200:
                    checksums_text = res.text
            except httpx.RequestError:
                checksums_text = ""
        info["checksums"] = updates_module.parse_checksums(checksums_text) if checksums_text else {}
        self._latest_update = info
        if log:
            self.db.add_log(
                "INFO",
                "update_checked",
                "Mise à jour disponible" if info["update_available"] else "NEMESIS est à jour",
                {"latest": info["latest_version"], "current": __version__},
            )
        return self._safe(info)

    def download_update(self, sha256: str = "") -> Dict[str, Any]:
        info = self._latest_update
        if not info or not info.get("update_available"):
            raise ValueError("Aucune mise à jour vérifiée n'est disponible.")
        installer = info.get("installer")
        if not installer:
            raise ValueError("Aucun installateur .exe n'est publié dans cette release.")
        expected = str(info.get("checksums", {}).get(installer["name"]) or sha256 or "").lower()
        if len(expected) != 64:
            raise ValueError(
                "Aucune empreinte SHA-256 publiée pour l'installateur : téléchargement refusé par sécurité."
            )
        if self.permissions.check("updates.check") == "denied":
            raise ValueError("Permission « Mises à jour de NEMESIS » refusée.")
        if not updates_module.is_release_url(installer["url"], (info.get("release") or {}).get("repo", "")):
            raise ValueError("Adresse de téléchargement inattendue : mise à jour refusée par sécurité.")
        target = self.paths["updates"] / Path(installer["name"]).name
        tmp = target.with_suffix(".part")
        try:
            with httpx.Client(timeout=httpx.Timeout(180.0, connect=10.0), follow_redirects=True) as client:
                with client.stream("GET", installer["url"]) as res:
                    if res.status_code >= 400:
                        raise RuntimeError(f"Téléchargement refusé (HTTP {res.status_code}).")
                    total = int(res.headers.get("content-length") or installer.get("size") or 0)
                    received = 0
                    self._set_progress("download", 0, total)
                    with tmp.open("wb") as fh:
                        for chunk in res.iter_bytes():
                            fh.write(chunk)
                            received += len(chunk)
                            self._set_progress("download", received, total)
        except httpx.RequestError as exc:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"Téléchargement impossible ({type(exc).__name__}).") from exc
        self._set_progress("verify")
        if not updates_module.verify_sha256(tmp, expected):
            tmp.unlink(missing_ok=True)
            raise RuntimeError("Empreinte SHA-256 invalide : le fichier téléchargé a été supprimé.")
        tmp.replace(target)
        self.db.add_log(
            "INFO", "update_downloaded", "Mise à jour téléchargée et vérifiée (SHA-256)",
            {"file": target.name, "sha256": expected},
        )
        return {"ok": True, "path": str(target), "sha256": expected, "version": info.get("latest_version")}

    # ------------------------------------------------------------------ backup / restore / wipe
    def export_data(self) -> Dict[str, Any]:
        path = backup_module.export_data(self.db, self.config, self.paths["exports"])
        return {"ok": True, "path": str(path), "name": path.name}

    def export_config(self) -> Dict[str, Any]:
        path = backup_module.export_config(self.config, self.paths["exports"])
        return {"ok": True, "path": str(path), "name": path.name}

    def backup_database(self) -> Dict[str, Any]:
        path = backup_module.backup_database(self.db, self.paths["backups"])
        return {"ok": True, "path": str(path), "name": path.name}

    def restore_config(self, path: str) -> Dict[str, Any]:
        new_config = backup_module.import_config(Path(path), self.config_path, self.paths["backups"])
        self.config.clear()
        self.config.update(new_config)
        self._refresh_watcher()
        self.db.add_log("INFO", "config_restored", "Configuration restaurée", {"file": Path(path).name})
        return self._safe({"ok": True, "config": public_config(self.config), "state": self.get_state()})

    def wipe_local_data(self, confirmation: str, keep_config: bool = True, keep_reports: bool = False) -> Dict[str, Any]:
        if str(confirmation).strip().upper() != "EFFACER":
            raise ValueError("Saisis EFFACER pour confirmer l'effacement des données locales.")
        result = backup_module.wipe_local_data(
            self.db, self.config_path, self.paths, keep_config=bool(keep_config), keep_reports=bool(keep_reports)
        )
        if not keep_config:
            fresh = load_config(self.config_path)
            self.config.clear()
            self.config.update(fresh)
        self.permissions.ensure_defaults()
        if self.db.table_count("rules") == 0:
            self.rules.create_default_rules()
        self.db.set_setting("default_rules_seeded", "1")
        self.db.add_log("INFO", "wipe_completed", "Effacement local terminé", result)
        self._refresh_watcher()
        return self._safe({"ok": True, **result, "state": self.get_state()})

    # ------------------------------------------------------------------ dialogs / shell
    def pick_folder(self) -> Optional[str]:
        return self._pick(True)

    def pick_file(self) -> Optional[str]:
        return self._pick(False)

    def _pick(self, folder: bool) -> Optional[str]:
        if self._window is None:
            raise RuntimeError("Sélecteur de fichiers indisponible hors de l'application Desktop.")
        import webview

        file_dialog = getattr(webview, "FileDialog", None)
        if file_dialog is not None:
            dialog_type = file_dialog.FOLDER if folder else file_dialog.OPEN
        else:
            dialog_type = webview.FOLDER_DIALOG if folder else webview.OPEN_DIALOG
        try:
            result = self._window.create_file_dialog(dialog_type, allow_multiple=False)
        except TypeError:
            result = self._window.create_file_dialog(dialog_type, multiple=False)
        if not result:
            return None
        if isinstance(result, (list, tuple)):
            return str(result[0]) if result else None
        return str(result)

    def open_data_folder(self, kind: str = "root") -> Dict[str, Any]:
        mapping = {
            "root": self.paths["root"],
            "reports": self.paths["reports"],
            "backups": self.paths["backups"],
            "logs": self.paths["logs"],
            "exports": self.paths["exports"],
            "updates": self.paths["updates"],
        }
        target = mapping.get(kind)
        if not target:
            raise ValueError("Dossier inconnu.")
        target.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            os.system(f'open "{target}"')
        else:
            os.system(f'xdg-open "{target}"')
        return {"ok": True, "path": str(target)}

    def open_url(self, url: str) -> Dict[str, Any]:
        import webbrowser

        clean = str(url or "").strip()
        if not clean.lower().startswith(("https://", "http://")):
            raise ValueError("Seules les URL http(s) peuvent être ouvertes.")
        webbrowser.open(clean)
        return {"ok": True}

    def get_about(self) -> Dict[str, Any]:
        return self._safe(
            {
                "app": self._app_info(),
                "autostart_enabled": autostart_module.is_enabled(),
                "license": "AGPL-3.0-or-later",
                "paths": {k: str(v) for k, v in self.paths.items() if k not in ("root",)},
            }
        )
