from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional

import httpx

from nemesis.core.db import LocalDatabase
from nemesis.core.connectivity import NetworkMonitor
from nemesis.security.permissions import PermissionManager

PROVIDERS = ("none", "ollama", "gemini", "groq", "openai")
EXTERNAL_PROVIDERS = ("gemini", "groq", "openai")
DEFAULT_MODELS = {
    "none": "",
    "ollama": "llama3.2",
    "gemini": "gemini-3.5-flash-lite",
    "groq": "openai/gpt-oss-120b",
    "openai": "gpt-6-luna",
}
# Anciens modèles par défaut, arrêtés par Groq le 16 août 2026, et le remplaçant qu'il indique.
RETIRED_MODELS = {
    "groq": {
        "llama-3.3-70b-versatile": "openai/gpt-oss-120b",
        "llama-3.1-8b-instant": "openai/gpt-oss-20b",
    },
}

PROVIDER_INFO = {
    "none": {
        "label": "Aucune IA (mode local)",
        "description": "Aucune donnée n'est envoyée. Toutes les automatisations restent disponibles.",
        "external": False,
        "needs_key": False,
    },
    "ollama": {
        "label": "Ollama (modèle local)",
        "description": "Le modèle tourne sur ton PC via 127.0.0.1. Aucune donnée ne quitte la machine.",
        "external": False,
        "needs_key": False,
    },
    "gemini": {
        "label": "Google Gemini (distant)",
        "description": "Seuls les messages que tu saisis explicitement sont envoyés à Google. Jamais tes fichiers automatiquement.",
        "external": True,
        "needs_key": True,
    },
    "groq": {
        "label": "Groq (distant)",
        "description": "Seuls les messages que tu saisis explicitement sont envoyés à Groq. Jamais tes fichiers automatiquement.",
        "external": True,
        "needs_key": True,
    },
    "openai": {
        "label": "Compatible OpenAI (distant)",
        "description": "Seuls les messages que tu saisis explicitement sont envoyés au fournisseur configuré.",
        "external": True,
        "needs_key": True,
    },
}

EXTERNAL_AI_DISCLOSURE = (
    "En activant un fournisseur IA distant, le texte de tes messages (et l'historique de conversation "
    "si tu l'envoies) est transmis au fournisseur choisi. NEMESIS n'envoie jamais tes fichiers "
    "automatiquement. Tu peux désactiver l'IA distante à tout moment."
)

RULE_SYSTEM_PROMPT = """Tu es un générateur de règles pour NEMESIS, assistant Windows local.
Réponds UNIQUEMENT par un objet JSON valide, sans texte autour, au format :
{
  "name": "nom court",
  "description": "description",
  "trigger_type": "folder.watch" | "schedule.cron" | "manual",
  "trigger": {"events": ["created","moved"]} ou {"cron":"* * * * *","timezone":"Europe/Paris"},
  "conditions": {"extensions":[".pdf"], "name_contains":"", "name_regex":"", "min_size_bytes":0, "max_size_bytes":0, "older_than_minutes":0, "only_duplicates":false},
  "action_type": "organize" | "move" | "rename" | "process_pdf" | "process_excel" | "scan_folder" | "notify" | "undo_last",
  "action": { ... },
  "policy": "inherit" | "auto"
}
Actions possibles :
- organize: {"clean_names":true,"detect_duplicates":true,"isolate_duplicates":true,"destination_folder":"optionnel"}
- move: {"destination_folder":"chemin requis"}
- rename: {"clean_names":true,"pattern":"optionnel {name} {ext} {date}"}
- process_pdf: {"max_pages":10}
- process_excel: {"sample_rows":5}
- scan_folder: {}
- notify: {"message":"texte"}
- undo_last: {}
N'invente pas d'action de suppression ni d'exécution de programme. Ne mets aucun commentaire dans le JSON."""


class AIError(RuntimeError):
    pass


def extract_json_object(text: str) -> Dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(raw[start : end + 1])
            if isinstance(data, dict):
                return data
        except ValueError:
            pass
    raise AIError("La réponse du modèle n'est pas un objet JSON exploitable.")


