"""Le Hub réglé dans l'espace admin doit réellement servir au client."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import httpx

TESTS_ROOT = Path(__file__).resolve().parent
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from nemesis.cloud.connector import CloudError
from test_bridges import BridgeTestCase as _Base

TOKEN = "jeton-de-test"
HMAC = "signature-de-test"


class FakeHub:
    """Petit Hub local : vérifie le jeton et la signature comme le vrai Worker."""

    def __init__(self) -> None:
        hub = self
        self.requests: list = []
        self.results: list = []
        self.tasks: list = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args) -> None:
                pass

            def _reply(self, code: int, body: dict) -> None:
                raw = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _authorized(self) -> bool:
                return self.headers.get("Authorization") == f"Bearer {TOKEN}"

            def do_GET(self) -> None:
                hub.requests.append(self.path)
                self._reply(200, {"tasks": hub.tasks}) if self._authorized() else self._reply(401, {})

            def do_POST(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                hub.requests.append(self.path)
                expected = hmac.new(HMAC.encode(), raw, hashlib.sha256).hexdigest()
                if not self._authorized() or self.headers.get("X-Nemesis-Signature") != expected:
                    self._reply(401, {})
                    return
                if self.path.endswith("/result"):
                    hub.results.append(json.loads(raw))
                self._reply(200, {"ok": True})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class CloudLinkTests(_Base):
    def setUp(self) -> None:
        super().setUp()
        self.hub = FakeHub()
        self.addCleanup(self.hub.close)
        self.enroll_and_login()
        self.reauth()
        self.runtime, self.user = self.open_user()
        self.set_network(self.runtime, True)
        self.cloud = self.runtime.service.cloud

    def enable_from_admin(self, token: str = TOKEN) -> None:
        self.admin.set_secret("cloud.token", token)
        self.admin.set_secret("cloud.hmac_secret", HMAC)
        self.admin.update_services(
            {"hub_url": self.hub.url, "agent_id": "poste-01", "consent": True, "cloud_enabled": True}
        )

    def allow_network(self) -> None:
        self.user.set_permission("network.access", "allowed")

    def test_admin_settings_reach_the_client_without_restart(self) -> None:
        self.assertFalse(self.user.services_status()["cloud"]["available"])
        self.enable_from_admin()
        self.allow_network()
        self.assertTrue(self.user.services_status()["cloud"]["available"])
        self.assertTrue(self.cloud.sync_once(1)["ok"])
        self.assertIn("/api/agent/heartbeat", self.hub.requests)
        self.assertIn("/api/agent/tasks/pending?agent_id=poste-01", self.hub.requests)
        exposed = json.dumps([self.user.services_status(), self.user.get_bootstrap()])
        for secret in (TOKEN, HMAC, self.hub.url):
            self.assertNotIn(secret, exposed)

    def test_client_keeps_the_last_word_on_network(self) -> None:
        self.enable_from_admin()
        self.assertEqual(self.cloud.sync_once(1)["reason"], "network_not_allowed")
        self.assertEqual(self.hub.requests, [])

    def test_admin_can_cut_the_link(self) -> None:
        self.enable_from_admin()
        self.allow_network()
        self.admin.update_services({"cloud_enabled": False})
        self.assertEqual(self.cloud.sync_once(1)["reason"], "disabled")
        self.assertEqual(self.hub.requests, [])

    def test_remote_task_still_needs_local_permission(self) -> None:
        folder = self.root / "Dossier"
        folder.mkdir()
        (folder / "a.pdf").write_bytes(b"x")
        self.user.update_settings({"watched_folders": [str(folder)]})
        self.user.set_permission("files.organize", "denied")
        self.hub.tasks = [
            {"task_id": "t1", "action": "sort_downloads", "payload": {"folder": str(folder), "dry_run": False}},
            {"task_id": "t2", "action": "programs.execute", "payload": {}},
        ]
        self.enable_from_admin()
        self.allow_network()
        # Les deux sont refusées, et le hub l'apprend : aucune tâche ne reste « en attente » pour toujours.
        self.assertEqual(self.cloud.sync_once(1)["tasks"], 2)
        self.assertEqual([r["status"] for r in self.hub.results], ["rejected", "rejected"])
        self.assertTrue((folder / "a.pdf").exists())

    def test_wrong_token_is_reported(self) -> None:
        self.enable_from_admin(token="mauvais")
        self.allow_network()
        self.assertTrue(self.cloud.sync_once(1)["auth_error"])

    def test_profile_settings_cannot_replace_admin_settings(self) -> None:
        self.enable_from_admin()
        with self.assertRaises(CloudError):
            self.cloud.configure(hub_url="https://autre.exemple.invalid")
        self.assertEqual(self.cloud.status()["hub_url"], self.hub.url)

    def test_missing_consent_or_unencrypted_address_keeps_the_link_off(self) -> None:
        self.enable_from_admin()
        self.allow_network()
        store = self.core.global_config()
        store.mutate(lambda cfg: cfg["services"].update(cloud_consent=False))
        self.assertFalse(self.cloud.status()["cloud_enabled"])
        store.mutate(lambda cfg: cfg["services"].update(cloud_consent=True, hub_url="http://hub.exemple.invalid"))
        self.assertFalse(self.cloud.status()["cloud_enabled"])

    def test_older_profile_link_still_works_when_admin_has_no_hub(self) -> None:
        self.allow_network()
        self.cloud.secrets = self.secrets.__class__()
        self.cloud.configure(
            enabled=True, hub_url=self.hub.url, agent_id="ancien", token=TOKEN, hmac_secret=HMAC, consent=True
        )
        self.assertTrue(self.cloud.sync_once(1)["ok"])

    def ready(self) -> None:
        self.enable_from_admin()
        self.allow_network()

    def test_approved_remote_task_is_reported_back(self) -> None:
        self.ready()
        folder = self.root / "Dossier"
        folder.mkdir()
        (folder / "a.pdf").write_bytes(b"x")
        self.user.update_settings({"watched_folders": [str(folder)]})
        self.user.set_permission("files.move", "confirm")
        self.hub.tasks = [{"task_id": "t1", "action": "sort_downloads", "payload": {"folder": str(folder), "dry_run": False}}]
        self.cloud.sync_once(1)
        self.assertEqual(self.hub.results[-1]["status"], "pending_confirmation")
        self.hub.tasks = []
        sent = len(self.hub.results)
        self.cloud.sync_once(1)
        self.assertEqual(len(self.hub.results), sent)  # Pas encore de réponse : rien à annoncer.
        conf = self.runtime.service.permissions.list_pending(True)[0]
        self.runtime.service.resolve_confirmation(conf["id"], True)
        self.cloud.sync_once(1)
        self.assertEqual(self.hub.results[-1]["status"], "completed")
        sent = len(self.hub.results)
        self.cloud.sync_once(1)
        self.assertEqual(len(self.hub.results), sent)  # Annoncé une seule fois.

    def test_failures_are_clear_and_recover(self) -> None:
        self.ready()
        for problem, words in (
            (httpx.ConnectError("x"), "injoignable"),
            (httpx.ReadTimeout("x"), "assez vite"),
            (httpx.Response(302, headers={"location": "https://exemple.invalid"}), "HTTP 302"),
            (httpx.Response(503), "HTTP 503"),
        ):
            with mock.patch.object(httpx.Client, "post", side_effect=[problem]):
                result = self.cloud.sync_once(1)
            self.assertFalse(result["ok"])
            self.assertIn(words, result["error"])
            self.assertNotIn("httpx", result["error"])
        self.assertTrue(self.cloud.sync_once(1)["ok"])
        self.assertIsNone(self.cloud.status()["last_error"])

    def test_odd_tasks_do_not_break_the_loop(self) -> None:
        self.ready()
        self.hub.tasks = ["texte", None, {"action": "scan"}, {"task_id": "t/../9", "action": "inconnue", "payload": 3}]
        self.assertTrue(self.cloud.sync_once(1)["ok"])
        self.assertEqual([r["status"] for r in self.hub.results], ["rejected"])
        self.assertTrue(any("t%2F..%2F9" in path for path in self.hub.requests))

    def test_two_syncs_never_overlap(self) -> None:
        self.ready()
        with self.cloud._sync_lock:
            self.assertEqual(self.cloud.sync_once(1)["reason"], "busy")

    def test_secrets_never_reach_logs_or_history(self) -> None:
        records: list = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage())  # type: ignore[method-assign]
        root = logging.getLogger()
        level = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        self.addCleanup(root.setLevel, level)
        self.addCleanup(root.removeHandler, handler)
        self.enable_from_admin(token=TOKEN)
        self.allow_network()
        self.cloud.sync_once(1)
        with mock.patch.object(httpx.Client, "post", side_effect=httpx.ConnectError(f"{TOKEN} {HMAC}")):
            self.cloud.sync_once(1)
        seen = "\n".join(records) + json.dumps(self.runtime.service.db.list_logs(200)) + json.dumps(self.cloud.status())
        seen += json.dumps(self.admin.list_audit(200))
        for secret in (TOKEN, HMAC):
            self.assertNotIn(secret, seen)
