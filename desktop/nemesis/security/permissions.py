from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from nemesis.core.db import LocalDatabase
from nemesis.security.safety import is_safe_path

MODES = ("allowed", "confirm", "denied")
_MODE_RANK = {"allowed": 0, "confirm": 1, "denied": 2}
LOCKED_CAPABILITIES = ("files.delete", "programs.execute")
# Ces permissions s'appliquent sans moment où poser une question : autorisé ou refusé, rien entre les deux.
ON_OFF_CAPABILITIES = ("files.watch", "system.settings", "system.autostart")

CAPABILITIES: Dict[str, Dict[str, Any]] = {
    "files.read": {
        "label": "Lecture des dossiers",
        "description": "Lire et analyser le contenu des dossiers autorisés.",
        "default": "allowed",
    },
    "files.watch": {
        "label": "Surveillance des fichiers",
        "description": "Détecter les nouveaux fichiers dans les dossiers surveillés.",
        "default": "allowed",
    },
    "files.organize": {
        "label": "Organisation des fichiers",
        "description": "Classer les fichiers selon les catégories et règles définies.",
        "default": "allowed",
    },
    "files.move": {
        "label": "Déplacement des fichiers",
        "description": "Déplacer un fichier vers un dossier de destination (réversible).",
        "default": "confirm",
    },
    "files.rename": {
        "label": "Renommage des fichiers",
        "description": "Nettoyer ou modifier le nom d'un fichier.",
        "default": "confirm",
    },
    "files.delete": {
        "label": "Suppression des fichiers",
        "description": "Supprimer définitivement un fichier. NEMESIS ne sait pas le faire : toujours refusé.",
        "default": "denied",
    },
    "network.access": {
        "label": "Accès réseau",
        "description": "Autoriser les connexions sortantes (Cloud, IA distante).",
        "default": "denied",
    },
    "updates.check": {
        "label": "Mises à jour de NEMESIS",
        "description": "Demander à GitHub s'il existe une nouvelle version et te prévenir. Aucune donnée personnelle n'est envoyée.",
        "default": "allowed",
    },
    "ai.external": {
        "label": "Services IA externes",
        "description": "Envoyer explicitement une demande à un fournisseur IA distant.",
        "default": "denied",
    },
    "system.settings": {
        "label": "Modification des paramètres",
        "description": "Modifier les réglages de NEMESIS : dossiers, tri, apparence, notifications.",
        "default": "allowed",
    },
    "system.autostart": {
        "label": "Démarrage automatique Windows",
        "description": "Configurer le lancement de NEMESIS à l'ouverture de session.",
        "default": "allowed",
    },
    "programs.execute": {
        "label": "Exécution de programmes",
        "description": "Lancer des programmes externes ou des commandes. NEMESIS ne sait pas le faire : toujours refusé.",
        "default": "denied",
    },
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class PermissionManager:
    """Gestionnaire de permissions local : allowed / confirm / denied + historique."""

    def __init__(
        self,
        db: LocalDatabase,
        config: Dict[str, Any],
        ceilings_provider: Optional[Callable[[], Dict[str, str]]] = None,
    ) -> None:
        self.db = db
        self.config = config
        # Plafonds globaux (multi-utilisateurs) : optionnels. Sans fournisseur, comportement v1.0 inchangé.
        self.ceilings_provider = ceilings_provider
        self.ensure_defaults()

    def _ceiling(self, capability: str) -> Optional[str]:
        """Plafond global de la capacité. En cas d'erreur ou de valeur invalide : fail-closed ('denied')."""
        if self.ceilings_provider is None:
            return None
        try:
            ceilings = self.ceilings_provider()
        except Exception:
            return "denied"
        if not isinstance(ceilings, dict):
            return "denied"
        if capability not in ceilings:
            return None
        value = ceilings.get(capability)
        if value not in MODES:
            return "denied"
        return value

    def ensure_defaults(self) -> None:
        for cap, meta in CAPABILITIES.items():
            row = self.db.query_one("SELECT capability FROM permissions WHERE capability = ?", (cap,))
            if row is None:
                self.db.execute(
                    "INSERT INTO permissions (capability, mode, scopes_json, updated_at) VALUES (?, ?, ?, ?)",
                    (cap, meta["default"], "[]", _now_iso()),
                )

    def _row(self, cap: str) -> Dict[str, Any]:
        row = self.db.query_one("SELECT * FROM permissions WHERE capability = ?", (cap,))
        if row is None:
            return {"capability": cap, "mode": "denied", "scopes": [], "updated_at": None}
        try:
            row["scopes"] = json.loads(row.get("scopes_json") or "[]")
        except ValueError:
            row["scopes"] = []
        row.pop("scopes_json", None)
        return row

    def list_all(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for cap, meta in CAPABILITIES.items():
            row = self._row(cap)
            ceiling = "denied" if cap in LOCKED_CAPABILITIES else self._ceiling(cap)
            local = row["mode"] if row["mode"] in MODES else "denied"
            row.update(
                {
                    "label": meta["label"],
                    "description": meta["description"],
                    "default": meta["default"],
                    "implemented": cap not in ("files.delete", "programs.execute"),
                    "ceiling": ceiling,
                    "on_off": cap in ON_OFF_CAPABILITIES,
                    "effective_mode": max((local, ceiling or local), key=_MODE_RANK.__getitem__),
                }
            )
            out.append(row)
        return out

    @staticmethod
    def label(capability: str) -> str:
        return CAPABILITIES.get(capability, {}).get("label", capability)

    def get(self, capability: str) -> Dict[str, Any]:
        return self._row(capability)

    def set(self, capability: str, mode: str, scopes: Optional[List[str]] = None) -> Dict[str, Any]:
        if capability not in CAPABILITIES:
            raise ValueError(f"Permission inconnue : {capability}")
        if mode not in MODES:
            raise ValueError(f"Niveau de permission invalide : {mode}")
        if capability in LOCKED_CAPABILITIES and mode != "denied":
            raise ValueError(
                f"La permission '{capability}' reste interdite pour raisons de sécurité."
            )
        if capability in ON_OFF_CAPABILITIES and mode == "confirm":
            raise ValueError(f"« {self.label(capability)} » : choisis Autoriser ou Refuser.")
        ceiling = self._ceiling(capability)
        if ceiling is not None and _MODE_RANK[mode] < _MODE_RANK[ceiling]:
            raise ValueError(
                f"La permission '{capability}' ne peut pas dépasser le plafond global ({ceiling})."
            )
        if scopes is None:  # Non précisé : les dossiers déjà autorisés restent en place.
            scopes = self._row(capability).get("scopes") or []
        clean_scopes: List[str] = []
        for raw in scopes:
            try:
                clean_scopes.append(str(Path(str(raw)).expanduser().resolve()))
            except (OSError, RuntimeError):
                continue
        self.db.execute(
            """
            INSERT INTO permissions (capability, mode, scopes_json, updated_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(capability) DO UPDATE SET mode = excluded.mode,
                scopes_json = excluded.scopes_json, updated_at = excluded.updated_at
            """,
            (capability, mode, json.dumps(clean_scopes, ensure_ascii=False), _now_iso()),
        )
        self.record(capability, "permission_changed", "updated", {"mode": mode, "scopes": clean_scopes})
        return self._row(capability)

    def check(
        self,
        capability: str,
        target_path: Optional[Path] = None,
        allowed_roots: Optional[List[Path]] = None,
        override: Optional[str] = None,
    ) -> str:
        """Retourne 'allowed', 'confirm' ou 'denied'. Le mode le plus restrictif gagne."""
        row = self._row(capability)
        mode = row["mode"]
        ceiling = self._ceiling(capability)
        if capability not in CAPABILITIES or capability in LOCKED_CAPABILITIES or mode == "denied" or ceiling == "denied":
            return "denied"
        if override == "deny":
            return "denied"
        result = mode
        if target_path is not None:
            roots = list(allowed_roots or [])
            for scope in row.get("scopes", []):
                roots.append(Path(scope))
            if roots and not is_safe_path(Path(target_path), roots):
                return "denied"
        if mode == "confirm" and override == "auto":
            result = "allowed"
        if ceiling is not None and _MODE_RANK[ceiling] > _MODE_RANK[result]:
            result = ceiling
        return result

    def record(self, capability: str, action: str, outcome: str, details: Optional[Dict[str, Any]] = None) -> None:
        self.db.execute(
            "INSERT INTO permission_events (capability, action, outcome, details_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (
                capability,
                action,
                outcome,
                json.dumps(details or {}, ensure_ascii=False),
                _now_iso(),
            ),
        )

    def history(self, limit: int = 100) -> List[Dict[str, Any]]:
        rows = self.db.query("SELECT * FROM permission_events ORDER BY id DESC LIMIT ?", (limit,))
        for row in rows:
            try:
                row["details"] = json.loads(row.pop("details_json") or "{}")
            except ValueError:
                row["details"] = {}
            cap = CAPABILITIES.get(row["capability"], {})
            row["label"] = cap.get("label", row["capability"])
        return rows

    # ------------------------------------------------------------- confirmations
    def request_confirmation(
        self,
        kind: str,
        capability: str,
        title: str,
        description: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        conf_id = f"conf-{uuid.uuid4().hex[:12]}"
        self.db.execute(
            """
            INSERT INTO pending_confirmations
            (id, kind, capability, title, description, payload_json, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (
                conf_id,
                kind,
                capability,
                title,
                description,
                json.dumps(payload, ensure_ascii=False),
                _now_iso(),
            ),
        )
        self.record(capability, "confirmation_requested", "pending", {"id": conf_id, "kind": kind})
        return self.get_pending(conf_id) or {}

    def list_pending(self, only_pending: bool = True) -> List[Dict[str, Any]]:
        if only_pending:
            rows = self.db.query(
                "SELECT * FROM pending_confirmations WHERE status = 'pending' ORDER BY created_at DESC LIMIT 50"
            )
        else:
            rows = self.db.query("SELECT * FROM pending_confirmations ORDER BY created_at DESC LIMIT 50")
        for row in rows:
            try:
                row["payload"] = json.loads(row.pop("payload_json") or "{}")
            except ValueError:
                row["payload"] = {}
        return rows

    def get_pending(self, conf_id: str) -> Optional[Dict[str, Any]]:
        row = self.db.query_one("SELECT * FROM pending_confirmations WHERE id = ?", (conf_id,))
        if not row:
            return None
        try:
            row["payload"] = json.loads(row.pop("payload_json") or "{}")
        except ValueError:
            row["payload"] = {}
        return row

    def resolve(self, conf_id: str, approve: bool) -> Optional[Dict[str, Any]]:
        row = self.get_pending(conf_id)
        if not row:
            return None
        if row["status"] != "pending":
            raise ValueError("Cette confirmation a déjà été traitée.")
        status = "approved" if approve else "denied"
        changed = self.db.execute(
            "UPDATE pending_confirmations SET status = ?, resolved_at = ? WHERE id = ? AND status = 'pending'",
            (status, _now_iso(), conf_id),
        )
        if not changed:  # Deux clics en même temps : un seul compte.
            raise ValueError("Cette confirmation a déjà été traitée.")
        self.record(row["capability"], "confirmation_resolved", status, {"id": conf_id, "kind": row["kind"]})
        row["status"] = status
        return row