class AIManager:
    """Fournisseurs IA modulaires. Aucun fournisseur distant n'est actif par défaut."""

    def __init__(
        self,
        db: LocalDatabase,
        config: Dict[str, Any],
        secrets,
        permissions: PermissionManager,
        network: NetworkMonitor,
        save_config_cb: Callable[[], None],
        *,
        gateway: Optional[Any] = None,
        profile_id: str = "local",
    ) -> None:
        self.db = db
        self.config = config
        self.secrets = secrets
        self.permissions = permissions
        self.network = network
        self._save = save_config_cb
        # Passerelle IA globale du CORE (NEMESIS 1.1). Sans passerelle, comportement autonome v1.0.
        self.gateway = gateway
        self.profile_id = str(profile_id or "local")

    @property
    def uses_gateway(self) -> bool:
        return self.gateway is not None

    # ------------------------------------------------------------------ config
    @property
    def ai_config(self) -> Dict[str, Any]:
        cfg = self.config.setdefault("ai", {})
        cfg.setdefault("provider", "none")
        cfg.setdefault("model", "")
        cfg.setdefault("ollama_url", "http://127.0.0.1:11434")
        cfg.setdefault("consent_acknowledged", False)
        cfg.setdefault("memory_enabled", False)
        return cfg

    def _provider(self) -> str:
        if self.gateway is not None:
            active = self.gateway.active_provider()
            return str(active["provider"]) if active.get("configured") else "none"
        p = str(self.ai_config.get("provider", "none"))
        return p if p in PROVIDERS else "none"

    def _key_name(self, provider: str) -> str:
        return f"ai.{provider}"

    def has_key(self, provider: Optional[str] = None) -> bool:
        if self.gateway is not None:
            # Ne jamais interroger le coffre global depuis le pont USER.
            return False
        p = provider or self._provider()
        return bool(self.secrets.get(self._key_name(p)))

    def _gateway_unavailable_message(self, reason: str) -> str:
        if reason == "no_provider":
            return (
                "Aucun fournisseur d'intelligence artificielle n'est configuré. "
                "Contacte l'administrateur de cette installation."
            )
        return (
            "Le service d'intelligence artificielle n'est pas disponible pour le moment. "
            "Contacte l'administrateur de cette installation."
        )

    def _gateway_status(self) -> Dict[str, Any]:
        active = self.gateway.active_provider()
        cfg = self.ai_config
        consent = bool(cfg.get("consent_acknowledged", False))
        memory_enabled = bool(cfg.get("memory_enabled", False))
        configured = bool(active.get("configured"))
        provider = str(active["provider"]) if configured else "none"
        info = PROVIDER_INFO.get(provider, PROVIDER_INFO["none"])
        external = bool(active.get("external", False)) if configured else False
        available = bool(active.get("ready"))
        reason: Optional[str] = None
        message = ""
        if not configured:
            available = False
            reason = "no_provider"
            message = self._gateway_unavailable_message(reason)
        elif not available:
            available = False
            reason = "unavailable"
            message = self._gateway_unavailable_message(reason)

        ext_mode = self.permissions.check("ai.external") if external else "allowed"
        if available and external:
            net_mode = self.permissions.check("network.access")
            if ext_mode == "denied" or net_mode == "denied":
                available = False
                reason = "permission_denied"
                message = (
                    "Autorise « Services IA externes » et « Accès réseau » dans la page Autorisations "
                    "pour utiliser l'IA distante."
                )
        if available and external and not self.network.status().get("online"):
            available = False
            reason = "offline"
            message = "Hors ligne : l'IA distante est indisponible. Le mode local reste entièrement fonctionnel."
        if available:
            quota = self.gateway.quota_status(self.profile_id)
            if not quota.get("allowed"):
                available = False
                reason = "quota_exceeded"
                message = str(quota.get("message") or "Limite d'utilisation de l'IA atteinte.")

        if external:
            disclosure = (
                f"En utilisant l'intelligence artificielle, le texte de tes messages est transmis à "
                f"{info['label']}. NEMESIS n'envoie jamais tes fichiers automatiquement."
            )
        else:
            disclosure = (
                "Le modèle d'intelligence artificielle fonctionne localement sur ce PC : "
                "aucune donnée ne quitte la machine."
            )
        public: Dict[str, Any] = {
            "provider": provider,
            "provider_label": info["label"] if configured else "Aucun fournisseur IA",
            "available": available,
            "reason": reason,
            "message": message,
            "external": external,
            "consent_acknowledged": consent,
            "needs_consent": bool(configured and external and not consent),
            "memory_enabled": memory_enabled,
            "disclosure": disclosure,
            "permission_mode": ext_mode,
            "network": {
                "online": bool(self.network.status().get("online")),
                "mode": "connected" if self.network.status().get("online") else "local",
            },
            "history": [
                {
                    "role": item.get("role"),
                    "content": item.get("content"),
                    "created_at": item.get("created_at"),
                }
                for item in (self.db.list_ai_messages(50) if memory_enabled else [])
                if item.get("role") in ("user", "assistant")
            ],
        }
        return public

    def status(self) -> Dict[str, Any]:
        if self.gateway is not None:
            return self._gateway_status()
        provider = self._provider()
        cfg = self.ai_config
        info = PROVIDER_INFO[provider]
        key_present = self.has_key(provider) if info["needs_key"] else False
        consent = bool(cfg.get("consent_acknowledged", False))
        available = provider == "none"
        if provider == "ollama":
            available = bool(cfg.get("consent_acknowledged", False)) and bool(cfg.get("model"))
        elif info["needs_key"]:
            available = bool(key_present and consent)
        return {
            "provider": provider,
            "provider_label": info["label"],
            "model": cfg.get("model") or DEFAULT_MODELS.get(provider, ""),
            "ollama_url": cfg.get("ollama_url", "http://127.0.0.1:11434"),
            "has_key": key_present,
            "consent_acknowledged": consent,
            "memory_enabled": bool(cfg.get("memory_enabled", False)),
            "available": available,
            "external": info["external"],
            "needs_key": info["needs_key"],
            "disclosure": EXTERNAL_AI_DISCLOSURE,
            "providers": [
                {"id": pid, "label": meta["label"], "description": meta["description"],
                 "external": meta["external"], "needs_key": meta["needs_key"],
                 "default_model": DEFAULT_MODELS[pid]}
                for pid, meta in PROVIDER_INFO.items()
            ],
            "permission_mode": self.permissions.check("ai.external"),
            "network": self.network.status(),
            "history": self.db.list_ai_messages(50) if cfg.get("memory_enabled") else [],
        }

    def set_preferences(
        self,
        *,
        consent: Optional[bool] = None,
        memory_enabled: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Préférences IA personnelles du profil : consentement et mémoire uniquement.

        En mode passerelle (NEMESIS USER), aucune clé, URL, modèle ni fournisseur ne peut être modifié ici.
        """
        cfg = self.ai_config
        changed: List[str] = []
        if consent is not None:
            cfg["consent_acknowledged"] = bool(consent)
            changed.append("consent_acknowledged")
        if memory_enabled is not None:
            cfg["memory_enabled"] = bool(memory_enabled)
            changed.append("memory_enabled")
        self._save()
        self.db.add_log("INFO", "ai_preferences_updated", "Préférences IA personnelles mises à jour", {"keys": changed})
        return self.status()

    def configure(
        self,
        *,
        provider: str,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        consent: Optional[bool] = None,
        memory_enabled: Optional[bool] = None,
        ollama_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        if self.gateway is not None:
            raise AIError("La configuration des fournisseurs IA est réservée à l’espace admin.")
        if provider not in PROVIDERS:
            raise AIError("Fournisseur IA inconnu.")
        cfg = self.ai_config
        info = PROVIDER_INFO[provider]
        if info["external"]:
            ack = bool(consent) if consent is not None else bool(cfg.get("consent_acknowledged"))
            if consent is True and not ack:
                raise AIError("Consentement explicite requis.")
            if provider != self._provider() or consent is True:
                if not consent and not cfg.get("consent_acknowledged"):
                    raise AIError(
                        "Tu dois lire et accepter explicitement la notice de transmission de données "
                        "avant d'activer un fournisseur IA distant."
                    )
            cfg["consent_acknowledged"] = bool(ack)
        else:
            cfg["consent_acknowledged"] = True if consent is None else bool(consent)
            if provider == "ollama" and consent is False:
                cfg["consent_acknowledged"] = False

        if api_key is not None:
            clean_key = str(api_key).strip()
            if info["needs_key"] and clean_key:
                self.secrets.set(self._key_name(provider), clean_key)
            elif info["needs_key"] and api_key == "":
                # Chaîne vide explicite : suppression de la clé.
                self.secrets.delete(self._key_name(provider))

        cfg["provider"] = provider
        if model is not None:
            cfg["model"] = str(model).strip()[:120]
        elif provider != "none" and not cfg.get("model"):
            cfg["model"] = DEFAULT_MODELS.get(provider, "")
        if provider == "none":
            cfg["consent_acknowledged"] = False
            cfg["model"] = ""
        if ollama_url is not None:
            url = str(ollama_url).strip().rstrip("/")
            if url and not re.match(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", url):
                raise AIError("L'URL Ollama doit pointer vers la machine locale (127.0.0.1 ou localhost).")
            cfg["ollama_url"] = url or "http://127.0.0.1:11434"
        if memory_enabled is not None:
            cfg["memory_enabled"] = bool(memory_enabled)
        self._save()
        self.db.add_log("INFO", "ai_configured", f"Fournisseur IA configuré : {info['label']}",
                        {"provider": provider, "model": cfg.get("model", "")})
        return self.status()

    # ------------------------------------------------------------------ guards
    def _ensure_external_allowed(self, provider: Optional[str] = None) -> None:
        for cap in ("ai.external", "network.access"):
            mode = self.permissions.check(cap)
            if mode == "denied":
                raise AIError(
                    "Permission requise : autorise « Services IA externes » et « Accès réseau » dans la page Autorisations."
                )
        if not self.network.status().get("online"):
            self.network.check_now()
        if not self.network.status().get("online"):
            raise AIError("Aucune connexion Internet disponible. Le mode local reste entièrement fonctionnel.")
        self.permissions.record(
            "ai.external", "explicit_request", "allowed", {"provider": provider or self._provider()}
        )

    # ------------------------------------------------------------------ calls
    def _ollama_chat(self, messages: List[Dict[str, str]]) -> str:
        cfg = self.ai_config
        url = str(cfg.get("ollama_url") or "http://127.0.0.1:11434").rstrip("/")
        model = cfg.get("model") or DEFAULT_MODELS["ollama"]
        try:
            with httpx.Client(timeout=httpx.Timeout(120.0, connect=3.0)) as client:
                res = client.post(f"{url}/api/chat", json={"model": model, "messages": messages, "stream": False})
            if res.status_code >= 400:
                raise AIError(f"Ollama a renvoyé une erreur HTTP {res.status_code}. Vérifie que le modèle est installé.")
            data = res.json()
            content = (data.get("message") or {}).get("content", "")
            if not content:
                raise AIError("Réponse vide d'Ollama.")
            return str(content)
        except httpx.RequestError as exc:
            raise AIError(f"Ollama est injoignable sur {url} ({type(exc).__name__}).") from exc

    def _http_chat(self, provider: str, messages: List[Dict[str, str]]) -> str:
        cfg = self.ai_config
        key = self.secrets.get(self._key_name(provider))
        if not key:
            raise AIError("Clé API manquante pour ce fournisseur.")
        model = cfg.get("model") or DEFAULT_MODELS.get(provider, "")
        model = RETIRED_MODELS.get(provider, {}).get(model, model)
        try:
            with httpx.Client(timeout=httpx.Timeout(90.0, connect=8.0)) as client:
                if provider == "gemini":
                    system = "\n".join(m["content"] for m in messages if m["role"] == "system")
                    contents = [
                        {"role": "model" if m["role"] == "assistant" else "user",
                         "parts": [{"text": m["content"]}]}
                        for m in messages
                        if m["role"] in ("user", "assistant")
                    ]
                    body: Dict[str, Any] = {"contents": contents}
                    if system:
                        body["systemInstruction"] = {"parts": [{"text": system}]}
                    res = client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                        json=body,
                    )
                    if res.status_code >= 400:
                        raise AIError(f"Gemini a renvoyé une erreur HTTP {res.status_code}.")
                    data = res.json()
                    candidates = data.get("candidates") or []
                    parts = ((candidates[0].get("content") or {}).get("parts") if candidates else None) or []
                    content = "".join(str(p.get("text", "")) for p in parts)
                    if not content:
                        raise AIError("Réponse vide de Gemini.")
                    return content

                if provider == "groq":
                    url = "https://api.groq.com/openai/v1/chat/completions"
                elif provider == "openai":
                    url = "https://api.openai.com/v1/chat/completions"
                else:
                    raise AIError("Fournisseur inconnu.")
                res = client.post(
                    url,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json={"model": model, "messages": messages},
                )
                if res.status_code >= 400:
                    raise AIError(f"Le fournisseur a renvoyé une erreur HTTP {res.status_code}.")
                data = res.json()
                choices = data.get("choices") or []
                content = ((choices[0].get("message") or {}).get("content") if choices else "")
                if not content:
                    raise AIError("Réponse vide du fournisseur.")
                return str(content)
        except httpx.RequestError as exc:
            raise AIError(f"Fournisseur IA injoignable ({type(exc).__name__}).") from exc
        except ValueError as exc:
            raise AIError("Réponse invalide du fournisseur IA.") from exc

    def _complete(self, messages: List[Dict[str, str]]) -> tuple[str, str]:
        if self.gateway is not None:
            active = self.gateway.active_provider()
            if not active.get("configured") or not active.get("ready"):
                reason = str(active.get("reason") or ("no_provider" if not active.get("configured") else "unavailable"))
                raise AIError(self._gateway_unavailable_message(reason))
            provider = str(active["provider"])
            cfg = self.ai_config
            if active.get("external"):
                if not cfg.get("consent_acknowledged"):
                    raise AIError(
                        "Consentement requis : accepte la notice de transmission avant d'envoyer un message à l'IA."
                    )
                self._ensure_external_allowed(provider)
            content = self.gateway.invoke(provider, messages, profile_id=self.profile_id)
            return provider, content
        provider = self._provider()
        if provider == "none":
            raise AIError("L'intelligence artificielle est désactivée (mode local sans IA).")
        cfg = self.ai_config
        if not cfg.get("consent_acknowledged"):
            raise AIError("Active et accepte la configuration IA avant d'envoyer un message.")
        if provider == "ollama":
            return provider, self._ollama_chat(messages)
        self._ensure_external_allowed()
        return provider, self._http_chat(provider, messages)

    def chat(self, message: str, history: Optional[List[Dict[str, str]]] = None, explicit_consent: bool = False) -> Dict[str, Any]:
        text = str(message or "").strip()
        if not text:
            raise AIError("Message vide.")
        if len(text) > 8000:
            raise AIError("Message trop long (8000 caractères maximum).")
        if self.gateway is not None:
            status = self._gateway_status()
            if not status["available"]:
                raise AIError(str(status.get("message") or self._gateway_unavailable_message("unavailable")))
            if not explicit_consent:
                raise AIError("Confirmation explicite requise pour envoyer ce message.")
            cfg = self.ai_config
            if status.get("external") and not cfg.get("consent_acknowledged"):
                raise AIError(
                    "Consentement requis : accepte la notice de transmission avant d'envoyer un message à l'IA."
                )
            messages: List[Dict[str, str]] = [
                {"role": "system", "content": "Tu es NEMESIS, assistant local Windows. Réponds en français, de façon concise et utile, en tutoyant la personne."}
            ]
            if cfg.get("memory_enabled"):
                for item in self.db.list_ai_messages(20):
                    if item["role"] in ("user", "assistant"):
                        messages.append({"role": item["role"], "content": item["content"]})
            elif history:
                for item in history[-12:]:
                    if item.get("role") in ("user", "assistant") and item.get("content"):
                        messages.append({"role": item["role"], "content": str(item["content"])[:4000]})
            messages.append({"role": "user", "content": text})
            used, content = self._complete(messages)
            external = bool(PROVIDER_INFO[used]["external"])
            if cfg.get("memory_enabled"):
                self.db.add_ai_message("user", text, used)
                self.db.add_ai_message("assistant", content, used)
            self.db.add_log("INFO", "ai_message", "Message IA traité", {"provider": used, "external": external})
            return {
                "provider": used,
                "enabled": True,
                "content": content,
                "external": external,
                "external_notice": (
                    "Le texte de ce message a été transmis au fournisseur externe configuré par l'administrateur."
                    if external
                    else ""
                ),
            }
        provider = self._provider()
        if provider == "none":
            return {
                "provider": "none",
                "enabled": False,
                "content": "L'IA est désactivée : NEMESIS fonctionne en mode local sans IA. "
                           "Tu peux configurer un fournisseur dans l'onglet Intelligence artificielle.",
            }
        cfg = self.ai_config
        if not explicit_consent:
            raise AIError("Confirmation explicite requise pour envoyer ce message.")
        messages = [
            {"role": "system", "content": "Tu es NEMESIS, assistant local Windows. Réponds en français, de façon concise et utile, en tutoyant la personne."}
        ]
        if cfg.get("memory_enabled"):
            for item in self.db.list_ai_messages(20):
                if item["role"] in ("user", "assistant"):
                    messages.append({"role": item["role"], "content": item["content"]})
        elif history:
            for item in history[-12:]:
                if item.get("role") in ("user", "assistant") and item.get("content"):
                    messages.append({"role": item["role"], "content": str(item["content"])[:4000]})
        messages.append({"role": "user", "content": text})
        used, content = self._complete(messages)
        if cfg.get("memory_enabled"):
            self.db.add_ai_message("user", text, used)
            self.db.add_ai_message("assistant", content, used)
        self.db.add_log("INFO", "ai_message", f"Message IA traité ({PROVIDER_INFO[used]['label']})",
                        {"provider": used})
        return {"provider": used, "enabled": True, "content": content}

    def generate_rule(self, prompt: str, explicit_consent: bool = False) -> Dict[str, Any]:
        text = str(prompt or "").strip()
        if not text:
            raise AIError("Décris la règle souhaitée.")
        if not explicit_consent:
            raise AIError("Confirmation explicite requise pour générer une règle avec l'IA.")
        if self.gateway is not None:
            status = self._gateway_status()
            if not status["available"]:
                raise AIError(str(status.get("message") or self._gateway_unavailable_message("unavailable")))
        messages = [
            {"role": "system", "content": RULE_SYSTEM_PROMPT},
            {"role": "user", "content": f"Crée une règle JSON pour : {text}"},
        ]
        provider, content = self._complete(messages)
        draft = extract_json_object(content)
        self.db.add_log("INFO", "ai_rule_generated", "Proposition de règle générée par IA", {"provider": provider})
        return {
            "provider": provider,
            "draft": draft,
            "external": bool(PROVIDER_INFO[provider]["external"]),
        }

    def probe(self, provider: Optional[str] = None) -> Dict[str, Any]:
        if self.gateway is not None:
            raise AIError("Le test des fournisseurs IA est réservé à l’espace admin.")
        p = provider or self._provider()
        if p == "none":
            return {"ok": True, "message": "Mode local sans IA : aucun service à contacter."}
        if p == "ollama":
            url = str(self.ai_config.get("ollama_url") or "http://127.0.0.1:11434").rstrip("/")
            try:
                with httpx.Client(timeout=2.0) as client:
                    res = client.get(f"{url}/api/tags")
                if res.status_code >= 400:
                    return {"ok": False, "message": f"Ollama a répondu HTTP {res.status_code}."}
                models = [m.get("name") for m in (res.json().get("models") or []) if m.get("name")]
                return {"ok": True, "message": f"Ollama joignable ({len(models)} modèle(s) local(aux)).", "models": models}
            except (httpx.RequestError, ValueError):
                return {"ok": False, "message": f"Ollama n'est pas joignable sur {url}. Installe Ollama ou désactive ce fournisseur."}
        key = self.secrets.get(self._key_name(p))
        if not key:
            return {"ok": False, "message": "Aucune clé API enregistrée pour ce fournisseur."}
        if not self.network.status().get("online"):
            self.network.check_now()
        if not self.network.status().get("online"):
            return {"ok": False, "message": "Hors ligne : impossible de tester le fournisseur distant."}
        try:
            with httpx.Client(timeout=10.0) as client:
                if p == "gemini":
                    res = client.get(
                        "https://generativelanguage.googleapis.com/v1beta/models",
                        headers={"x-goog-api-key": key},
                    )
                elif p == "groq":
                    res = client.get(
                        "https://api.groq.com/openai/v1/models",
                        headers={"Authorization": f"Bearer {key}"},
                    )
                else:
                    res = client.get(
                        "https://api.openai.com/v1/models",
                        headers={"Authorization": f"Bearer {key}"},
                    )
            if res.status_code == 401 or res.status_code == 403:
                return {"ok": False, "message": "Clé API refusée par le fournisseur."}
            if res.status_code >= 400:
                return {"ok": False, "message": f"Le fournisseur a répondu HTTP {res.status_code}."}
            return {"ok": True, "message": "Connexion au fournisseur vérifiée avec succès."}
        except httpx.RequestError as exc:
            return {"ok": False, "message": f"Fournisseur injoignable ({type(exc).__name__})."}

    def clear_memory(self) -> None:
        self.db.clear_ai_messages()
        self.db.add_log("INFO", "ai_memory_cleared", "Mémoire IA effacée")
