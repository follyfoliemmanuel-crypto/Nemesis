from __future__ import annotations

import json
import os
import re
import threading
import time
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional
from urllib.parse import urlparse

import httpx

from nemesis.ai.providers import (
    AIError,
    DEFAULT_MODELS,
    EXTERNAL_AI_DISCLOSURE,
    EXTERNAL_PROVIDERS,
    PROVIDER_INFO,
    RETIRED_MODELS,
)
from nemesis.core.connectivity import check_internet
from nemesis.core.global_config import (
    DEFAULT_PROVIDERS_GLOBAL,
    GlobalConfigStore,
    default_core_config,
)

GLOBAL_AI_PROVIDERS = ("gemini", "groq", "openai", "ollama")
KEY_PREFIX = "ai.key."
_LOCAL_HOST_RE = re.compile(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", re.IGNORECASE)
_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$")
_MAX_ERRORS = 40
_MAX_DAYS = 90


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_int(value: Any, default: int = 0, minimum: int = 0, maximum: int = 10**9) -> int:
    if isinstance(value, bool):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))


def _sanitize_error(message: Any) -> str:
    text = str(message or "").strip()
    text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+", r"\1[masqué]", text)
    text = re.sub(r"(?i)((?:api[_-]?key|authorization|x-goog-api-key)\s*[=:]\s*)[^\s,;]+", r"\1[masqué]", text)
    text = re.sub(r"\b(?:sk|AIza|gsk_)[A-Za-z0-9_\-]{8,}\b", "[masqué]", text)
    return text[:300] or "Erreur technique."


def _default_metrics() -> Dict[str, Any]:
    return {"version": 1, "days": {}, "providers": {}, "recent_errors": []}


def _validate_external_base_url(url: str) -> str:
    clean = str(url or "").strip().rstrip("/")
    if not clean:
        raise AIError("URL de base requise.")
    parsed = urlparse(clean)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise AIError("L'URL de base distante doit utiliser HTTPS.")
    if parsed.username or parsed.password:
        raise AIError("L'URL de base ne doit pas contenir d'identifiants.")
    if len(clean) > 300:
        raise AIError("URL de base trop longue.")
    return clean


def _validate_ollama_url(url: str) -> str:
    clean = str(url or "").strip().rstrip("/")
    if not clean:
        raise AIError("URL Ollama requise.")
    if not _LOCAL_HOST_RE.match(clean):
        raise AIError("L'URL Ollama doit pointer vers la machine locale (127.0.0.1 ou localhost).")
    if len(clean) > 300:
        raise AIError("URL Ollama trop longue.")
    return clean


def _validate_provider_base_url(provider: str, url: Any) -> str:
    if provider == "ollama":
        return _validate_ollama_url(str(url or ""))
    return _validate_external_base_url(str(url or ""))


def _clean_model(value: Any, fallback: str = "") -> str:
    clean = str(value or "").strip()
    if not clean:
        clean = fallback
    if clean and not _MODEL_RE.match(clean):
        raise AIError("Nom de modèle invalide (120 caractères maximum, sans espace).")
    return clean


_UNAVAILABLE = "Le service d'intelligence artificielle est temporairement indisponible."


def _http_problem(status: int) -> tuple[str, str]:
    """(message pour l'utilisateur, explication pour l'administrateur) d'une erreur HTTP d'un fournisseur."""
    if status in (401, 403):
        return _UNAVAILABLE, "clé API refusée"
    if status == 404:
        return _UNAVAILABLE, "modèle ou adresse introuvable"
    if status == 429:
        return "Le fournisseur d'IA a atteint sa limite d'utilisation. Réessaie plus tard.", "limite du fournisseur atteinte"
    if status >= 500:
        return _UNAVAILABLE, "panne chez le fournisseur"
    return _UNAVAILABLE, "demande refusée"


