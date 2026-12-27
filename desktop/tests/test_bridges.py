from __future__ import annotations

import inspect
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))
TESTS_ROOT = Path(__file__).resolve().parent
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from test_identity import CODE_RE, FakeClock, MemorySecrets, OWNER_PASSWORD, OWNER_PASSWORD_2

from nemesis import __version__
from nemesis.ai.providers import AIError
from nemesis.api.admin_bridge import AdminBridge
from nemesis.api.user_bridge import UserBridge
from nemesis.core.global_config import GlobalConfigStore
from nemesis.core.paths import (
    core_ai_metrics_path,
    core_config_path,
    core_db_path,
    core_secrets_path,
    profile_dir,
)
from nemesis.identity import totp
from nemesis.identity.auth import AuthError
from nemesis.identity.policy import AuthenticationRequired, ReauthRequired
from nemesis.runtime import CoreRuntime, ProfileError, UserRuntime

OWNER = "owner"
GEMINI_KEY = "AIza-cle-secrete-de-test-0123456789"
MODEL = "gemini-2.0-flash"
FORBIDDEN_KEYS = {
    "ollama_url",
    "base_url",
    "hub_url",
    "agent_id",
    "update_repo",
    "has_key",
    "api_key",
    "secrets",
    "global_daily",
    "per_profile_daily",
    "config_path",
    "db_path",
    "paths",
    "model",
    "models",
}
RULE_JSON = json.dumps(
    {
        "name": "Trier les PDF",
        "description": "Classe les PDF",
        "trigger_type": "manual",
        "trigger": {},
        "conditions": {"extensions": [".pdf"]},
        "action_type": "organize",
        "action": {"clean_names": True, "detect_duplicates": True},
        "policy": "inherit",
    }
)


def collect_keys(value, out=None):
    if out is None:
        out = set()
    if isinstance(value, dict):
        for key, item in value.items():
            out.add(str(key))
            collect_keys(item, out)
    elif isinstance(value, list):
        for item in value:
            collect_keys(item, out)
    return out


class MemoryEvent:
    def __init__(self) -> None:
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


class FakeEvents:
    def __init__(self) -> None:
        self.closing = MemoryEvent()
        self.closed = MemoryEvent()


class FakeWindow:
    def __init__(self) -> None:
        self.events = FakeEvents()


class BridgeTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "install"
        self.clock = FakeClock()
        self.secrets = MemorySecrets()
        self.online = {"value": True}
        self.core = CoreRuntime(
            self.root,
            auto_migrate=False,
            now=self.clock,
            secrets_store=self.secrets,
            network_checker=lambda: self.online["value"],
        )
        self.admin = AdminBridge(self.core)
        # État d'une installation fraîche après démarrage USER : le profil local existe,
        # mais aucun fichier d'administration (core.db, config.json, secrets.json) n'est créé.
        self.core.ensure_profile("local")
        self.secret = ""
        self.codes = []
        self._runtimes = []

    def tearDown(self) -> None:
        for runtime in self._runtimes:
            try:
                runtime.stop()
            except Exception:
                pass
        self.core.close()
        self.tmp.cleanup()

    # ------------------------------------------------------------------ helpers
    def next_code(self) -> str:
        self.clock.advance(30)
        return totp.totp_at(self.secret, self.clock.t)

    def enroll(self, password: str = OWNER_PASSWORD) -> dict:
        bundle = self.admin.begin_enrollment(OWNER, password, "Propriétaire")
        self.secret = bundle["totp_secret"]
        self.codes = list(bundle["recovery_codes"])
        self.clock.advance(30)
        self.admin.confirm_enrollment(totp.totp_at(self.secret, self.clock.t))
        return bundle

    def login(self, password: str = OWNER_PASSWORD) -> dict:
        return self.admin.login(OWNER, password, self.next_code())

    def enroll_and_login(self, password: str = OWNER_PASSWORD) -> None:
        self.enroll(password)
        self.login(password)

    def reauth(self, password: str = OWNER_PASSWORD) -> dict:
        return self.admin.reauthenticate(password, self.next_code())

    def open_user(self, profile_id: str = "local", start: bool = False, bridge_cls=UserBridge):
        runtime = self.core.open_profile(profile_id, start=start)
        self._runtimes.append(runtime)
        return runtime, bridge_cls(runtime.service, self.core)

    def set_network(self, runtime, online: bool) -> None:
        runtime.service.network._online = bool(online)
        runtime.service.network._checked_at = time.time()

    def configure_gemini(self, key: str = GEMINI_KEY, quotas=None) -> None:
        self.admin.ai_update_provider("gemini", {"enabled": True, "model": MODEL})
        self.admin.ai_set_default_provider("gemini")
        self.admin.ai_set_key("gemini", key)
        if quotas is not None:
            self.admin.ai_set_quotas(quotas)

    def configure_ollama(self) -> None:
        self.admin.ai_update_provider(
            "ollama", {"enabled": True, "model": "llama3.2", "ollama_url": "http://127.0.0.1:11434"}
        )
        self.admin.ai_set_default_provider("ollama")


