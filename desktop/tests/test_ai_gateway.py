from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))
TESTS_ROOT = Path(__file__).resolve().parent
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from test_identity import FakeClock, MemorySecrets

from nemesis.ai.gateway import AIGateway
from nemesis.ai.providers import AIError
from nemesis.core.global_config import GlobalConfigStore


class AIGatewayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.config_path = self.root / "core" / "config.json"
        self.metrics_path = self.root / "core" / "ai_metrics.json"
        self.store = GlobalConfigStore(self.config_path)
        self.secrets = MemorySecrets()
        self.clock = FakeClock()
        self.online = {"value": True}
        self.gateway = self.make_gateway()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def make_gateway(self) -> AIGateway:
        return AIGateway(
            self.store,
            self.secrets,
            self.metrics_path,
            network_checker=lambda: self.online["value"],
            now=self.clock,
        )

    # ------------------------------------------------------------------ lecture seule
    def test_reads_never_create_files(self) -> None:
        status = self.gateway.admin_status()
        self.assertEqual(status["default_provider"], "none")
        self.assertEqual({p["id"] for p in status["providers"]}, {"gemini", "groq", "openai", "ollama"})
        for provider in status["providers"]:
            self.assertFalse(provider["has_key"])
            self.assertFalse(provider["enabled"])
        active = self.gateway.active_provider()
        self.assertEqual(active["provider"], "none")
        self.assertFalse(active["configured"])
        self.assertFalse(active["ready"])
        self.assertTrue(self.gateway.quota_status("local")["allowed"])
        summary = self.gateway.metrics_summary()
        self.assertEqual(summary["today"]["total"], 0)
        self.assertFalse(self.config_path.exists())
        self.assertFalse(self.metrics_path.exists())
        self.assertEqual(self.secrets.data, {})

    # ------------------------------------------------------------------ configuration fournisseurs
    def test_provider_updates_and_validation(self) -> None:
        status = self.gateway.update_provider("gemini", enabled=True, model="gemini-2.0-flash")
        gemini = next(p for p in status["providers"] if p["id"] == "gemini")
        self.assertTrue(gemini["enabled"])
        self.assertEqual(gemini["model"], "gemini-2.0-flash")
        self.assertIn("gemini-2.0-flash", gemini["models"])
        # Gemini devient le fournisseur par défaut mais n'est pas prêt sans clé.
        self.assertEqual(status["default_provider"], "gemini")
        self.assertEqual(status["active"]["reason"], "missing_key")
        self.assertFalse(status["active"]["ready"])

        with self.assertRaises(AIError):
            self.gateway.update_provider("inconnu", enabled=True)
        with self.assertRaises(AIError):
            self.gateway.update_provider("gemini", base_url="https://exemple.invalid/v1")
        with self.assertRaises(AIError):
            self.gateway.update_provider("openai", base_url="http://exemple.invalid/v1")
        with self.assertRaises(AIError):
            self.gateway.update_provider("openai", base_url="https://user:pass@exemple.invalid/v1")
        with self.assertRaises(AIError):
            self.gateway.update_provider("ollama", base_url="http://192.168.1.20:11434")
        with self.assertRaises(AIError):
            self.gateway.update_provider("ollama", base_url="https://exemple.invalid")
        with self.assertRaises(AIError):
            self.gateway.update_provider("ollama", base_url="ftp://127.0.0.1:11434")
        with self.assertRaises(AIError):
            self.gateway.update_provider("openai", model="modele avec espace")
        with self.assertRaises(AIError):
            self.gateway.update_provider("openai", timeout_seconds=2)
        with self.assertRaises(AIError):
            self.gateway.update_provider("openai", timeout_seconds=301)
        with self.assertRaises(AIError):
            self.gateway.set_default_provider("inconnu")
        # OpenAI-compatible : HTTPS accepté, Ollama : localhost uniquement.
        self.gateway.update_provider("openai", base_url="https://openrouter.ai/api/v1", timeout_seconds=45)
        self.gateway.update_provider("ollama", base_url="http://localhost:11434")
        status = self.gateway.admin_status()
        openai = next(p for p in status["providers"] if p["id"] == "openai")
        ollama = next(p for p in status["providers"] if p["id"] == "ollama")
        self.assertEqual(openai["base_url"], "https://openrouter.ai/api/v1")
        self.assertEqual(openai["timeout_seconds"], 45)
        self.assertEqual(ollama["base_url"], "http://localhost:11434")
        self.gateway.set_default_provider("none")
        self.assertEqual(self.gateway.active_provider()["provider"], "none")

    def test_keys_only_in_secret_store_never_in_config(self) -> None:
        self.gateway.update_provider("gemini", enabled=True)
        self.gateway.set_default_provider("gemini")
        secret_key = "AIza-cle-test-tres-secrete-123456"
        status = self.gateway.set_key("gemini", secret_key)
        gemini = next(p for p in status["providers"] if p["id"] == "gemini")
        self.assertTrue(gemini["has_key"])
        self.assertTrue(status["active"]["ready"])
        self.assertEqual(self.secrets.get("ai.key.gemini"), secret_key)
        raw_config = self.config_path.read_text(encoding="utf-8")
        self.assertNotIn(secret_key, raw_config)
        self.assertNotIn("ai.key.", raw_config)
        self.assertNotIn(secret_key, json.dumps(status))

        with self.assertRaises(AIError):
            self.gateway.set_key("ollama", "cle-interdite")
        with self.assertRaises(AIError):
            self.gateway.set_key("gemini", "")
        with self.assertRaises(AIError):
            self.gateway.set_key("gemini", "cle avec espace")
        with self.assertRaises(AIError):
            self.gateway.delete_key("ollama")

        status = self.gateway.delete_key("gemini")
        gemini = next(p for p in status["providers"] if p["id"] == "gemini")
        self.assertFalse(gemini["has_key"])
        self.assertIsNone(self.secrets.get("ai.key.gemini"))
        self.assertFalse(status["active"]["ready"])
        self.assertEqual(status["active"]["reason"], "missing_key")

    # ------------------------------------------------------------------ quotas avant appel réseau
    def test_quotas_block_before_any_provider_call(self) -> None:
        self.gateway.update_provider("ollama", enabled=True, model="llama3.2")
        self.gateway.set_default_provider("ollama")
        self.gateway.set_quotas(per_profile_daily=1, global_daily=2)
        self.gateway.record_request("local", "ollama", ok=True, latency_ms=10)
        with mock.patch.object(self.gateway, "_complete_provider", return_value="reponse") as provider:
            with self.assertRaises(AIError) as ctx:
                self.gateway.invoke("ollama", [{"role": "user", "content": "x"}], profile_id="local")
            self.assertEqual(getattr(ctx.exception, "code", None), "quota_profile")
            provider.assert_not_called()
            # Un autre profil reste autorisé par son propre quota.
            content = self.gateway.invoke("ollama", [{"role": "user", "content": "x"}], profile_id="travail")
            self.assertEqual(content, "reponse")
            self.assertEqual(provider.call_count, 1)
        # Quota global atteint (2 requêtes au total aujourd'hui) : tous les profils sont bloqués.
        with mock.patch.object(
            self.gateway, "_complete_provider", side_effect=AssertionError("appel réseau interdit")
        ) as provider:
            with self.assertRaises(AIError) as ctx:
                self.gateway.invoke("ollama", [{"role": "user", "content": "x"}], profile_id="autre")
            self.assertEqual(getattr(ctx.exception, "code", None), "quota_global")
            provider.assert_not_called()
        summary = self.gateway.metrics_summary()
        self.assertEqual(summary["today"]["total"], 2)
        self.assertEqual(summary["today"]["by_profile"], {"local": 1, "travail": 1})
        self.assertEqual(summary["providers"]["ollama"]["success"], 2)

    # ------------------------------------------------------------------ métriques expurgées et atomiques
    def test_metrics_are_redacted_persistent_and_resettable(self) -> None:
        self.gateway.update_provider("openai", enabled=True)
        self.gateway.set_default_provider("openai")
        self.gateway.set_key("openai", "sk-cle-secrete-0123456789")
        with mock.patch.object(
            self.gateway,
            "_complete_provider",
            side_effect=AIError("api_key=sk-autre-secret-987654321 Authorization: Bearer abc.def.ghi"),
        ):
            with self.assertRaises(AIError):
                self.gateway.invoke("openai", [{"role": "user", "content": "secret"}], profile_id="local")

        raw_metrics = self.metrics_path.read_text(encoding="utf-8")
        self.assertNotIn("sk-autre-secret-987654321", raw_metrics)
        self.assertNotIn("abc.def.ghi", raw_metrics)
        self.assertFalse(self.metrics_path.with_suffix(".json.tmp").exists())

        summary = self.gateway.metrics_summary()
        self.assertEqual(summary["today"]["errors"], 1)
        self.assertEqual(summary["today"]["total"], 1)
        error = summary["recent_errors"][0]
        self.assertEqual(error["provider"], "openai")
        self.assertEqual(error["profile"], "local")
        self.assertEqual(error["code"], "error")
        self.assertIn("[masqué]", error["message"])
        self.assertNotIn("sk-autre", error["message"])

        # Persistance relue par une nouvelle instance (équivalent redémarrage CORE).
        other = self.make_gateway()
        self.assertEqual(other.metrics_summary()["today"]["total"], 1)
        self.assertNotIn("sk-autre-secret", json.dumps(other.metrics_summary()))

        other.reset_metrics()
        self.assertEqual(other.metrics_summary()["today"]["total"], 0)
        self.assertEqual(other.metrics_summary()["recent_errors"], [])
        self.assertEqual(json.loads(self.metrics_path.read_text(encoding="utf-8"))["recent_errors"], [])
        self.assertFalse(self.config_path.read_text(encoding="utf-8").count("sk-"))
        self.assertNotIn("sk-", json.dumps(self.gateway.admin_status()))

    # ------------------------------------------------------------------ probe sans réseau
    def test_probe_handles_none_missing_key_and_offline(self) -> None:
        none_probe = self.gateway.probe("none")
        self.assertTrue(none_probe["ok"])
        unknown = self.gateway.probe("inconnu")
        self.assertFalse(unknown["ok"])
        missing = self.gateway.probe("gemini")
        self.assertFalse(missing["ok"])
        self.assertIn("clé API", missing["message"])
        # Clé présente mais hors ligne : aucun appel distant n'est tenté.
        self.gateway.set_key("gemini", "AIza-cle-probe-123456789")
        self.online["value"] = False
        offline = self.gateway.probe("gemini")
        self.assertFalse(offline["ok"])
        self.assertIn("Hors ligne", offline["message"])


if __name__ == "__main__":
    unittest.main()
