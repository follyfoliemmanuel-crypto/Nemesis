"""Le Hub réglé dans l'espace admin doit réellement servir au client."""
from __future__ import annotations

import hashlib
import hmac
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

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
        self.assertEqual(self.cloud.sync_once(1)["tasks"], 1)
        self.assertEqual(self.hub.results[0]["status"], "rejected")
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