class BridgeSeparationTests(BridgeTestCase):
    def test_user_bridge_is_a_strict_allowlist_without_admin_surface(self) -> None:
        _runtime, user = self.open_user()
        expected = {
            "get_bootstrap",
            "get_state",
            "get_dashboard",
            "get_about",
            "services_status",
            "list_local_profiles",
            "ai_status",
            "ai_set_preferences",
            "ai_chat",
            "ai_generate_rule",
            "ai_clear_memory",
            "update_settings",
            "complete_onboarding",
            "reset_onboarding",
            "skip_onboarding",
            "set_permission",
            "list_confirmations",
            "resolve_confirmation",
            "assistant_prepare",
            "assistant_run",
            "open_admin",
            "set_notifications",
            "test_notification",
            "open_windows_notifications",
            "check_app_update",
            "install_app_update",
            "update_progress",
            "scan_folder",
            "sort_folder",
            "undo_last_batch",
            "organize_file",
            "move_file",
            "rename_file",
            "process_document",
            "list_batches",
            "list_reports",
            "list_rules",
            "get_rule",
            "create_rule",
            "update_rule",
            "delete_rule",
            "toggle_rule",
            "run_rule",
            "validate_rule",
            "list_rule_runs",
            "list_activity",
            "pick_folder",
            "pick_file",
        }
        public = {
            name
            for name in dir(user)
            if not name.startswith("_") and callable(getattr(user, name))
        }
        self.assertEqual(public, expected)
        for forbidden in (
            "ai_configure",
            "ai_probe",
            "configure_services",
            "test_cloud",
            "sync_cloud_now",
            "check_updates",
            "download_update",
            "export_data",
            "export_config",
            "backup_database",
            "restore_config",
            "wipe_local_data",
            "open_url",
            "open_data_folder",
            "auth_service",
            "owner_configured",
            "enrollment_status",
            "begin_enrollment",
            "confirm_enrollment",
            "login",
            "logout",
            "recover",
            "ai_set_key",
            "ai_delete_key",
            "ai_set_quotas",
            "list_secrets",
            "set_secret",
            "database_rows",
            "database_backup",
            "database_export",
            "set_profile_permission",
            "set_permission_ceiling",
            "create_profile",
            "delete_profile",
            "list_profiles",
            "metrics_overview",
            "list_audit",
            "set_module_enabled",
            "set_flag",
            "save_extension",
        ):
            self.assertFalse(hasattr(user, forbidden), forbidden)
        for name in ("token", "role", "user_id", "service", "core"):
            self.assertFalse(hasattr(user, name), name)
        # Aucune méthode publique des deux ponts n'accepte de jeton/rôle/identité fourni par l'UI.
        for bridge in (user, self.admin):
            for name in dir(bridge):
                if name.startswith("_"):
                    continue
                member = getattr(bridge, name)
                if not callable(member):
                    continue
                params = inspect.signature(member).parameters
                for forbidden_param in ("token", "role", "user_id"):
                    self.assertNotIn(forbidden_param, params, f"{type(bridge).__name__}.{name}")

    def test_user_startup_creates_no_core_admin_file_and_ai_unavailable_is_structured(self) -> None:
        runtime, user = self.open_user(start=True)
        self.assertIsInstance(runtime, UserRuntime)
        self.set_network(runtime, True)
        state = user.get_state()
        bootstrap = user.get_bootstrap()
        dashboard = user.get_dashboard()
        about = user.get_about()
        services = user.services_status()
        ai = user.ai_status()
        self.assertFalse(ai["available"])
        self.assertEqual(ai["provider"], "none")
        self.assertEqual(ai["reason"], "no_provider")
        self.assertFalse(ai["external"])
        self.assertFalse(ai["needs_consent"])
        self.assertTrue(ai["message"])
        self.assertEqual(ai["history"], [])

        chat = user.ai_chat("Bonjour", explicit_consent=True)
        self.assertFalse(chat["ok"])
        self.assertTrue(chat.get("error"))
        self.assertIn("administrateur", chat["error"])
        rule = user.ai_generate_rule("Trier les PDF", explicit_consent=True)
        self.assertFalse(rule["ok"])
        self.assertTrue(rule.get("error"))
        self.assertEqual(user.ai_clear_memory(), {"ok": True})

        # Aucun paramètre technique, aucune clé, aucun chemin système dans les réponses USER.
        for payload in (state, bootstrap, dashboard, about, services, ai, chat, rule):
            serialized = json.dumps(payload, ensure_ascii=False)
            self.assertNotIn("api_key", serialized)
            self.assertNotIn("ollama_url", serialized)
            self.assertNotIn("hub_url", serialized)
            self.assertNotIn("agent_id", serialized)
            self.assertNotIn("update_repo", serialized)
            keys = collect_keys(payload)
            self.assertFalse(keys & FORBIDDEN_KEYS, keys & FORBIDDEN_KEYS)
        self.assertEqual(
            set(state["config"]["ai"].keys()), {"consent_acknowledged", "memory_enabled"}
        )
        self.assertEqual(set(about.keys()), {"app", "autostart_enabled", "license"})
        self.assertEqual(set(about["app"].keys()), {"name", "version", "platform", "data_dir"})

        # Le démarrage et l'usage USER n'ont créé aucun fichier d'administration dans core/.
        for path in (
            core_config_path(self.root),
            core_secrets_path(self.root),
            core_db_path(self.root),
            core_ai_metrics_path(self.root),
        ):
            self.assertFalse(path.exists(), str(path))
        self.assertEqual(self.secrets.data, {})

    def test_admin_bridge_requires_session_and_refuses_forged_privileged_args(self) -> None:
        self.assertFalse(self.admin.session_status()["authenticated"])
        status = self.admin.enrollment_status()
        self.assertTrue(status["requires_enrollment"])
        self.assertFalse(status["owner_configured"])
        self.assertFalse(core_db_path(self.root).exists())

        for call in (
            lambda: self.admin.ai_status(),
            lambda: self.admin.list_profiles(),
            lambda: self.admin.get_ceilings(),
            lambda: self.admin.set_permission_ceiling("files.read", "allowed"),
            lambda: self.admin.list_secrets(),
            lambda: self.admin.metrics_overview(),
            lambda: self.admin.database_status(),
            lambda: self.admin.list_audit(),
            lambda: self.admin.create_profile("x"),
            lambda: self.admin.ai_set_key("gemini", "x"),
        ):
            with self.assertRaises(AuthenticationRequired):
                call()
        self.assertFalse(core_db_path(self.root).exists())

        # Appels forgés : aucun jeton/rôle/identité accepté en paramètre.
        forged = (
            lambda: self.admin.ai_status(token="x"),
            lambda: self.admin.login(OWNER, OWNER_PASSWORD, "123456", role="owner"),
            lambda: self.admin.set_permission_ceiling("files.read", "allowed", user_id="owner"),
            lambda: self.admin.create_profile("x", token="x"),
            lambda: self.admin.ai_set_key("gemini", "k", token="x"),
            lambda: self.admin.session_status(role="owner"),
        )
        for call in forged:
            with self.assertRaises(TypeError):
                call()
        for name in ("token", "role", "user_id"):
            self.assertFalse(hasattr(self.admin, name))
        self.assertIsNone(self.admin._AdminBridge__token)

        # Session liée au pont : un autre pont ADMIN n'hérite pas de la session.
        self.enroll_and_login()
        self.assertTrue(self.admin.session_status()["authenticated"])
        other = AdminBridge(self.core)
        self.assertFalse(other.session_status()["authenticated"])
        with self.assertRaises(AuthenticationRequired):
            other.ai_status()

    def test_session_expires_idle_revocation_lock_and_window_close(self) -> None:
        self.enroll_and_login()
        self.assertTrue(self.admin.session_status()["authenticated"])
        self.clock.advance(301)
        with self.assertRaises(AuthenticationRequired):
            self.admin.ai_status()
        self.assertFalse(self.admin.session_status()["authenticated"])

        self.login()
        self.assertTrue(self.admin.session_status()["authenticated"])
        self.assertEqual(self.admin.lock()["authenticated"], False)
        with self.assertRaises(AuthenticationRequired):
            self.admin.ai_status()
        self.assertFalse(self.admin.session_status()["authenticated"])

        self.login()
        window = FakeWindow()
        self.admin._bind_window(window)
        self.assertTrue(self.admin.session_status()["authenticated"])
        self.assertTrue(window.events.closed.handlers)
        for handler in window.events.closed.handlers:
            handler()
        self.assertFalse(self.admin.session_status()["authenticated"])
        with self.assertRaises(AuthenticationRequired):
            self.admin.ai_status()

        # Le pont USER lie simplement sa fenêtre pour les sélecteurs de fichiers locaux.
        runtime, user = self.open_user()
        user_window = FakeWindow()
        user._bind_window(user_window)
        self.assertIs(runtime.service._window, user_window)

    def test_admin_window_binding_locks_on_closing_and_refuses_rebinding(self) -> None:
        self.enroll_and_login()
        window = FakeWindow()
        self.admin._bind_window(window)
        self.assertTrue(window.events.closing.handlers)
        self.assertTrue(window.events.closed.handlers)
        # Le handler `closing` verrouille la session SANS annuler la fermeture/masquage (retour None).
        results = [handler() for handler in window.events.closing.handlers]
        self.assertTrue(all(result is None for result in results))
        self.assertFalse(self.admin.session_status()["authenticated"])
        with self.assertRaises(AuthenticationRequired):
            self.admin.ai_status()
        # Ré-enroulement impossible sur une autre fenêtre ; même fenêtre = liaison idempotente.
        other_window = FakeWindow()
        with self.assertRaises(RuntimeError):
            self.admin._bind_window(other_window)
        self.assertIs(self.admin._bound_window, window)
        self.admin._bind_window(window)
        self.assertEqual(len(window.events.closing.handlers), 1)
        self.assertEqual(len(window.events.closed.handlers), 1)

    def test_session_status_polling_is_non_touching(self) -> None:
        self.enroll_and_login()
        # 200 s d'inactivité puis polling : la session reste active mais n'est pas prolongée.
        self.clock.advance(200)
        self.assertTrue(self.admin.session_status()["authenticated"])
        self.clock.advance(150)  # 350 s depuis la dernière activité réelle > timeout 300 s
        self.assertFalse(self.admin.session_status()["authenticated"])
        with self.assertRaises(AuthenticationRequired):
            self.admin.ai_status()
        # Après reconnexion, une commande réelle touche la session et la maintient active.
        self.login()
        self.clock.advance(200)
        self.admin.list_modules()
        self.clock.advance(200)
        self.assertTrue(self.admin.session_status()["authenticated"])

    def test_user_ai_and_settings_cannot_be_used_to_reach_admin_or_configure_ai(self) -> None:
        runtime, user = self.open_user()
        with self.assertRaises(TypeError):
            user.ai_chat("Bonjour", explicit_consent=True, role="owner")
        with self.assertRaises(TypeError):
            user.ai_set_preferences({"consent": True}, token="x")
        with self.assertRaises(ValueError):
            user.ai_set_preferences({"consent": True, "provider": "gemini"})
        with self.assertRaises(ValueError):
            user.ai_set_preferences({"api_key": "AIza-evil"})
        with self.assertRaises(ValueError):
            user.update_settings({"ai": {"provider": "openai"}})
        with self.assertRaises(ValueError):
            user.update_settings({"services": {"hub_url": "https://evil"}})

        # Onboarding USER : les champs techniques IA forgés sont ignorés, rien n'est écrit dans le profil.
        result = user.complete_onboarding(
            {
                "watched_folders": [str(self.root)],
                "assistant_name": "Assistant local",
                "theme": "light",
                "ai_provider": "gemini",
                "ai_model": MODEL,
                "ai_api_key": "AIza-evil-onboarding-0123456789",
                "ai_consent": True,
                "ai_memory": True,
            }
        )
        self.assertEqual(set(result["config"]["ai"].keys()), {"consent_acknowledged", "memory_enabled"})
        profile = profile_dir("local", self.root)
        self.assertFalse((profile / "secrets.json").exists())
        for path in profile.rglob("*"):
            if path.is_file():
                raw = path.read_bytes()
                self.assertNotIn(b"AIza-evil-onboarding", raw)
                self.assertNotIn(MODEL.encode("utf-8"), raw)
        self.assertEqual(self.secrets.data, {})
        self.assertFalse(core_config_path(self.root).exists())
        self.assertFalse(core_db_path(self.root).exists())


