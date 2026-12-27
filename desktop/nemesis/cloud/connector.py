from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from typing import Any, Callable, Dict, List, Optional

import httpx

from nemesis.core.connectivity import NetworkMonitor
from nemesis.core.db import LocalDatabase
from nemesis.engine.executor import ALLOWED_ACTIONS
from nemesis.security.permissions import PermissionManager

LOCAL_HOST_RE = re.compile(r"^https?://(localhost|127\.0\.0\.1)(:\d+)?(/.*)?$", re.IGNORECASE)


class CloudError(RuntimeError):
    pass


class CloudConnector:
    """Connecteur facultatif vers le Hub Cloud NEMESIS. Désactivé par défaut, jamais requis."""

    def __init__(
        self,
        db: LocalDatabase,
        config: Dict[str, Any],
        secrets,
        permissions: PermissionManager,
        network: NetworkMonitor,
        save_config_cb: Callable[[], None],
        execute_task_cb: Callable[[str, str, str, Dict[str, Any]], Dict[str, Any]],
        admin_settings: Optional[Callable[[], Dict[str, Any]]] = None,
        admin_secrets: Any = None,
    ) -> None:
        self.db = db
        self.config = config
        self.secrets = secrets
        self.permissions = permissions
        self.network = network
        self._save = save_config_cb
        self._execute_task = execute_task_cb
        self._admin_settings = admin_settings
        self._admin_secrets = admin_secrets
        self.last_sync_at: Optional[float] = None
        self.last_error: Optional[str] = None
        self.last_auth_error: Optional[str] = None

    def _admin_services(self) -> Optional[Dict[str, Any]]:
        """Réglages du Hub posés dans l'espace admin, ou None si l'admin n'a renseigné aucun Hub.

        Dès que l'admin a renseigné une adresse, elle seule fait foi : ni les réglages ni les secrets
        du profil ne sont utilisés. En cas de réglage illisible ou sans consentement, le Hub reste coupé.
        """
        if self._admin_settings is None:
            return None
        try:
            svc = dict(self._admin_settings() or {})
        except Exception:
            return {"cloud_enabled": False, "hub_url": "", "agent_id": "nemesis-desktop"}
        if not str(svc.get("hub_url") or "").strip():
            return None
        try:
            self._normalize_url(str(svc["hub_url"]))
            secure = True
        except CloudError:
            secure = False  # Adresse non chiffrée enregistrée par une ancienne version.
        svc["cloud_enabled"] = secure and svc.get("cloud_enabled") is True and svc.get("cloud_consent") is True
        svc["agent_id"] = str(svc.get("agent_id") or "nemesis-desktop")
        return svc

    def _secret(self, name: str) -> Optional[str]:
        store = self._admin_secrets if self._admin_services() is not None else self.secrets
        return store.get(name) if store is not None else None

    @property
    def services(self) -> Dict[str, Any]:
        managed = self._admin_services()
        if managed is not None:
            return managed
        svc = self.config.setdefault("services", {})
        svc.setdefault("network_access", False)
        svc.setdefault("cloud_enabled", False)
        svc.setdefault("hub_url", "")
        svc.setdefault("agent_id", "nemesis-desktop")
        svc.setdefault("check_updates", False)
        svc.setdefault("update_repo", "")
        return svc

    def _normalize_url(self, raw: str) -> str:
        url = str(raw or "").strip().rstrip("/")
        if not url:
            return ""
        if not re.match(r"^https?://", url, re.IGNORECASE):
            raise CloudError("L'URL du Hub doit commencer par https:// (ou http://localhost en développement).")
        if not url.lower().startswith("https://") and not LOCAL_HOST_RE.match(url):
            raise CloudError("HTTPS est obligatoire pour un Hub distant (HTTP toléré uniquement pour localhost).")
        return url

    def status(self) -> Dict[str, Any]:
        svc = self.services
        hub_url = str(svc.get("hub_url") or "")
        return {
            "cloud_enabled": bool(svc.get("cloud_enabled")),
            "hub_url": hub_url,
            "agent_id": svc.get("agent_id", "nemesis-desktop"),
            "configured": bool(hub_url and self._secret("cloud.token") and self._secret("cloud.hmac_secret")),
            "has_token": bool(self._secret("cloud.token")),
            "has_hmac": bool(self._secret("cloud.hmac_secret")),
            "network_permission": self.permissions.check("network.access"),
            "network": self.network.status(),
            "last_sync_at": self.last_sync_at,
            "last_error": self.last_error,
            "last_auth_error": self.last_auth_error,
            "check_updates": bool(svc.get("check_updates")),
            "update_repo": svc.get("update_repo", ""),
            "disclosure": (
                "L'activation du mode connecté envoie au Hub configuré : l'état de l'agent, les journaux "
                "d'activité et les résultats des tâches distantes. Les fichiers restent sur ce PC ; seules "
                "les actions que tu autorises sont exécutées localement après contrôle des permissions."
            ),
        }

    def configure(
        self,
        *,
        enabled: Optional[bool] = None,
        hub_url: Optional[str] = None,
        agent_id: Optional[str] = None,
        token: Optional[str] = None,
        hmac_secret: Optional[str] = None,
        consent: bool = False,
    ) -> Dict[str, Any]:
        if self._admin_services() is not None:
            raise CloudError("Le Hub est réglé dans l'espace admin. Modifie-le là-bas.")
        svc = self.services
        if hub_url is not None:
            svc["hub_url"] = self._normalize_url(hub_url)
        if agent_id is not None:
            clean_id = re.sub(r"[^A-Za-z0-9._-]", "-", str(agent_id).strip())[:64]
            if not clean_id:
                raise CloudError("Identifiant d'agent invalide.")
            svc["agent_id"] = clean_id
        if token is not None:
            if token:
                self.secrets.set("cloud.token", str(token))
            else:
                self.secrets.delete("cloud.token")
        if hmac_secret is not None:
            if hmac_secret:
                self.secrets.set("cloud.hmac_secret", str(hmac_secret))
            else:
                self.secrets.delete("cloud.hmac_secret")
        if enabled is True:
            if self.permissions.check("network.access") == "denied":
                raise CloudError(
                    "Autorise d'abord « Accès réseau » dans la page Autorisations, puis active le mode connecté."
                )
            if not consent and not svc.get("cloud_enabled"):
                raise CloudError("Consentement explicite requis pour activer le mode connecté.")
            if not svc.get("hub_url"):
                raise CloudError("Renseigne l'URL du Hub avant d'activer le mode connecté.")
            if not (self._secret("cloud.token") and self._secret("cloud.hmac_secret")):
                raise CloudError("Renseigne le jeton d'agent et le secret HMAC avant d'activer le mode connecté.")
            svc["cloud_enabled"] = True
        elif enabled is False:
            svc["cloud_enabled"] = False
        self._save()
        self.db.add_log("INFO", "cloud_configured", "Mode connecté mis à jour",
                        {"enabled": bool(svc.get("cloud_enabled")), "hub_url": svc.get("hub_url", "")})
        return self.status()

    def test_connection(self) -> Dict[str, Any]:
        svc = self.services
        url = self._normalize_url(str(svc.get("hub_url") or ""))
        if not url:
            return {"ok": False, "message": "Aucune URL de Hub configurée."}
        if self.permissions.check("network.access") == "denied":
            return {"ok": False, "message": "Permission « Accès réseau » refusée."}
        if not self.network.status().get("online"):
            self.network.check_now()
        if not self.network.status().get("online"):
            return {"ok": False, "message": "Hors ligne : le mode local continue de fonctionner."}
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=5.0) as client:
                res = client.get(f"{url}/api/health")
            latency = int((time.perf_counter() - started) * 1000)
            if res.status_code >= 400:
                return {"ok": False, "message": f"Le Hub a répondu HTTP {res.status_code}."}
            return {"ok": True, "message": f"Hub joignable ({latency} ms).", "latency_ms": latency}
        except httpx.RequestError as exc:
            return {"ok": False, "message": f"Hub injoignable ({type(exc).__name__})."}

    def _sign(self, body: bytes) -> str:
        secret = self._secret("cloud.hmac_secret") or ""
        return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()

    def _headers(self, body: bytes) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self._secret('cloud.token') or ''}",
            "X-Agent-Id": str(self.services.get("agent_id") or "nemesis-desktop"),
            "X-Nemesis-Signature": self._sign(body),
            "Content-Type": "application/json",
        }

    def sync_once(self, watched_count: int, version: str = "1.0.0") -> Dict[str, Any]:
        """Cycle connecté : heartbeat, journaux, tâches distantes. Ne lève jamais vers l'appelant."""
        svc = self.services
        if not svc.get("cloud_enabled"):
            return {"skipped": True, "reason": "disabled"}
        if self.permissions.check("network.access") != "allowed":
            return {"skipped": True, "reason": "network_not_allowed"}
        if not self.network.status().get("online"):
            return {"skipped": True, "reason": "offline"}
        url = str(svc.get("hub_url") or "").rstrip("/")
        token = self._secret("cloud.token")
        hmac_secret = self._secret("cloud.hmac_secret")
        if not url or not token or not hmac_secret:
            self.last_error = "Configuration du Hub incomplète."
            return {"ok": False, "error": self.last_error}

        agent_id = str(svc.get("agent_id") or "nemesis-desktop")
        summary = {"ok": True, "tasks": 0, "logs_pushed": 0}
        try:
            with httpx.Client(base_url=url, timeout=httpx.Timeout(10.0, connect=5.0)) as client:
                heartbeat = {
                    "agent_id": agent_id,
                    "status": "online",
                    "watched_folders": watched_count,
                    "version": version,
                    "mode": "desktop-local-first",
                }
                body = json.dumps(heartbeat).encode("utf-8")
                res = client.post("/api/agent/heartbeat", content=body, headers=self._headers(body))
                if res.status_code in (401, 403):
                    self.last_auth_error = f"Authentification refusée par le Hub (HTTP {res.status_code})."
                    self.last_error = self.last_auth_error
                    return {"ok": False, "auth_error": True, "error": self.last_error}
                if res.status_code >= 400:
                    raise CloudError(f"Heartbeat refusé (HTTP {res.status_code}).")

                # Journaux locaux non synchronisés
                logs = self.db.get_unsynced_logs(30)
                if logs:
                    payload = {
                        "agent_id": agent_id,
                        "logs": [
                            {
                                "level": l["level"],
                                "event_type": l["event_type"],
                                "message": l["message"],
                                "details": l.get("details", {}),
                                "created_at": l["created_at"],
                            }
                            for l in logs
                        ],
                    }
                    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                    res = client.post("/api/agent/logs/batch", content=body, headers=self._headers(body))
                    if res.status_code < 400:
                        self.db.mark_logs_synced([int(l["id"]) for l in logs])
                        summary["logs_pushed"] = len(logs)

                # Tâches distantes (toujours soumises aux permissions locales)
                res = client.get(
                    f"/api/agent/tasks/pending?agent_id={agent_id}",
                    headers={"Authorization": f"Bearer {token}"},
                )
                if res.status_code in (401, 403):
                    self.last_auth_error = f"Authentification refusée par le Hub (HTTP {res.status_code})."
                    self.last_error = self.last_auth_error
                    return {"ok": False, "auth_error": True, "error": self.last_error}
                if res.status_code == 200:
                    tasks = (res.json() or {}).get("tasks") or []
                    for task in tasks if isinstance(tasks, list) else []:
                        task_id = str(task.get("task_id") or "")
                        action = str(task.get("action") or "")
                        if not task_id or action not in ALLOWED_ACTIONS:
                            continue
                        payload = task.get("payload") if isinstance(task.get("payload"), dict) else {}
                        idem = str(task.get("idempotency_key") or f"cloud-{task_id}")
                        result = self._execute_task(idem, task_id, action, payload)
                        result_body = json.dumps(result, ensure_ascii=False).encode("utf-8")
                        report = client.post(
                            f"/api/agent/tasks/{task_id}/result",
                            content=result_body,
                            headers=self._headers(result_body),
                        )
                        if report.status_code < 400:
                            summary["tasks"] += 1
                self.last_sync_at = time.time()
                self.last_error = None
                self.last_auth_error = None
                return summary
        except (httpx.RequestError, CloudError, ValueError) as exc:
            self.last_error = f"Mode connecté indisponible : {type(exc).__name__}: {exc}"
            return {"ok": False, "error": self.last_error}