class AIGateway:
    """Passerelle IA globale du CORE.

    - La configuration des fournisseurs vit dans `core/config.json` (sans clés).
    - Les clés API vivent uniquement dans `core/secrets.json` (DPAPI, clés `ai.key.<provider>`).
    - Les métriques et erreurs techniques expurgées vivent dans `core/ai_metrics.json`.
    - Les profils USER ne reçoivent jamais les clés, URL, quotas détaillés ni modèles.
    """

    def __init__(
        self,
        config_store: GlobalConfigStore,
        secrets: Any,
        metrics_path: Path,
        *,
        network_checker: Callable[[], bool] = check_internet,
        now: Optional[Callable[[], float]] = None,
    ) -> None:
        self._config = config_store
        self._secrets = secrets
        self._metrics_path = Path(metrics_path)
        self._network_checker = network_checker
        self._now = now or time.time
        self._lock = threading.RLock()
        # Une demande à la fois : deux envois simultanés ne peuvent pas dépasser la limite du jour.
        self._quota_gate = threading.Lock()

    # ------------------------------------------------------------------ config interne
    def _default_ai(self) -> Dict[str, Any]:
        return deepcopy(default_core_config()["ai"])

    def _normalize_ai(self, raw: Any) -> Dict[str, Any]:
        base = self._default_ai()
        if not isinstance(raw, dict):
            return base
        default_provider = str(raw.get("default_provider") or "none")
        base["default_provider"] = default_provider if default_provider in ("none",) + GLOBAL_AI_PROVIDERS else "none"
        providers = raw.get("providers") if isinstance(raw.get("providers"), dict) else {}
        for pid in GLOBAL_AI_PROVIDERS:
            default_p = deepcopy(DEFAULT_PROVIDERS_GLOBAL[pid])
            stored = providers.get(pid) if isinstance(providers.get(pid), dict) else {}
            merged = {**default_p, **stored}
            merged["enabled"] = bool(merged.get("enabled", False))
            try:
                model = _clean_model(merged.get("model"), DEFAULT_MODELS[pid])
            except AIError:
                model = DEFAULT_MODELS[pid]
            retired = RETIRED_MODELS.get(pid, {})
            merged["model"] = retired.get(model, model) or DEFAULT_MODELS[pid]
            models_raw = merged.get("models") if isinstance(merged.get("models"), list) else []
            models: List[str] = []
            for item in models_raw:
                try:
                    cleaned = _clean_model(item)
                except AIError:
                    continue
                cleaned = retired.get(cleaned, cleaned)
                if cleaned and cleaned not in models:
                    models.append(cleaned)
            if not models:
                models = list(default_p["models"])
            merged["models"] = models[:50]
            try:
                merged["base_url"] = _validate_provider_base_url(pid, merged.get("base_url"))
            except AIError:
                merged["base_url"] = default_p["base_url"]
            merged["timeout_seconds"] = _safe_int(
                merged.get("timeout_seconds"), default=int(default_p["timeout_seconds"]), minimum=5, maximum=300
            )
            base["providers"][pid] = merged
        quotas = raw.get("quotas") if isinstance(raw.get("quotas"), dict) else {}
        base["quotas"] = {
            "global_daily": _safe_int(quotas.get("global_daily"), 0, 0, 1_000_000),
            "per_profile_daily": _safe_int(quotas.get("per_profile_daily"), 0, 0, 1_000_000),
        }
        return base

    def _load_ai(self) -> Dict[str, Any]:
        cfg = self._config.load()
        return self._normalize_ai(cfg.get("ai"))

    def _write_ai(self, mutator: Callable[[Dict[str, Any]], None]) -> Dict[str, Any]:
        def _mutate(cfg: Dict[str, Any]) -> None:
            ai = self._normalize_ai(cfg.get("ai"))
            mutator(ai)
            cfg["ai"] = ai

        self._config.mutate(_mutate)
        return self._load_ai()

    @staticmethod
    def _key_name(provider: str) -> str:
        return f"{KEY_PREFIX}{provider}"

    def _validate_provider(self, provider: Any) -> str:
        pid = str(provider or "").strip().lower()
        if pid not in GLOBAL_AI_PROVIDERS:
            raise AIError("Fournisseur IA inconnu.")
        return pid

    # ------------------------------------------------------------------ statut ADMIN (aucun secret)
    def admin_status(self) -> Dict[str, Any]:
        ai = self._load_ai()
        providers: List[Dict[str, Any]] = []
        for pid in GLOBAL_AI_PROVIDERS:
            cfg = ai["providers"][pid]
            info = PROVIDER_INFO[pid]
            providers.append(
                {
                    "id": pid,
                    "label": info["label"],
                    "description": info["description"],
                    "external": info["external"],
                    "needs_key": info["needs_key"],
                    "enabled": bool(cfg["enabled"]),
                    "model": cfg["model"],
                    "models": list(cfg["models"]),
                    "default_model": DEFAULT_MODELS[pid],
                    "base_url": cfg["base_url"],
                    "timeout_seconds": cfg["timeout_seconds"],
                    "has_key": bool(self._secrets.get(self._key_name(pid))) if info["needs_key"] else False,
                }
            )
        active = self.active_provider()
        return {
            "default_provider": ai["default_provider"],
            "default_provider_label": PROVIDER_INFO[active["provider"]]["label"],
            "providers": providers,
            "quotas": dict(ai["quotas"]),
            "active": {
                "provider": active["provider"],
                "provider_label": active["provider_label"],
                "external": active["external"],
                "ready": active["ready"],
                "reason": active["reason"],
            },
            "disclosure": EXTERNAL_AI_DISCLOSURE,
        }

    def active_provider(self) -> Dict[str, Any]:
        """Fournisseur par défaut et disponibilité technique (aucun secret retourné)."""
        ai = self._load_ai()
        default = ai["default_provider"]
        if default == "none":
            info = PROVIDER_INFO["none"]
            return {
                "provider": "none",
                "provider_label": "Aucun fournisseur IA",
                "external": False,
                "model": "",
                "configured": False,
                "ready": False,
                "reason": "no_provider",
            }
        cfg = ai["providers"][default]
        info = PROVIDER_INFO[default]
        reason: Optional[str] = None
        if not cfg["enabled"]:
            reason = "disabled"
        elif info["needs_key"] and not self._secrets.get(self._key_name(default)):
            reason = "missing_key"
        elif not cfg["model"]:
            reason = "missing_model"
        return {
            "provider": default,
            "provider_label": info["label"],
            "external": bool(info["external"]),
            "model": cfg["model"],
            "configured": True,
            "ready": reason is None,
            "reason": reason,
        }

    # ------------------------------------------------------------------ mutations ADMIN
    def update_provider(
        self,
        provider: str,
        *,
        enabled: Optional[bool] = None,
        model: Optional[str] = None,
        models: Optional[Iterable[Any]] = None,
        base_url: Optional[str] = None,
        ollama_url: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ) -> Dict[str, Any]:
        pid = self._validate_provider(provider)
        if pid in ("gemini", "groq") and base_url is not None:
            raise AIError("L'URL de base n'est modifiable que pour OpenAI-compatible et Ollama.")
        if ollama_url is not None and pid == "ollama" and base_url is None:
            base_url = ollama_url
        clean_model: Optional[str] = None
        if model is not None:
            clean_model = _clean_model(model, DEFAULT_MODELS[pid])
        clean_models: Optional[List[str]] = None
        if models is not None:
            if not isinstance(models, (list, tuple)):
                raise AIError("Liste de modèles invalide.")
            clean_models = []
            for raw in models:
                cleaned = _clean_model(raw)
                if cleaned and cleaned not in clean_models:
                    clean_models.append(cleaned)
            if not clean_models:
                clean_models = list(DEFAULT_PROVIDERS_GLOBAL[pid]["models"])
            if len(clean_models) > 50:
                raise AIError("50 modèles maximum par fournisseur.")
        clean_base: Optional[str] = None
        if base_url is not None:
            clean_base = _validate_provider_base_url(pid, base_url)
        clean_timeout: Optional[int] = None
        if timeout_seconds is not None:
            if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int):
                raise AIError("Délai invalide (entier entre 5 et 300 secondes).")
            if timeout_seconds < 5 or timeout_seconds > 300:
                raise AIError("Délai invalide (entier entre 5 et 300 secondes).")
            clean_timeout = timeout_seconds

        def _mutate(ai: Dict[str, Any]) -> None:
            cfg = ai["providers"][pid]
            if enabled is not None:
                cfg["enabled"] = bool(enabled)
            if clean_model is not None:
                cfg["model"] = clean_model
            if clean_models is not None:
                cfg["models"] = clean_models
            if clean_base is not None:
                cfg["base_url"] = clean_base
            if clean_timeout is not None:
                cfg["timeout_seconds"] = clean_timeout
            if cfg["model"] not in cfg["models"] and len(cfg["models"]) < 50:
                cfg["models"].append(cfg["model"])
            if enabled is True and ai["default_provider"] == "none":
                ai["default_provider"] = pid

        self._write_ai(_mutate)
        return self.admin_status()

    def set_default_provider(self, provider: str) -> Dict[str, Any]:
        pid = str(provider or "none").strip().lower()
        if pid != "none" and pid not in GLOBAL_AI_PROVIDERS:
            raise AIError("Fournisseur IA inconnu.")
        self._write_ai(lambda ai: ai.__setitem__("default_provider", pid))
        return self.admin_status()

    def set_key(self, provider: str, api_key: str) -> Dict[str, Any]:
        pid = self._validate_provider(provider)
        if pid not in EXTERNAL_PROVIDERS:
            raise AIError("Ollama local ne nécessite pas de clé API.")
        clean = str(api_key or "").strip()
        if not clean:
            raise AIError("Clé API vide.")
        if len(clean) > 4096 or any(ch.isspace() for ch in clean):
            raise AIError("Clé API invalide (sans espace, 4096 caractères maximum).")
        with self._lock:
            self._secrets.set(self._key_name(pid), clean)
        return self.admin_status()

    def delete_key(self, provider: str) -> Dict[str, Any]:
        pid = self._validate_provider(provider)
        if pid not in EXTERNAL_PROVIDERS:
            raise AIError("Ollama local ne possède pas de clé API.")
        with self._lock:
            self._secrets.delete(self._key_name(pid))
        return self.admin_status()

    def set_quotas(self, *, global_daily: Optional[int] = None, per_profile_daily: Optional[int] = None) -> Dict[str, Any]:
        def _clean(value: Any, label: str) -> int:
            if isinstance(value, bool) or not isinstance(value, int):
                raise AIError(f"{label} invalide (entier positif ou 0 pour illimité).")
            if value < 0 or value > 1_000_000:
                raise AIError(f"{label} invalide (0 à 1 000 000).")
            return value

        clean_global = _clean(global_daily, "Quota global") if global_daily is not None else None
        clean_profile = _clean(per_profile_daily, "Quota par profil") if per_profile_daily is not None else None

        def _mutate(ai: Dict[str, Any]) -> None:
            if clean_global is not None:
                ai["quotas"]["global_daily"] = clean_global
            if clean_profile is not None:
                ai["quotas"]["per_profile_daily"] = clean_profile

        self._write_ai(_mutate)
        return self.admin_status()

    # ------------------------------------------------------------------ métriques / quotas
    def _load_metrics(self) -> Dict[str, Any]:
        base = _default_metrics()
        if not self._metrics_path.is_file():
            return base
        try:
            raw = json.loads(self._metrics_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return base
            base["days"] = raw.get("days") if isinstance(raw.get("days"), dict) else {}
            base["providers"] = raw.get("providers") if isinstance(raw.get("providers"), dict) else {}
            base["recent_errors"] = raw.get("recent_errors") if isinstance(raw.get("recent_errors"), list) else []
            return base
        except (OSError, ValueError):
            return base

    def _save_metrics(self, metrics: Dict[str, Any]) -> None:
        self._metrics_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._metrics_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self._metrics_path)

    def quota_status(self, profile_id: str) -> Dict[str, Any]:
        """Contrôle les quotas quotidiens côté Python, avant tout appel fournisseur."""
        quotas = self._load_ai()["quotas"]
        global_limit = int(quotas.get("global_daily") or 0)
        profile_limit = int(quotas.get("per_profile_daily") or 0)
        if global_limit <= 0 and profile_limit <= 0:
            return {"allowed": True, "reason": None, "message": ""}
        with self._lock:
            metrics = self._load_metrics()
            today = metrics["days"].get(date.today().isoformat()) or {}
            total = _safe_int(today.get("total"), 0)
            by_profile = today.get("by_profile") if isinstance(today.get("by_profile"), dict) else {}
            used_profile = _safe_int(by_profile.get(str(profile_id)), 0)
        message = "La limite quotidienne d'utilisation de l'IA est atteinte. Réessaie demain."
        if global_limit > 0 and total >= global_limit:
            return {"allowed": False, "reason": "quota_global", "message": message}
        if profile_limit > 0 and used_profile >= profile_limit:
            return {"allowed": False, "reason": "quota_profile", "message": message}
        return {"allowed": True, "reason": None, "message": ""}

    def record_request(
        self,
        profile_id: str,
        provider: str,
        *,
        ok: bool,
        latency_ms: int,
        code: Optional[str] = None,
        message: Optional[str] = None,
        http_status: Optional[int] = None,
    ) -> None:
        now = datetime.now(timezone.utc)
        today = date.today().isoformat()  # Même jour que le contrôle des limites (heure du PC).
        latency = max(0, int(latency_ms))
        pid = provider if provider in GLOBAL_AI_PROVIDERS else str(provider or "unknown")[:32]
        profile = str(profile_id or "local")[:64]
        with self._lock:
            metrics = self._load_metrics()
            day = metrics["days"].get(today)
            if not isinstance(day, dict):
                day = {}
            day.setdefault("total", 0)
            day.setdefault("errors", 0)
            day.setdefault("by_provider", {})
            day.setdefault("by_profile", {})
            day["total"] = _safe_int(day.get("total"), 0) + 1
            day["by_provider"][pid] = _safe_int(day["by_provider"].get(pid), 0) + 1
            day["by_profile"][profile] = _safe_int(day["by_profile"].get(profile), 0) + 1
            if not ok:
                day["errors"] = _safe_int(day.get("errors"), 0) + 1
            metrics["days"][today] = day

            stat = metrics["providers"].get(pid)
            if not isinstance(stat, dict):
                stat = {}
            stat["requests"] = _safe_int(stat.get("requests"), 0) + 1
            stat["success"] = _safe_int(stat.get("success"), 0) + (1 if ok else 0)
            stat["errors"] = _safe_int(stat.get("errors"), 0) + (0 if ok else 1)
            stat["total_latency_ms"] = _safe_int(stat.get("total_latency_ms"), 0) + latency
            stat["avg_latency_ms"] = int(stat["total_latency_ms"] / max(1, stat["requests"]))
            stat["last_request_at"] = now.isoformat()
            stat["last_latency_ms"] = latency
            if not ok:
                clean_message = _sanitize_error(message or "Erreur technique.")
                stat["last_error"] = clean_message
                stat["last_error_at"] = now.isoformat()
                stat["last_error_code"] = str(code or "error")[:64]
                event: Dict[str, Any] = {
                    "at": now.isoformat(),
                    "provider": pid,
                    "profile": profile,
                    "code": str(code or "error")[:64],
                    "message": clean_message,
                }
                if http_status is not None:
                    event["http_status"] = int(http_status)
                recent = metrics["recent_errors"]
                if not isinstance(recent, list):
                    recent = []
                recent.insert(0, event)
                metrics["recent_errors"] = recent[:_MAX_ERRORS]
            metrics["providers"][pid] = stat

            days = metrics["days"]
            if len(days) > _MAX_DAYS:
                for old in sorted(days.keys())[: len(days) - _MAX_DAYS]:
                    days.pop(old, None)
            self._save_metrics(metrics)

    def metrics_summary(self, *, errors_limit: int = 30) -> Dict[str, Any]:
        with self._lock:
            metrics = self._load_metrics()
        today = metrics["days"].get(date.today().isoformat()) or {}
        limit = max(1, min(int(errors_limit), _MAX_ERRORS))
        recent_days = sorted(metrics["days"].keys())[-30:]
        return {
            "generated_at": _now_iso(),
            "today": {
                "total": _safe_int(today.get("total"), 0),
                "errors": _safe_int(today.get("errors"), 0),
                "by_provider": dict(today.get("by_provider") or {}),
                "by_profile": dict(today.get("by_profile") or {}),
            },
            "providers": deepcopy(metrics["providers"]),
            "recent_errors": deepcopy(metrics["recent_errors"][:limit]),
            "days": {day: deepcopy(metrics["days"][day]) for day in recent_days},
        }

    def reset_metrics(self) -> Dict[str, Any]:
        with self._lock:
            self._save_metrics(_default_metrics())
        return self.metrics_summary()

    # ------------------------------------------------------------------ appels fournisseurs
    def _raise_ai(self, message: str, *, code: str, detail: Optional[str] = None, http_status: Optional[int] = None) -> None:
        exc = AIError(message)
        exc.code = code  # type: ignore[attr-defined]
        exc.detail = detail or message  # type: ignore[attr-defined]
        exc.http_status = http_status  # type: ignore[attr-defined]
        raise exc

    def _provider_runtime(self, provider: str) -> Dict[str, Any]:
        ai = self._load_ai()
        cfg = ai["providers"][provider]
        return {"cfg": cfg, "ai": ai, "info": PROVIDER_INFO[provider]}

    def _complete_provider(self, provider: str, messages: List[Dict[str, str]]) -> str:
        pid = self._validate_provider(provider)
        rt = self._provider_runtime(pid)
        cfg = rt["cfg"]
        info = rt["info"]
        if not cfg["enabled"]:
            self._raise_ai(
                "Le service d'intelligence artificielle est temporairement indisponible.",
                code="provider_disabled",
                detail=f"Fournisseur {pid} désactivé.",
            )
        model = cfg["model"] or DEFAULT_MODELS[pid]
        key = ""
        if info["needs_key"]:
            key = self._secrets.get(self._key_name(pid)) or ""
            if not key:
                self._raise_ai(
                    "Le service d'intelligence artificielle est temporairement indisponible.",
                    code="missing_key",
                    detail="Clé API absente du coffre global.",
                )
        timeout = float(max(5, min(300, int(cfg.get("timeout_seconds") or 90))))
        base = cfg["base_url"].rstrip("/")
        try:
            with httpx.Client(timeout=httpx.Timeout(timeout, connect=min(8.0, timeout))) as client:
                if pid == "ollama":
                    res = client.post(
                        f"{base}/api/chat",
                        json={"model": model, "messages": messages, "stream": False},
                    )
                    if not res.is_success:
                        message, why = _http_problem(res.status_code)
                        self._raise_ai(
                            message,
                            code="http_error",
                            detail=f"Ollama a renvoyé une erreur HTTP {res.status_code} ({why}).",
                            http_status=res.status_code,
                        )
                    data = res.json()
                    content = (data.get("message") or {}).get("content", "")
                    if not content:
                        self._raise_ai(
                            "Le service d'intelligence artificielle est temporairement indisponible.",
                            code="empty_response",
                            detail="Réponse vide d'Ollama.",
                        )
                    return str(content)

                if pid == "gemini":
                    system = "\n".join(m["content"] for m in messages if m["role"] == "system")
                    contents = [
                        {
                            "role": "model" if m["role"] == "assistant" else "user",
                            "parts": [{"text": m["content"]}],
                        }
                        for m in messages
                        if m["role"] in ("user", "assistant")
                    ]
                    body: Dict[str, Any] = {"contents": contents}
                    if system:
                        body["systemInstruction"] = {"parts": [{"text": system}]}
                    res = client.post(
                        f"{base}/models/{model}:generateContent",
                        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                        json=body,
                    )
                    if not res.is_success:
                        message, why = _http_problem(res.status_code)
                        self._raise_ai(
                            message,
                            code="http_error",
                            detail=f"Gemini a renvoyé une erreur HTTP {res.status_code} ({why}).",
                            http_status=res.status_code,
                        )
                    data = res.json()
                    candidates = data.get("candidates") or []
                    parts = ((candidates[0].get("content") or {}).get("parts") if candidates else None) or []
                    content = "".join(str(p.get("text", "")) for p in parts)
                    if not content:
                        self._raise_ai(
                            "Le service d'intelligence artificielle est temporairement indisponible.",
                            code="empty_response",
                            detail="Réponse vide de Gemini.",
                        )
                    return content

                res = client.post(
                    f"{base}/chat/completions",
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    # Pas de « temperature » : les modèles récents refusent toute valeur choisie.
                    json={"model": model, "messages": messages},
                )
                if not res.is_success:
                    message, why = _http_problem(res.status_code)
                    self._raise_ai(
                        message,
                        code="http_error",
                        detail=f"{PROVIDER_INFO[pid]['label']} a renvoyé une erreur HTTP {res.status_code} ({why}).",
                        http_status=res.status_code,
                    )
                data = res.json()
                choices = data.get("choices") or []
                content = ((choices[0].get("message") or {}).get("content") if choices else "")
                if not content:
                    self._raise_ai(
                        "Le service d'intelligence artificielle est temporairement indisponible.",
                        code="empty_response",
                        detail="Réponse vide du fournisseur.",
                    )
                return str(content)
        except AIError:
            raise
        except httpx.RequestError as exc:
            self._raise_ai(
                "Le service d'intelligence artificielle est temporairement injoignable.",
                code="network_error",
                detail=f"Fournisseur injoignable ({type(exc).__name__}).",
            )
        except ValueError as exc:
            self._raise_ai(
                "Le service d'intelligence artificielle est temporairement indisponible.",
                code="invalid_response",
                detail="Réponse invalide du fournisseur IA.",
            )
        except Exception as exc:  # pragma: no cover - garde-fou
            self._raise_ai(
                "Le service d'intelligence artificielle est temporairement indisponible.",
                code="internal_error",
                detail=f"Erreur interne ({type(exc).__name__}).",
            )
        raise AIError("Le service d'intelligence artificielle est temporairement indisponible.")

    def invoke(
        self,
        provider: str,
        messages: List[Dict[str, str]],
        *,
        profile_id: str,
    ) -> str:
        """Appel utilisateur avec contrôle de quota AVANT tout appel réseau + métriques expurgées."""
        with self._quota_gate:
            return self._invoke(provider, messages, profile_id=profile_id)

    def _invoke(self, provider: str, messages: List[Dict[str, str]], *, profile_id: str) -> str:
        quota = self.quota_status(profile_id)
        if not quota["allowed"]:
            exc = AIError(quota["message"])
            exc.code = quota["reason"]  # type: ignore[attr-defined]
            exc.detail = quota["message"]  # type: ignore[attr-defined]
            exc.http_status = None  # type: ignore[attr-defined]
            raise exc
        started = time.perf_counter()
        try:
            content = self._complete_provider(provider, messages)
        except AIError as exc:
            latency = int((time.perf_counter() - started) * 1000)
            self.record_request(
                profile_id,
                provider,
                ok=False,
                latency_ms=latency,
                code=getattr(exc, "code", "error"),
                message=getattr(exc, "detail", None) or str(exc),
                http_status=getattr(exc, "http_status", None),
            )
            raise
        except Exception as exc:  # pragma: no cover - garde-fou
            latency = int((time.perf_counter() - started) * 1000)
            self.record_request(
                profile_id,
                provider,
                ok=False,
                latency_ms=latency,
                code="internal_error",
                message=f"Erreur interne ({type(exc).__name__}).",
            )
            safe = AIError("Le service d'intelligence artificielle est temporairement indisponible.")
            safe.code = "internal_error"  # type: ignore[attr-defined]
            raise safe from exc
        latency = int((time.perf_counter() - started) * 1000)
        self.record_request(profile_id, provider, ok=True, latency_ms=latency)
        return content

    def probe(self, provider: Optional[str] = None, *, network_online: Optional[bool] = None) -> Dict[str, Any]:
        """Test de connexion ADMIN (clé/URL/joignabilité), sans jamais renvoyer de secret."""
        if provider is None:
            provider = self.active_provider()["provider"]
        pid = str(provider or "none").strip().lower()
        if pid == "none":
            return {"ok": True, "message": "Aucun fournisseur par défaut : aucun service à contacter."}
        if pid not in GLOBAL_AI_PROVIDERS:
            return {"ok": False, "message": "Fournisseur IA inconnu."}
        cfg = self._load_ai()["providers"][pid]
        info = PROVIDER_INFO[pid]
        base = cfg["base_url"].rstrip("/")
        timeout = float(max(5, min(300, int(cfg.get("timeout_seconds") or 90))))
        try:
            if pid == "ollama":
                with httpx.Client(timeout=httpx.Timeout(min(timeout, 10.0), connect=3.0)) as client:
                    res = client.get(f"{base}/api/tags")
                if not res.is_success:
                    return {"ok": False, "message": f"Ollama a répondu HTTP {res.status_code}."}
                data = res.json()
                models = [m.get("name") for m in (data.get("models") or []) if isinstance(m, dict) and m.get("name")]
                installed = {str(m) for m in models} | {str(m).removesuffix(":latest") for m in models}
                if cfg["model"] not in installed:
                    return {
                        "ok": False,
                        "message": f"Ollama répond, mais le modèle « {cfg['model']} » n'est pas installé.",
                        "models": [str(m) for m in models[:50]],
                    }
                return {
                    "ok": True,
                    "message": f"Ollama joignable ({len(models)} modèle(s) local(aux)).",
                    "models": [str(m) for m in models[:50]],
                }

            key = self._secrets.get(self._key_name(pid))
            if not key:
                return {"ok": False, "message": "Aucune clé API enregistrée pour ce fournisseur."}
            if network_online is None:
                try:
                    network_online = bool(self._network_checker())
                except Exception:
                    network_online = False
            if not network_online:
                return {"ok": False, "message": "Hors ligne : impossible de tester le fournisseur distant."}
            headers: Dict[str, str] = {}
            if pid == "gemini":
                headers["x-goog-api-key"] = key
            else:
                headers["Authorization"] = f"Bearer {key}"
            with httpx.Client(timeout=httpx.Timeout(min(timeout, 15.0), connect=5.0)) as client:
                res = client.get(
                    f"{base}/models",
                    headers=headers,
                    # Google ne donne que 50 modèles par page si on ne demande rien.
                    params={"pageSize": 1000} if pid == "gemini" else None,
                )
            if res.status_code in (401, 403):
                return {"ok": False, "message": "Clé API refusée par le fournisseur."}
            if not res.is_success:
                return {
                    "ok": False,
                    "message": f"Le fournisseur a répondu HTTP {res.status_code} ({_http_problem(res.status_code)[1]}).",
                }
            result: Dict[str, Any] = {"ok": True, "message": "Connexion au fournisseur vérifiée avec succès."}
            try:
                data = res.json()
                models: List[str] = []
                if pid == "gemini" and isinstance(data.get("models"), list):
                    for item in data["models"]:
                        name = str((item or {}).get("name") or "").removeprefix("models/")
                        if name:
                            models.append(name)
                elif isinstance(data.get("data"), list):
                    for item in data["data"]:
                        name = str((item or {}).get("id") or "")
                        if name:
                            models.append(name)
                if models:
                    result["models"] = models[:50]
                    if cfg["model"] not in models:
                        result["ok"] = False
                        result["message"] = f"La clé fonctionne, mais le modèle « {cfg['model']} » n'est pas dans la liste du fournisseur."
            except (ValueError, AttributeError):
                return {"ok": False, "message": "Réponse invalide du fournisseur IA : vérifie l'adresse du service."}
            return result
        except httpx.RequestError as exc:
            return {"ok": False, "message": f"Fournisseur injoignable ({type(exc).__name__})."}
        except (ValueError, AttributeError):
            return {"ok": False, "message": "Réponse invalide du fournisseur IA."}