class AdminBridgeFlowTests(BridgeTestCase):
    def test_enrollment_login_never_return_session_token_or_secrets(self) -> None:
        bundle = self.admin.begin_enrollment(OWNER, OWNER_PASSWORD, "Propriétaire")
        self.assertEqual(len(bundle["recovery_codes"]), 10)
        for code in bundle["recovery_codes"]:
            self.assertRegex(code, CODE_RE)
        self.assertTrue(bundle["totp_secret"])
        self.assertNotIn("token", bundle)
        self.assertNotIn(OWNER_PASSWORD, json.dumps(bundle, ensure_ascii=False))
        self.assertNotIn("password_hash", json.dumps(bundle, ensure_ascii=False))

        secret = bundle["totp_secret"]
        self.clock.advance(30)
        confirmed = self.admin.confirm_enrollment(totp.totp_at(secret, self.clock.t))
        self.assertTrue(confirmed["confirmed"])
        self.assertNotIn("token", confirmed)
        # Un propriétaire déjà confirmé ne peut plus être ré-enrôlé.
        with self.assertRaises(AuthError):
            self.admin.begin_enrollment(OWNER, OWNER_PASSWORD, "Propriétaire")

        self.clock.advance(30)
        login = self.admin.login(OWNER, OWNER_PASSWORD, totp.totp_at(secret, self.clock.t))
        self.assertEqual(set(login.keys()), {"ok", "user", "session"})
        token_value = self.admin._AdminBridge__token
        self.assertTrue(token_value)
        for payload in (login, self.admin.session_status()):
            serialized = json.dumps(payload, ensure_ascii=False)
            self.assertNotIn(token_value, serialized)
            self.assertNotIn(secret, serialized)
            self.assertNotIn(OWNER_PASSWORD, serialized)
            self.assertNotIn("password_hash", serialized)
        status = self.admin.session_status()
        self.assertTrue(status["authenticated"])
        self.assertEqual(status["user"]["role"], "owner")
        self.assertEqual(status["user"]["recovery_codes_remaining"], 10)
        self.assertTrue(status["user"]["totp_enabled"])

        audit = self.admin.list_audit(200)
        serialized_audit = json.dumps(audit, ensure_ascii=False)
        for forbidden in (secret, token_value, OWNER_PASSWORD, bundle["recovery_codes"][0]):
            self.assertNotIn(forbidden, serialized_audit)
        raw_db = core_db_path(self.root).read_bytes()
        self.assertNotIn(OWNER_PASSWORD.encode("utf-8"), raw_db)
        self.assertNotIn(secret.encode("utf-8"), raw_db)

    def test_reauth_required_for_sensitive_capabilities_and_not_others(self) -> None:
        self.enroll_and_login()
        self.clock.advance(121)
        with self.assertRaises(ReauthRequired):
            self.admin.ai_set_key("gemini", GEMINI_KEY)
        with self.assertRaises(ReauthRequired):
            self.admin.list_profiles()
        # Capacités non sensibles toujours accessibles avec une session valide.
        self.assertEqual(len(self.admin.list_modules()["modules"]), 11)
        overview = self.admin.metrics_overview()
        self.assertIn("ai", overview)
        status = self.admin.session_status()
        self.assertTrue(status["authenticated"])
        self.assertTrue(status["reauth_required"])

        rerauth = self.reauth()
        self.assertTrue(rerauth["ok"])
        self.assertNotIn("token", rerauth)
        self.assertFalse(self.admin.session_status()["reauth_required"])
        accepted = self.admin.ai_set_key("gemini", GEMINI_KEY)
        gemini = next(p for p in accepted["ai"]["providers"] if p["id"] == "gemini")
        self.assertTrue(gemini["has_key"])
        self.assertNotIn(GEMINI_KEY, json.dumps(accepted))

        self.clock.advance(121)
        with self.assertRaises(ReauthRequired):
            self.admin.ai_delete_key("gemini")
        with self.assertRaises(AuthError):
            self.admin.reauthenticate(OWNER_PASSWORD, "000000")

    def test_secrets_write_only_inventory_and_reserved_prefixes(self) -> None:
        self.enroll_and_login()
        self.reauth()
        result = self.admin.ai_set_key("gemini", GEMINI_KEY)
        self.assertNotIn(GEMINI_KEY, json.dumps(result, ensure_ascii=False))

        inventory = self.admin.list_secrets()
        names = {item["name"] for item in inventory["secrets"]}
        self.assertIn("ai.key.gemini", names)
        self.assertIn("identity.totp.owner", names)
        for item in inventory["secrets"]:
            self.assertEqual(set(item.keys()), {"name", "category", "has_value"})
            self.assertTrue(item["has_value"])
        serialized = json.dumps(inventory, ensure_ascii=False)
        self.assertNotIn(GEMINI_KEY, serialized)
        self.assertNotIn(self.secret, serialized)

        secret_value = "jeton-tres-secret-0123456789"
        set_result = self.admin.set_secret("cloud.token", secret_value)
        self.assertEqual(set(set_result.keys()), {"ok", "name", "has_value"})
        self.assertNotIn(secret_value, json.dumps(set_result, ensure_ascii=False))
        self.assertEqual(self.secrets.get("cloud.token"), secret_value)
        inventory = self.admin.list_secrets()
        item = next(i for i in inventory["secrets"] if i["name"] == "cloud.token")
        self.assertEqual(item["category"], "services")
        self.assertNotIn(secret_value, json.dumps(inventory, ensure_ascii=False))

        deleted = self.admin.delete_secret("cloud.token")
        self.assertEqual(deleted["has_value"], False)
        self.assertIsNone(self.secrets.get("cloud.token"))
        for bad_name, bad_value in (
            ("ai.key.custom", "x"),
            ("identity.totp.autre", "x"),
            ("identity.test", "x"),
            ("Bad Name", "x"),
            ("a", "x"),
            ("cloud.vide", ""),
            ("cloud.multiligne", "a\nb"),
        ):
            with self.assertRaises(ValueError):
                self.admin.set_secret(bad_name, bad_value)
        with self.assertRaises(ValueError):
            self.admin.delete_secret("ai.key.custom")

        audit = json.dumps(self.admin.list_audit(300), ensure_ascii=False)
        for forbidden in (GEMINI_KEY, secret_value, self.secret):
            self.assertNotIn(forbidden, audit)
        config_file = core_config_path(self.root)
        if config_file.exists():
            raw_config = config_file.read_text(encoding="utf-8")
            self.assertNotIn(GEMINI_KEY, raw_config)
            self.assertNotIn(secret_value, raw_config)

    def test_profiles_crud_and_permission_ceilings_enforced(self) -> None:
        self.enroll_and_login()
        self.reauth()
        self.assertEqual([p["id"] for p in self.admin.list_profiles()["profiles"]], ["local"])
        created = self.admin.create_profile("travail", "Travail")
        self.assertEqual(created["profile"]["id"], "travail")
        with self.assertRaises(ProfileError):
            self.admin.create_profile("travail")
        renamed = self.admin.rename_profile("travail", "Bureau")
        self.assertEqual(renamed["profile"]["display_name"], "Bureau")
        with self.assertRaises(ProfileError):
            self.admin.rename_profile("absent", "X")
        with self.assertRaises(ProfileError):
            self.admin.delete_profile("local")
        with self.assertRaises(ProfileError):
            self.admin.rename_profile("local", "  ")

        payload = self.admin.list_profile_permissions("travail")
        self.assertEqual(len(payload["permissions"]), 12)
        self.assertEqual(
            next(p for p in payload["permissions"] if p["capability"] == "files.read")["effective_mode"],
            "allowed",
        )
        runtime, _user = self.open_user("travail")
        updated = self.admin.set_profile_permission("travail", "files.organize", "confirm")
        organize = next(p for p in updated["permissions"] if p["capability"] == "files.organize")
        self.assertEqual(organize["local_mode"], "confirm")
        self.assertEqual(organize["effective_mode"], "confirm")
        self.assertEqual(runtime.service.permissions.check("files.organize"), "confirm")

        # Plafond global : la permission locale ne peut pas l'élargir.
        ceilings = self.admin.set_permission_ceiling("files.read", "denied")
        self.assertEqual(ceilings["ceilings"]["files.read"], "denied")
        denied = self.admin.list_profile_permissions("travail")
        row = next(p for p in denied["permissions"] if p["capability"] == "files.read")
        self.assertEqual(row["local_mode"], "allowed")
        self.assertEqual(row["effective_mode"], "denied")
        self.assertEqual(runtime.service.permissions.check("files.read"), "denied")
        with self.assertRaises(ValueError):
            self.admin.set_profile_permission("travail", "files.read", "allowed")
        with self.assertRaises(ValueError):
            runtime.service.set_permission("files.read", "allowed")
        # Retrait du plafond : la permission locale redevient effective.
        self.admin.clear_permission_ceiling("files.read")
        self.assertEqual(runtime.service.permissions.check("files.read"), "allowed")

        # Capacités verrouillées et validations.
        with self.assertRaises(ValueError):
            self.admin.set_permission_ceiling("files.delete", "allowed")
        with self.assertRaises(ValueError):
            self.admin.set_profile_permission("travail", "files.delete", "confirm")
        with self.assertRaises(ValueError):
            self.admin.set_profile_permission("travail", "inconnue", "allowed")
        with self.assertRaises(ValueError):
            self.admin.set_profile_permission("travail", "files.read", "toujours")
        with self.assertRaises(ProfileError):
            self.admin.list_profile_permissions("absent")
        with self.assertRaises(ProfileError):
            self.admin.set_profile_permission("absent", "files.read", "allowed")

        # Sous Windows, la base du profil doit être fermée avant suppression.
        runtime.stop()
        self.admin.delete_profile("travail")
        self.assertEqual([p["id"] for p in self.admin.list_profiles()["profiles"]], ["local"])
        audit = json.dumps(self.admin.list_audit(300), ensure_ascii=False)
        for action in (
            "admin.profile_created",
            "admin.profile_renamed",
            "admin.profile_deleted",
            "admin.profile_permission_changed",
            "admin.ceiling_changed",
            "admin.ceiling_cleared",
        ):
            self.assertIn(action, audit)

    def test_ai_admin_crud_quotas_probe_metrics_and_audit(self) -> None:
        self.enroll_and_login()
        self.reauth()
        baseline = self.admin.ai_status()["ai"]
        self.assertEqual(baseline["default_provider"], "none")
        self.assertTrue(all(not p["enabled"] and not p["has_key"] for p in baseline["providers"]))

        updated = self.admin.ai_update_provider(
            "gemini",
            {
                "enabled": True,
                "model": MODEL,
                "models": [MODEL, "gemini-2.5-flash"],
                "timeout_seconds": 60,
            },
        )["ai"]
        gemini = next(p for p in updated["providers"] if p["id"] == "gemini")
        self.assertTrue(gemini["enabled"])
        self.assertEqual(gemini["model"], MODEL)
        self.assertEqual(gemini["models"], [MODEL, "gemini-2.5-flash"])
        self.assertEqual(gemini["timeout_seconds"], 60)
        with self.assertRaises(ValueError):
            self.admin.ai_update_provider("gemini", {"ollama_url": "http://127.0.0.1:11434"})
        with self.assertRaises(ValueError):
            self.admin.ai_update_provider("gemini", {"inconnu": True})
        with self.assertRaises(ValueError):
            self.admin.ai_update_provider("gemini", {"enabled": "oui"})
        with self.assertRaises(AIError):
            self.admin.ai_update_provider("openai", {"base_url": "http://exemple.invalid/v1"})
        with self.assertRaises(AIError):
            self.admin.ai_update_provider("ollama", {"ollama_url": "http://10.0.0.5:11434"})
        with self.assertRaises(AIError):
            self.admin.ai_set_default_provider("inconnu")
        with self.assertRaises(AIError):
            self.admin.ai_update_provider("inconnu", {"enabled": True})

        self.admin.ai_set_default_provider("groq")
        status = self.admin.ai_set_default_provider("gemini")["ai"]
        self.assertEqual(status["default_provider"], "gemini")
        self.assertEqual(status["active"]["reason"], "missing_key")
        status = self.admin.ai_set_key("gemini", GEMINI_KEY)["ai"]
        self.assertTrue(next(p for p in status["providers"] if p["id"] == "gemini")["has_key"])
        self.assertTrue(status["active"]["ready"])
        self.assertNotIn(GEMINI_KEY, json.dumps(status))

        quotas = self.admin.ai_set_quotas({"global_daily": 100, "per_profile_daily": 10})["ai"]["quotas"]
        self.assertEqual(quotas, {"global_daily": 100, "per_profile_daily": 10})
        with self.assertRaises(ValueError):
            self.admin.ai_set_quotas({"inconnu": 1})
        with self.assertRaises(ValueError):
            self.admin.ai_set_quotas({})
        with self.assertRaises(AIError):
            self.admin.ai_set_quotas({"global_daily": -1})

        # Test de connexion hors ligne : refus clair, aucun appel réseau.
        self.online["value"] = False
        probe = self.admin.ai_probe("gemini")
        self.assertFalse(probe["ok"])
        self.assertIn("Hors ligne", probe["message"])
        self.assertFalse(self.admin.ai_probe("inconnu")["ok"])
        self.assertNotIn(GEMINI_KEY, json.dumps(probe, ensure_ascii=False))

        # Métriques techniques expurgées.
        self.core.ai_gateway().record_request(
            profile_id="local",
            provider="gemini",
            ok=False,
            latency_ms=25,
            code="http_error",
            message="api_key=sk-secret-test-0123456789 Authorization: Bearer jeton.masque.123",
            http_status=500,
        )
        metrics = self.admin.ai_metrics(errors_limit=5)
        self.assertEqual(metrics["today"]["total"], 1)
        self.assertEqual(metrics["today"]["errors"], 1)
        self.assertEqual(metrics["recent_errors"][0]["http_status"], 500)
        self.assertEqual(metrics["recent_errors"][0]["code"], "http_error")
        self.assertIn("[masqué]", metrics["recent_errors"][0]["message"])
        self.assertNotIn("sk-secret-test", json.dumps(metrics, ensure_ascii=False))
        self.assertNotIn("jeton.masque", json.dumps(metrics, ensure_ascii=False))
        overview = self.admin.metrics_overview()
        self.assertEqual(overview["runtime"]["profiles"], 1)
        self.assertTrue(overview["runtime"]["owner_configured"])
        self.assertEqual(overview["ai"]["today"]["total"], 1)

        reset = self.admin.ai_reset_metrics()
        self.assertEqual(reset["today"]["total"], 0)
        self.assertEqual(reset["recent_errors"], [])
        deleted = self.admin.ai_delete_key("gemini")["ai"]
        self.assertFalse(next(p for p in deleted["providers"] if p["id"] == "gemini")["has_key"])
        self.assertEqual(deleted["active"]["reason"], "missing_key")

        raw_config = core_config_path(self.root).read_text(encoding="utf-8")
        self.assertNotIn(GEMINI_KEY, raw_config)
        self.assertNotIn("sk-secret-test", raw_config)
        audit = json.dumps(self.admin.list_audit(400), ensure_ascii=False)
        for action in (
            "admin.ai_provider_updated",
            "admin.ai_default_provider_changed",
            "admin.ai_key_updated",
            "admin.ai_key_deleted",
            "admin.ai_quotas_updated",
            "admin.ai_probe",
            "admin.ai_metrics_reset",
        ):
            self.assertIn(action, audit)
        for forbidden in (GEMINI_KEY, "sk-secret-test", "jeton.masque"):
            self.assertNotIn(forbidden, audit)

    def test_services_settings_modules_flags_and_extensions(self) -> None:
        self.enroll_and_login()
        self.reauth()
        services = self.admin.services_status()
        self.assertFalse(services["services"]["cloud_enabled"])
        self.assertEqual(
            services["secrets"], {"cloud_token_saved": False, "cloud_hmac_saved": False}
        )
        with self.assertRaises(ValueError):
            self.admin.update_services({"cloud_enabled": True})
        with self.assertRaises(ValueError):
            self.admin.update_services({"consent": True, "cloud_enabled": True})
        with self.assertRaises(ValueError):
            self.admin.update_services(
                {
                    "hub_url": "https://hub.exemple.invalid",
                    "agent_id": "poste-01",
                    "consent": True,
                    "cloud_enabled": True,
                }
            )
        with self.assertRaises(ValueError):
            self.admin.update_services({"hub_url": "ftp://hub.exemple.invalid"})
        with self.assertRaises(ValueError):
            self.admin.update_services({"hub_url": "https://user:pass@hub.exemple.invalid"})
        with self.assertRaises(ValueError):
            self.admin.update_services({"agent_id": "poste 01"})
        with self.assertRaises(ValueError):
            self.admin.update_services({"update_repo": "pas-un-depot"})
        with self.assertRaises(ValueError):
            self.admin.update_services({"inconnu": True})

        token_value = "jeton-hub-secret-0123456789"
        hmac_value = "hmac-hub-secret-9876543210"
        self.admin.set_secret("cloud.token", token_value)
        self.admin.set_secret("cloud.hmac_secret", hmac_value)
        enabled = self.admin.update_services(
            {
                "hub_url": "https://hub.exemple.invalid",
                "agent_id": "poste-01",
                "update_repo": "proprietaire/depot",
                "consent": True,
                "cloud_enabled": True,
            }
        )
        self.assertTrue(enabled["services"]["cloud_enabled"])
        self.assertEqual(enabled["services"]["hub_url"], "https://hub.exemple.invalid")
        self.assertEqual(enabled["services"]["agent_id"], "poste-01")
        self.assertEqual(enabled["services"]["update_repo"], "proprietaire/depot")
        self.assertTrue(enabled["secrets"]["cloud_token_saved"])
        self.assertTrue(enabled["secrets"]["cloud_hmac_saved"])
        serialized = json.dumps(enabled, ensure_ascii=False)
        self.assertNotIn(token_value, serialized)
        self.assertNotIn(hmac_value, serialized)
        with self.assertRaises(ValueError):
            self.admin.update_services({"consent": False})
        disabled = self.admin.update_services({"cloud_enabled": False, "consent": False})
        self.assertFalse(disabled["services"]["cloud_enabled"])

        settings = self.admin.get_global_settings()
        self.assertEqual(settings["settings"]["default_profile"], "local")
        self.assertEqual(settings["settings"]["log_retention_days"], 30)
        with self.assertRaises(ValueError):
            self.admin.update_global_settings({"default_profile": "absent"})
        with self.assertRaises(ValueError):
            self.admin.update_global_settings({"log_retention_days": 0})
        with self.assertRaises(ValueError):
            self.admin.update_global_settings({"inconnu": True})
        updated = self.admin.update_global_settings(
            {"log_retention_days": 60, "auto_update_check": True}
        )
        self.assertEqual(updated["settings"]["log_retention_days"], 60)
        self.assertTrue(updated["settings"]["auto_update_check"])

        modules = self.admin.list_modules()
        self.assertEqual(len(modules["modules"]), 11)
        self.assertTrue(all(m["applied"] is False for m in modules["modules"]))
        with self.assertRaises(ValueError):
            self.admin.set_module_enabled("inconnu", True)
        with self.assertRaises(ValueError):
            self.admin.set_module_enabled("pc_monitor", "oui")
        listed = self.admin.set_module_enabled("pc_monitor", False)
        self.assertFalse(next(m for m in listed["modules"] if m["id"] == "pc_monitor")["enabled"])
        self.assertTrue(next(m for m in listed["modules"] if m["id"] == "core")["enabled"])

        flags = self.admin.set_flag("ui.compact", True)
        self.assertTrue(flags["flags"]["ui.compact"])
        with self.assertRaises(ValueError):
            self.admin.set_flag("admin.inject", True)
        with self.assertRaises(ValueError):
            self.admin.set_flag("X", True)
        with self.assertRaises(ValueError):
            self.admin.set_flag("ui.compact", "oui")

        self.assertEqual(self.admin.list_extensions()["extensions"], [])
        with self.assertRaises(ValueError):
            self.admin.save_extension({"id": "Bad ID", "name": "X"})
        with self.assertRaises(ValueError):
            self.admin.save_extension({"id": "ext.x", "name": "X", "version": "v1"})
        with self.assertRaises(ValueError):
            self.admin.save_extension({"id": "ext.x", "name": "X", "permissions": ["hack"]})
        with self.assertRaises(ValueError):
            self.admin.save_extension({"id": "ext.x", "name": "X", "enabled": "oui"})
        saved = self.admin.save_extension(
            {
                "id": "ext.demo",
                "name": "Démo",
                "version": "1.0.0",
                "description": "Extension de test",
                "enabled": True,
                "permissions": ["files.read", "files.delete", "programs.execute"],
            }
        )
        extension = saved["extensions"][0]
        self.assertEqual(extension["id"], "ext.demo")
        self.assertEqual(extension["permissions"], ["files.read"])
        self.assertFalse(extension["signed"])
        with self.assertRaises(ValueError):
            self.admin.delete_extension("Bad ID")
        self.assertEqual(self.admin.delete_extension("ext.demo")["extensions"], [])

        persisted = GlobalConfigStore(core_config_path(self.root)).load()
        self.assertEqual(persisted["settings"]["log_retention_days"], 60)
        self.assertFalse(persisted["modules"]["pc_monitor"]["enabled"])
        self.assertTrue(persisted["feature_flags"]["ui.compact"])
        self.assertEqual(persisted["services"]["agent_id"], "poste-01")
        raw = core_config_path(self.root).read_text(encoding="utf-8")
        self.assertNotIn(token_value, raw)
        self.assertNotIn(hmac_value, raw)

    def test_database_operations_are_framed_and_redacted(self) -> None:
        self.enroll_and_login()
        self.reauth()
        self.admin.ai_set_key("gemini", GEMINI_KEY)
        token_value = "jeton-db-secret-0123456789"
        self.admin.set_secret("cloud.token", token_value)
        runtime, _user = self.open_user("local")
        # Ferme la base du profil avant les opérations de maintenance.
        runtime.stop()

        status = self.admin.database_status()
        self.assertTrue(status["core"]["exists"])
        self.assertTrue(status["core"]["integrity"]["ok"])
        self.assertEqual(status["core"]["integrity"]["result"], "ok")
        local = next(p for p in status["profiles"] if p["profile_id"] == "local")
        self.assertTrue(local["exists"])
        self.assertTrue(local["integrity"]["ok"])
        self.assertEqual(self.admin.database_integrity()["core"]["integrity"]["result"], "ok")

        tables = self.admin.database_tables()
        table_map = {t["table"]: t for t in tables["tables"]}
        self.assertEqual(
            set(table_map), {"admin_owner", "permission_ceilings", "recovery_codes", "admin_audit"}
        )
        self.assertEqual(table_map["admin_owner"]["rows"], 1)
        rows = self.admin.database_rows("admin_audit", limit=5, offset=0)
        self.assertTrue(rows["rows"])
        self.assertNotIn(GEMINI_KEY, json.dumps(rows, ensure_ascii=False))
        self.assertNotIn(token_value, json.dumps(rows, ensure_ascii=False))
        for bad_table in ("sqlite_master", "admin_audit; DROP TABLE admin_owner", "", "secrets"):
            with self.assertRaises(ValueError):
                self.admin.database_rows(bad_table)

        backup = self.admin.database_backup()
        self.assertTrue(backup["ok"])
        self.assertGreaterEqual(backup["stored"], 2)
        labels = {f["label"] for f in backup["files"]}
        self.assertIn("core", labels)
        self.assertIn("profile-local", labels)
        for item in backup["files"]:
            self.assertTrue((self.root / "backups" / item["name"]).is_file())

        vacuum = self.admin.database_vacuum()
        self.assertTrue(all(r["ok"] for r in vacuum["results"]))

        export = self.admin.database_export()
        export_path = self.root / "exports" / export["name"]
        self.assertTrue(export_path.is_file())
        exported = json.loads(export_path.read_text(encoding="utf-8"))
        self.assertEqual(set(exported.keys()) & {"global_config", "core_tables", "profiles"}, {"global_config", "core_tables", "profiles"})
        text = export_path.read_text(encoding="utf-8")
        for forbidden in (GEMINI_KEY, token_value, self.secret, "identity.totp"):
            self.assertNotIn(forbidden, text)
        self.assertIn("expurg", exported["note"].lower())
        with self.assertRaises(ValueError):
            self.admin.import_legacy_agent(legacy_dir=str(self.root / "absent"))

        audit = json.dumps(self.admin.list_audit(400), ensure_ascii=False)
        for action in (
            "admin.database_backup",
            "admin.database_vacuum",
            "admin.database_export",
        ):
            self.assertIn(action, audit)

    def test_audit_technical_logs_and_update_framing(self) -> None:
        self.enroll_and_login()
        self.reauth()
        core_logs = self.root / "core" / "logs"
        core_logs.mkdir(parents=True, exist_ok=True)
        (core_logs / "nemesis.log").write_text(
            "\n".join(
                [
                    "INFO démarrage normal",
                    "DEBUG Authorization: Bearer SECRETTOKEN123456",
                    "ERROR api_key=sk-log-secret-0123456789 refusée",
                ]
            ),
            encoding="utf-8",
        )
        logs = self.admin.list_technical_logs(limit=20, source="core")
        self.assertIn("nemesis.log", logs["files"])
        serialized = json.dumps(logs, ensure_ascii=False)
        self.assertNotIn("SECRETTOKEN123456", serialized)
        self.assertNotIn("sk-log-secret", serialized)
        self.assertIn("[masqué]", serialized)
        with self.assertRaises(ValueError):
            self.admin.list_technical_logs(source="inconnu")
        profile_logs = self.admin.list_technical_logs(limit=20, source="profiles")
        self.assertEqual(profile_logs["source"], "profiles")

        updates = self.admin.updates_status()
        self.assertEqual(updates["current_version"], __version__)
        self.assertTrue(updates["check_updates"])
        self.admin.update_services({"check_updates": False})
        with self.assertRaises(ValueError):
            self.admin.check_updates()
        self.admin.update_services({"check_updates": True, "update_repo": "proprietaire/depot"})
        updates = self.admin.updates_status()
        self.assertTrue(updates["check_updates"])
        self.assertEqual(updates["update_repo"], "proprietaire/depot")
        with self.assertRaises(ValueError):
            self.admin.download_update()

        # Mise à jour annoncée sans empreinte SHA-256 publiée : téléchargement refusé avant tout réseau.
        self.admin._service._latest_update = {
            "latest_version": "9.9.9",
            "update_available": True,
            "installer": {"name": "NEMESIS-setup-9.9.9.exe", "url": "https://exemple.invalid/setup.exe"},
            "checksums": {},
        }
        with mock.patch("nemesis.admin.service.httpx.Client", side_effect=AssertionError("réseau interdit")):
            with self.assertRaises(ValueError) as ctx:
                self.admin.download_update()
            self.assertIn("SHA-256", str(ctx.exception))
            self.assertIn("check_updates", json.dumps(self.admin.updates_status()))

    def test_change_password_and_recovery_flows(self) -> None:
        self.enroll_and_login()
        # Mauvais mot de passe actuel : refusé, la session reste active.
        with self.assertRaises(AuthError):
            self.admin.change_password(OWNER_PASSWORD_2, OWNER_PASSWORD_2, self.next_code())
        self.assertTrue(self.admin.session_status()["authenticated"])
        changed = self.admin.change_password(OWNER_PASSWORD, OWNER_PASSWORD_2, self.next_code())
        self.assertTrue(changed["ok"])
        self.assertGreaterEqual(changed["sessions_revoked"], 1)
        self.assertFalse(changed["authenticated"])
        self.assertNotIn("token", json.dumps(changed, ensure_ascii=False))
        self.assertFalse(self.admin.session_status()["authenticated"])
        with self.assertRaises(AuthenticationRequired):
            self.admin.ai_status()

        code = self.next_code()
        with self.assertRaises(AuthError):
            self.admin.login(OWNER, OWNER_PASSWORD, code)
        login = self.login(OWNER_PASSWORD_2)
        self.assertTrue(login["ok"])
        self.assertNotIn("token", json.dumps(login, ensure_ascii=False))

        self.admin.logout()
        self.assertFalse(self.admin.session_status()["authenticated"])
        recovery_code = self.codes[0]
        recovered = self.admin.recover(recovery_code, OWNER_PASSWORD)
        self.assertTrue(recovered["ok"])
        self.assertTrue(recovered["requires_enrollment"])
        self.assertFalse(recovered["authenticated"])
        self.assertNotIn("token", recovered)
        self.assertNotEqual(recovered["totp_secret"], self.secret)
        self.assertEqual(len(recovered["recovery_codes"]), 10)
        with self.assertRaises(AuthError):
            self.admin.recover(recovery_code, OWNER_PASSWORD)  # code à usage unique

        new_secret = recovered["totp_secret"]
        self.secret = new_secret
        self.clock.advance(30)
        confirmed = self.admin.confirm_enrollment(totp.totp_at(new_secret, self.clock.t))
        self.assertTrue(confirmed["confirmed"])
        login = self.login(OWNER_PASSWORD)
        self.assertTrue(login["ok"])
        # La récupération émet une nouvelle série complète de 10 codes à usage unique.
        self.assertEqual(login["user"]["recovery_codes_remaining"], 10)


