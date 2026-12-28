"""Fiabilité de la 1.3.3 (lot 3) : identité des PC, pannes réseau, fournisseurs d'IA."""
from __future__ import annotations

import json
import logging
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

import httpx

TESTS_ROOT = Path(__file__).resolve().parent
for entry in (TESTS_ROOT.parent, TESTS_ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from nemesis.ai.providers import AIError
from nemesis.api import service as service_module
from nemesis.core.global_config import DEFAULT_AGENT_ID
from test_bridges import BridgeTestCase as _Base
from test_cloud_link import HMAC, TOKEN, FakeHub
from test_lot2 import wait_for

KEY = "cle-de-test-0123456789"
UNIQUE_ID = r"^pc-[0-9a-f]{12}$"


class AgentIdentityTests(_Base):
    def setUp(self) -> None:
        super().setUp()
        self.enroll_and_login()
        self.reauth()

    def agent_id(self) -> str:
        return self.core.global_config().load()["services"]["agent_id"]

    def test_first_hub_gives_this_pc_its_own_id(self) -> None:
        self.assertEqual(self.agent_id(), DEFAULT_AGENT_ID)
        # L'écran renvoie toujours l'identifiant affiché, donc l'ancien nom commun la première fois.
        self.admin.update_services({"hub_url": "https://hub.exemple.invalid", "agent_id": DEFAULT_AGENT_ID})
        first = self.agent_id()
        self.assertRegex(first, UNIQUE_ID)
        self.admin.update_services({"hub_url": "https://autre.exemple.invalid", "agent_id": DEFAULT_AGENT_ID})
        self.assertEqual(self.agent_id(), first)
        self.admin.update_services({"agent_id": "pc-du-hub"})
        self.assertEqual(self.agent_id(), "pc-du-hub")

    def test_pc_already_linked_keeps_its_name(self) -> None:
        self.core.global_config().mutate(lambda cfg: cfg["services"].update(hub_url="https://hub.exemple.invalid"))
        self.admin.update_services({"check_updates": True, "agent_id": DEFAULT_AGENT_ID})
        self.assertEqual(self.agent_id(), DEFAULT_AGENT_ID)

    def test_older_profile_link_also_gets_an_id(self) -> None:
        runtime, _user = self.open_user()
        runtime.service.cloud.configure(hub_url="https://hub.exemple.invalid")
        self.assertRegex(runtime.service.cloud.status()["agent_id"], UNIQUE_ID)


class NetworkTroubleTests(_Base):
    def setUp(self) -> None:
        super().setUp()
        self.hub = FakeHub()
        self.addCleanup(self.hub.close)
        self.enroll_and_login()
        self.reauth()
        self.runtime, self.user = self.open_user()
        self.set_network(self.runtime, True)
        self.service = self.runtime.service
        self.admin.set_secret("cloud.token", TOKEN)
        self.admin.set_secret("cloud.hmac_secret", HMAC)
        self.admin.update_services(
            {"hub_url": self.hub.url, "agent_id": "pc-1", "consent": True, "cloud_enabled": True}
        )
        self.user.set_permission("network.access", "allowed")

    def test_silent_hub_never_delays_local_work(self) -> None:
        stuck, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def hang(*_args, **_kwargs):
            stuck.set()
            release.wait(30)
            return {"ok": False, "error": "x"}

        with mock.patch.object(service_module, "CLOUD_SYNC_SECONDS", 0.05), mock.patch.object(
            self.service.cloud, "sync_once", side_effect=hang
        ):
            self.service.start()
            self.assertTrue(stuck.wait(10))
            self.service.db.enqueue_task(idempotency_key="k", task_id="t", action="ping", payload={})
            self.assertTrue(wait_for(lambda: self.service.db.is_already_processed("k") is not None, 8))
            release.set()

    def test_removed_pc_gets_a_clear_message(self) -> None:
        with mock.patch.object(httpx.Client, "post", return_value=httpx.Response(403)):
            result = self.service.cloud.sync_once(1)
        self.assertTrue(result["auth_error"])
        self.assertIn("retiré du hub", result["error"])

    def test_task_deleted_on_the_hub_is_not_resent_forever(self) -> None:
        cloud = self.service.cloud
        self.service.db.set_setting("cloud_waiting", json.dumps({"t1": "effacee"}))
        real_post = httpx.Client.post

        def post(client, url, **kwargs):
            return httpx.Response(404) if url.endswith("/result") else real_post(client, url, **kwargs)

        with mock.patch.object(httpx.Client, "post", post):
            self.assertTrue(cloud.sync_once(1)["ok"])
        self.assertEqual(cloud._waiting(), {})

    def test_hub_stops_then_comes_back(self) -> None:
        cloud = self.service.cloud
        port = self.hub.server.server_port
        self.assertTrue(cloud.sync_once(1)["ok"])
        self.hub.close()
        self.assertIn("injoignable", cloud.sync_once(1)["error"])
        self.service.db.add_log("INFO", "essai", "écrit pendant la panne", {})
        again = FakeHub()
        self.addCleanup(again.close)
        self.assertNotEqual(again.server.server_port, port)
        self.admin.update_services({"hub_url": again.url})
        self.assertGreaterEqual(cloud.sync_once(1)["logs_pushed"], 1)


class ProviderCallTests(_Base):
    """Vraies requêtes HTTP construites par NEMESIS, réponses simulées. Aucun fournisseur réel n'est contacté."""

    EXPECTED = {
        "gemini": ("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent", "x-goog-api-key", KEY),
        "groq": ("https://api.groq.com/openai/v1/chat/completions", "authorization", f"Bearer {KEY}"),
        "openai": ("https://api.openai.com/v1/chat/completions", "authorization", f"Bearer {KEY}"),
        "ollama": ("http://127.0.0.1:11434/api/chat", None, None),
    }
    GOOD = {
        "gemini": {"candidates": [{"content": {"parts": [{"text": "bon"}, {"text": "jour"}]}}]},
        "groq": {"choices": [{"message": {"content": "bonjour"}}]},
        "openai": {"choices": [{"message": {"content": "bonjour"}}]},
        "ollama": {"message": {"content": "bonjour"}},
    }
    MESSAGES = [
        {"role": "system", "content": "règle"},
        {"role": "user", "content": "un"},
        {"role": "assistant", "content": "deux"},
        {"role": "user", "content": "trois"},
    ]

    def setUp(self) -> None:
        super().setUp()
        self.gateway = self.core.ai_gateway()
        self.sent: list = []

    def answer(self, provider: str, reply, messages=None):
        if provider != "ollama":
            self.gateway.set_key(provider, KEY)
        self.gateway.update_provider(provider, enabled=True)

        def handle(request: httpx.Request) -> httpx.Response:
            self.sent.append(request)
            if isinstance(reply, Exception):
                raise reply
            return reply

        real = httpx.Client

        def client(**kwargs):
            self.timeout = kwargs["timeout"]
            return real(transport=httpx.MockTransport(handle), **kwargs)

        with mock.patch.object(httpx, "Client", client):
            return self.gateway.invoke(provider, messages or self.MESSAGES, profile_id="local")

    def test_each_request_matches_the_provider_documentation(self) -> None:
        for provider, (url, header, value) in self.EXPECTED.items():
            with self.subTest(provider):
                self.assertEqual(self.answer(provider, httpx.Response(200, json=self.GOOD[provider])), "bonjour")
                request = self.sent[-1]
                body = json.loads(request.content)
                self.assertEqual(str(request.url), url)
                self.assertNotIn(KEY, str(request.url))
                self.assertGreater(self.timeout.read, 0)
                self.assertLessEqual(self.timeout.connect, 8)
                if header:
                    self.assertEqual(request.headers[header], value)
                if provider == "gemini":
                    self.assertEqual([c["role"] for c in body["contents"]], ["user", "model", "user"])
                    self.assertEqual(body["systemInstruction"]["parts"][0]["text"], "règle")
                else:
                    self.assertEqual(body["messages"], self.MESSAGES)
                    self.assertNotIn("temperature", body)

    def test_failures_never_leak_and_never_look_like_a_success(self) -> None:
        records: list = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage())  # type: ignore[method-assign]
        root = logging.getLogger()
        self.addCleanup(root.setLevel, root.level)
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        root.setLevel(logging.DEBUG)
        shown: list = []
        problems = [
            httpx.Response(status, json={"error": {"message": f"Incorrect API key {KEY}"}})
            for status in (302, 400, 401, 403, 404, 429, 500, 503)
        ] + [httpx.Response(200, text="<html>")] + [
            httpx.Response(200, json=odd) for odd in ([], {}, "texte", None, {"choices": [None]}, {"candidates": [{}]}, {"message": 3})
        ] + [httpx.ConnectError(KEY), httpx.ReadTimeout(KEY)]
        for provider in self.EXPECTED:
            for problem in problems:
                with self.subTest(provider=provider, problem=str(problem)):
                    with self.assertRaises(AIError) as caught:
                        self.answer(provider, problem)
                    shown.append(str(caught.exception))
        seen = "\n".join(records + shown) + json.dumps(self.gateway.metrics_summary()) + json.dumps(self.gateway.admin_status())
        self.assertNotIn(KEY, seen)
        self.assertIn("limite", "".join(shown))

    def test_models_stopped_by_groq_are_replaced(self) -> None:
        self.core.global_config().mutate(
            lambda cfg: cfg["ai"]["providers"]["groq"].update(
                model="llama-3.3-70b-versatile", models=["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]
            )
        )
        self.answer("groq", httpx.Response(200, json=self.GOOD["groq"]))
        self.assertEqual(json.loads(self.sent[-1].content)["model"], "openai/gpt-oss-120b")
        groq = next(p for p in self.gateway.admin_status()["providers"] if p["id"] == "groq")
        self.assertEqual(groq["models"], ["openai/gpt-oss-120b", "openai/gpt-oss-20b"])

    def test_gemini_check_reads_the_whole_model_list(self) -> None:
        self.gateway.set_key("gemini", KEY)
        with mock.patch.object(httpx.Client, "get", autospec=True) as get:
            get.return_value = httpx.Response(200, json={"models": [{"name": "models/gemini-3.5-flash-lite"}]})
            self.assertTrue(self.gateway.probe("gemini", network_online=True)["ok"])
        self.assertEqual(get.call_args.kwargs["params"], {"pageSize": 1000})


del _Base  # Ne pas rejouer ici les tests des classes de base.


if __name__ == "__main__":
    unittest.main()