class UserAiGatewayFlowTests(BridgeTestCase):
    def test_user_ai_unavailable_without_provider_is_structured_and_leak_free(self) -> None:
        runtime, user = self.open_user()
        self.set_network(runtime, True)
        user.set_permission("ai.external", "allowed")
        user.set_permission("network.access", "allowed")
        ai = user.ai_status()
        self.assertFalse(ai["available"])
        self.assertEqual(ai["provider"], "none")
        self.assertEqual(ai["reason"], "no_provider")
        self.assertIn("administrateur", ai["message"])
        chat = user.ai_chat("Bonjour", explicit_consent=True)
        self.assertEqual(set(chat.keys()), {"ok", "error"})
        self.assertFalse(chat["ok"])
        self.assertIn("administrateur", chat["error"])
        rule = user.ai_generate_rule("Trier les PDF", explicit_consent=True)
        self.assertFalse(rule["ok"])
        self.assertTrue(rule["error"])
        for payload in (ai, chat, rule, user.get_state(), user.get_bootstrap(), user.services_status()):
            keys = collect_keys(payload)
            self.assertFalse(keys & FORBIDDEN_KEYS, keys & FORBIDDEN_KEYS)
            self.assertNotIn("gemini", json.dumps(payload, ensure_ascii=False).lower())
        for path in (
            core_config_path(self.root),
            core_secrets_path(self.root),
            core_db_path(self.root),
            core_ai_metrics_path(self.root),
        ):
            self.assertFalse(path.exists(), str(path))

    def test_external_ai_permissions_consent_notice_history_and_no_leak(self) -> None:
        self.enroll_and_login()
        self.reauth()
        self.configure_gemini()
        runtime, user = self.open_user()
        self.set_network(runtime, True)

        ai = user.ai_status()
        self.assertFalse(ai["available"])
        self.assertEqual(ai["reason"], "permission_denied")
        user.set_permission("ai.external", "allowed")
        self.assertEqual(user.ai_status()["reason"], "permission_denied")
        user.set_permission("network.access", "allowed")
        ai = user.ai_status()
        self.assertTrue(ai["available"])
        self.assertEqual(ai["provider"], "gemini")
        self.assertTrue(ai["external"])
        self.assertEqual(ai["provider_label"], "Google Gemini (distant)")
        self.assertTrue(ai["needs_consent"])
        self.assertFalse(ai["consent_acknowledged"])
        self.assertIn(ai["provider_label"], ai["disclosure"])

        no_confirm = user.ai_chat("Bonjour", explicit_consent=False)
        self.assertFalse(no_confirm["ok"])
        self.assertIn("Confirmation explicite", no_confirm["error"])
        no_consent = user.ai_chat("Bonjour", explicit_consent=True)
        self.assertFalse(no_consent["ok"])
        self.assertIn("Consentement", no_consent["error"])

        prefs = user.ai_set_preferences({"consent": True, "memory_enabled": True})
        self.assertTrue(prefs["ok"])
        self.assertTrue(prefs["ai"]["consent_acknowledged"])
        self.assertFalse(prefs["ai"]["needs_consent"])

        calls = []

        def fake_complete(provider, messages):
            calls.append((provider, list(messages)))
            if any("générateur de règles" in str(m.get("content", "")) for m in messages):
                return RULE_JSON
            return "Réponse IA de test"

        core_gateway = self.core.ai_gateway()
        core_gateway._complete_provider = fake_complete
        out = user.ai_chat("Explique-moi ce fichier", explicit_consent=True)
        self.assertEqual(
            set(out.keys()), {"ok", "provider", "enabled", "content", "external", "external_notice"}
        )
        self.assertTrue(out["ok"])
        self.assertEqual(out["provider"], "gemini")
        self.assertEqual(out["content"], "Réponse IA de test")
        self.assertTrue(out["external"])
        self.assertTrue(out["external_notice"])
        self.assertEqual(len(calls), 1)
        provider, messages = calls[0]
        self.assertEqual(provider, "gemini")
        self.assertEqual(messages[-1], {"role": "user", "content": "Explique-moi ce fichier"})

        # Mémoire de conversation personnelle (dans le profil uniquement).
        user.ai_chat("Deuxième question", explicit_consent=True)
        self.assertEqual(len(calls), 2)
        second_messages = calls[1][1]
        contents = [m["content"] for m in second_messages]
        self.assertIn("Explique-moi ce fichier", contents)
        self.assertIn("Réponse IA de test", contents)
        ai = user.ai_status()
        self.assertEqual(len(ai["history"]), 4)
        self.assertEqual([h["role"] for h in ai["history"]], ["user", "assistant", "user", "assistant"])
        self.assertEqual(user.ai_clear_memory(), {"ok": True})
        self.assertEqual(user.ai_status()["history"], [])

        rule = user.ai_generate_rule("Trier les PDF", explicit_consent=True)
        self.assertTrue(rule["ok"])
        self.assertTrue(rule["valid"])
        self.assertEqual(rule["provider"], "gemini")

        responses = [
            ai,
            out,
            rule,
            prefs,
            user.get_state(),
            user.get_bootstrap(),
            user.get_dashboard(),
            user.services_status(),
            user.get_about(),
        ]
        for payload in responses:
            serialized = json.dumps(payload, ensure_ascii=False)
            for forbidden in (
                GEMINI_KEY,
                MODEL,
                "generativelanguage",
                "global_daily",
                "per_profile_daily",
                "api_key",
                "ollama_url",
                "hub_url",
                "update_repo",
            ):
                self.assertNotIn(forbidden, serialized)
            keys = collect_keys(payload)
            self.assertFalse(keys & FORBIDDEN_KEYS, keys & FORBIDDEN_KEYS)

        # Aucun secret, modèle ou URL du fournisseur global n'est écrit dans le profil.
        profile = profile_dir("local", self.root)
        self.assertFalse((profile / "secrets.json").exists())
        for path in profile.rglob("*"):
            if path.is_file():
                raw = path.read_bytes()
                for forbidden in (GEMINI_KEY, MODEL, "generativelanguage"):
                    self.assertNotIn(forbidden.encode("utf-8"), raw, str(path))
        profile_config = json.loads((profile / "config.json").read_text(encoding="utf-8"))
        self.assertNotIn("api_key", profile_config.get("ai", {}))
        self.assertNotIn(MODEL, json.dumps(profile_config))

    def test_ollama_local_works_without_external_permission_or_consent(self) -> None:
        self.enroll_and_login()
        self.reauth()
        self.configure_ollama()
        runtime, user = self.open_user()
        self.set_network(runtime, False)

        ai = user.ai_status()
        self.assertTrue(ai["available"])
        self.assertEqual(ai["provider"], "ollama")
        self.assertFalse(ai["external"])
        self.assertFalse(ai["needs_consent"])
        self.assertIsNone(ai["reason"])
        self.assertIn("localement", ai["disclosure"])
        self.assertFalse(ai["network"]["online"])

        calls = []

        def fake_complete(provider, messages):
            calls.append(provider)
            if any("générateur de règles" in str(m.get("content", "")) for m in messages):
                return RULE_JSON
            return "Réponse locale"

        self.core.ai_gateway()._complete_provider = fake_complete
        out = user.ai_chat("Bonjour", explicit_consent=True)
        self.assertTrue(out["ok"])
        self.assertEqual(out["content"], "Réponse locale")
        self.assertFalse(out["external"])
        self.assertEqual(out["external_notice"], "")
        self.assertEqual(out["provider"], "ollama")
        self.assertEqual(calls, ["ollama"])
        rule = user.ai_generate_rule("Trier les PDF", explicit_consent=True)
        self.assertTrue(rule["ok"])
        self.assertTrue(rule["valid"])
        self.assertEqual(calls, ["ollama", "ollama"])

        self.assertTrue(user.ai_set_preferences({"memory_enabled": True})["ok"])
        for forged in (
            {"provider": "openai"},
            {"model": "gpt-x"},
            {"api_key": "sk-evil"},
            {"ollama_url": "http://evil.invalid"},
            {"consent": "oui"},
        ):
            with self.assertRaises(ValueError):
                user.ai_set_preferences(forged)

    def test_offline_quota_exceeded_and_profile_isolation(self) -> None:
        self.enroll_and_login()
        self.reauth()
        self.configure_gemini(quotas={"per_profile_daily": 1, "global_daily": 0})
        runtime, user = self.open_user("local")
        runtime_b, user_b = self.open_user("travail")
        for rt, bridge in ((runtime, user), (runtime_b, user_b)):
            self.set_network(rt, True)
            bridge.set_permission("ai.external", "allowed")
            bridge.set_permission("network.access", "allowed")
            bridge.ai_set_preferences({"consent": True})
        self.assertTrue(user.ai_status()["available"])
        self.assertTrue(user_b.ai_status()["available"])

        calls = []

        def fake_complete(provider, messages):
            calls.append(provider)
            return "ok"

        self.core.ai_gateway()._complete_provider = fake_complete
        first = user.ai_chat("Premier message", explicit_consent=True)
        self.assertTrue(first["ok"])
        self.assertEqual(len(calls), 1)
        blocked = user.ai_chat("Second message", explicit_consent=True)
        self.assertFalse(blocked["ok"])
        self.assertIn("limite quotidienne", blocked["error"])
        self.assertEqual(len(calls), 1)
        local_status = user.ai_status()
        self.assertFalse(local_status["available"])
        self.assertEqual(local_status["reason"], "quota_exceeded")

        # Le quota est propre au profil : "travail" n'est pas bloqué par "local".
        other = user_b.ai_chat("Message du second profil", explicit_consent=True)
        self.assertTrue(other["ok"])
        self.assertEqual(len(calls), 2)

        # Quota global atteint (2 requêtes aujourd'hui) : tous les profils sont bloqués.
        self.admin.ai_set_quotas({"global_daily": 2, "per_profile_daily": 1})
        self.assertEqual(user_b.ai_status()["reason"], "quota_exceeded")
        third = user_b.ai_chat("Encore un message", explicit_consent=True)
        self.assertFalse(third["ok"])
        self.assertEqual(len(calls), 2)

        # Hors ligne : refus clair avant tout appel fournisseur.
        self.admin.ai_set_quotas({"global_daily": 0, "per_profile_daily": 0})
        self.assertTrue(user.ai_status()["available"])
        self.set_network(runtime, False)
        offline = user.ai_status()
        self.assertFalse(offline["available"])
        self.assertEqual(offline["reason"], "offline")
        self.assertIn("Hors ligne", offline["message"])
        refused = user.ai_chat("Message hors ligne", explicit_consent=True)
        self.assertFalse(refused["ok"])
        self.assertIn("Hors ligne", refused["error"])
        self.assertEqual(len(calls), 2)

        # Activation en ligne rétablie.
        self.set_network(runtime, True)
        self.admin.ai_reset_metrics()
        self.assertTrue(user.ai_status()["available"])

    def test_ai_failures_redacted_and_admin_isolated(self) -> None:
        self.enroll_and_login()
        self.reauth()
        self.configure_gemini()
        runtime, user = self.open_user()
        self.set_network(runtime, True)
        user.set_permission("ai.external", "allowed")
        user.set_permission("network.access", "allowed")
        user.ai_set_preferences({"consent": True})

        def failing(provider, messages):
            exc = AIError("Le service d'intelligence artificielle est temporairement indisponible.")
            exc.code = "http_error"
            exc.detail = "api_key=sk-FUITE-SECRETE-0123456789 Authorization: Bearer topsecret.token.123"
            exc.http_status = 502
            raise exc

        self.core.ai_gateway()._complete_provider = failing
        out = user.ai_chat("Bonjour", explicit_consent=True)
        self.assertFalse(out["ok"])
        self.assertIn("indisponible", out["error"])
        self.assertNotIn("sk-FUITE", json.dumps(out, ensure_ascii=False))
        self.assertNotIn("topsecret", json.dumps(out, ensure_ascii=False))

        metrics = self.admin.ai_metrics()
        self.assertEqual(metrics["today"]["total"], 1)
        self.assertEqual(metrics["today"]["errors"], 1)
        error = metrics["recent_errors"][0]
        self.assertEqual(error["code"], "http_error")
        self.assertEqual(error["http_status"], 502)
        self.assertEqual(error["profile"], "local")
        self.assertEqual(error["provider"], "gemini")
        self.assertIn("[masqué]", error["message"])
        serialized_metrics = json.dumps(metrics, ensure_ascii=False)
        self.assertNotIn("sk-FUITE", serialized_metrics)
        self.assertNotIn("topsecret", serialized_metrics)

        audit = json.dumps(self.admin.list_audit(400), ensure_ascii=False)
        self.assertNotIn("sk-FUITE", audit)
        self.assertNotIn(GEMINI_KEY, audit)
        for payload in (
            user.get_state(),
            user.get_bootstrap(),
            user.get_dashboard(),
            user.services_status(),
            user.ai_status(),
        ):
            serialized = json.dumps(payload, ensure_ascii=False)
            for forbidden in (GEMINI_KEY, MODEL, "sk-FUITE", "topsecret", "global_daily"):
                self.assertNotIn(forbidden, serialized)
            keys = collect_keys(payload)
            self.assertFalse(keys & FORBIDDEN_KEYS, keys & FORBIDDEN_KEYS)

    def test_migrated_profile_ai_config_is_ignored_in_gateway_mode(self) -> None:
        self.enroll_and_login()
        self.reauth()
        self.configure_ollama()
        runtime, user = self.open_user()
        profile = profile_dir("local", self.root)
        runtime.stop()

        # Simule un profil migré v1.0 contenant un ancien fournisseur/clé/URL.
        config_path = profile / "config.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["ai"] = {
            "provider": "openai",
            "model": "gpt-hell",
            "ollama_url": "http://evil.invalid:9999",
            "consent_acknowledged": False,
            "memory_enabled": False,
        }
        config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")

        runtime2, user2 = self.open_user()
        self.set_network(runtime2, True)
        ai = user2.ai_status()
        self.assertEqual(ai["provider"], "ollama")
        # Ollama local reste disponible même hors ligne ; l'ancien fournisseur openai est ignoré.
        self.assertTrue(ai["available"])
        self.assertIsNone(ai["reason"])
        self.assertFalse(ai["external"])
        state = user2.get_state()
        self.assertEqual(
            set(state["config"]["ai"].keys()), {"consent_acknowledged", "memory_enabled"}
        )
        self.assertNotIn("provider", state["config"]["ai"])
        self.assertNotIn("gpt-hell", json.dumps(state, ensure_ascii=False))
        self.assertNotIn("evil.invalid", json.dumps(state, ensure_ascii=False))

        calls = []
        self.core.ai_gateway()._complete_provider = lambda provider, messages: (calls.append(provider), "ok")[1]
        out = user2.ai_chat("Bonjour", explicit_consent=True)
        self.assertTrue(out["ok"])
        self.assertEqual(calls, ["ollama"])
        # Aucune clé IA n'est écrite ni utilisée depuis le profil migré.
        self.assertFalse((profile / "secrets.json").exists())
        self.assertNotIn("api_key", json.dumps(state["config"]["ai"]))


if __name__ == "__main__":
    unittest.main()
