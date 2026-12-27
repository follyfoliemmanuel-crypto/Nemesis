"""Mise à jour de l'application : réglage admin, notification unique, installation vérifiée."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

from nemesis.api import service as service_module
from nemesis.api.user_bridge import UserBridge
from nemesis.core import self_update
from nemesis.runtime import CoreRuntime, UserRuntime
from nemesis.updater_window import build_page

REPO = "follyfoliemmanuel-crypto/Nemesis"
SETUP = b"faux installateur"
NAME = "nemesis-setup-99.0.0.exe"


def release(tag: str = "v99.0.0", url: str = f"https://github.com/{REPO}/releases/download/v99.0.0/{NAME}"):
    return {
        "repo": REPO,
        "tag": tag,
        "assets": [
            {"name": NAME, "size": len(SETUP), "url": url},
            {"name": "SHA256SUMS.txt", "size": 1, "url": f"https://github.com/{REPO}/releases/download/v99.0.0/SHA256SUMS.txt"},
        ],
    }


class UpdateTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.core = CoreRuntime(Path(tmp.name), auto_migrate=False)
        self.addCleanup(self.core.close)
        self.runtime = UserRuntime(self.core, "local", start=False)
        self.addCleanup(self.runtime.stop)
        self.service = self.runtime.service
        self.notes = []
        self.service.desktop_notifier = lambda title, message: self.notes.append(title)
        self.service.config["notifications"] = "on"
        self.checksum = hashlib.sha256(SETUP).hexdigest()

        def answer(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("SHA256SUMS.txt"):
                return httpx.Response(200, text=f"{self.checksum}  {NAME}")
            return httpx.Response(200, content=SETUP)

        real = httpx.Client
        self._patch(mock.patch.object(service_module.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(answer))))
        self._patch(mock.patch.object(self.service.network, "status", return_value={"online": True}))
        self.fetch = self._patch(mock.patch.object(service_module.updates_module, "fetch_latest_release", return_value=release()))
        self.launch = self._patch(mock.patch.object(service_module.self_update, "start_helper"))
        self._patch(mock.patch.object(service_module.sys, "frozen", True, create=True))
        self._patch(mock.patch.object(service_module.sys, "platform", "win32"))

    def _patch(self, patcher):
        value = patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def test_new_version_notifies_once_and_shows_in_client(self) -> None:
        self.assertTrue(self.service.auto_check_update())
        self.assertTrue(self.service.auto_check_update())
        self.assertEqual(["NEMESIS 99.0.0 est disponible"], self.notes)
        update = UserBridge(self.service, self.core).get_bootstrap()["services"]["update"]
        self.assertTrue(update["update_available"] and update["installable"])
        self.assertEqual("99.0.0", update["latest_version"])

    def test_nothing_is_sent_before_the_user_agrees(self) -> None:
        self.service.config["notifications"] = "ask"
        self.assertTrue(self.service.auto_check_update())
        self.assertFalse(self.service.notify_user("Titre", "Message"))
        self.assertEqual([], self.notes)
        bridge = UserBridge(self.service, self.core)
        self.assertEqual("on", bridge.set_notifications(True)["state"])
        self.assertEqual(["Notifications activées"], self.notes)
        self.assertTrue(self.service.auto_check_update())
        self.assertEqual("NEMESIS 99.0.0 est disponible", self.notes[-1])
        self.assertEqual("off", bridge.set_notifications(False)["state"])
        self.assertEqual("off", bridge.get_bootstrap()["notifications"]["state"])
        self.assertFalse(bridge.test_notification()["ok"])

    def test_rule_notification_reaches_windows_without_flood(self) -> None:
        for number in range(3):
            self.service.executor.execute(f"k{number}", f"t{number}", "notify", {"message": "Bonjour"})
        self.assertEqual(["NEMESIS"], self.notes)

    def test_background_checks_are_frequent_and_do_not_fill_history(self) -> None:
        self.assertLessEqual(service_module.UPDATE_CHECK_SECONDS, 3600)
        for _ in range(3):
            self.service.auto_check_update()
        events = [row["event_type"] for row in self.service.db.query("SELECT event_type FROM activity_logs")]
        self.assertEqual(1, events.count("update_notified"))
        self.assertNotIn("update_checked", events)

    def test_same_version_is_silent(self) -> None:
        self.fetch.return_value = release(tag=f"v{service_module.__version__}")
        self.assertTrue(self.service.auto_check_update())
        self.assertEqual([], self.notes)

    def test_failed_notification_is_retried(self) -> None:
        self.service.desktop_notifier = mock.Mock(side_effect=RuntimeError("indisponible"))
        self.assertFalse(self.service.auto_check_update())
        self.service.desktop_notifier = lambda title, message: self.notes.append(title)
        self.assertTrue(self.service.auto_check_update())
        self.assertEqual(1, len(self.notes))

    def test_user_and_admin_can_turn_it_off(self) -> None:
        self.service.set_permission("updates.check", "denied")
        self.assertFalse(self.service.auto_check_update())
        self.service.set_permission("updates.check", "allowed")
        self.core.global_config().mutate(lambda cfg: cfg["services"].update(check_updates=False))
        self.assertFalse(self.service.auto_check_update())
        self.fetch.assert_not_called()

    def test_install_launches_verified_file_then_quits(self) -> None:
        self.service.check_updates()
        with mock.patch.object(service_module.threading, "Timer") as timer:
            self.service.quit_callback = lambda: None
            self.service.install_update()
        _folder, path, sha256, version = self.launch.call_args.args
        self.assertEqual(SETUP, path.read_bytes())
        self.assertEqual((self.checksum, "99.0.0"), (sha256, version))
        self.assertEqual("restart", self.service.update_progress()["phase"])
        timer.return_value.start.assert_called_once()

    def test_wrong_checksum_or_address_never_launches(self) -> None:
        self.checksum = "0" * 64
        self.service.check_updates()
        with self.assertRaises(RuntimeError):
            self.service.install_update()
        self.checksum = hashlib.sha256(SETUP).hexdigest()
        self.fetch.return_value = release(url="https://exemple.test/" + NAME)
        self.service.check_updates()
        with self.assertRaises(ValueError):
            self.service.install_update()
        self.launch.assert_not_called()


class SelfUpdateTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.setup_file = self.root / NAME
        self.setup_file.write_bytes(SETUP)
        self.job = {"setup": str(self.setup_file), "sha256": hashlib.sha256(SETUP).hexdigest(), "pid": 0,
                    "version": "99.0.0", "executable": str(self.root / "NEMESIS.exe")}
        self.steps = []
        patcher = mock.patch.object(self_update, "wait_for_exit", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _apply(self, code: int):
        process = mock.Mock(returncode=code)
        process.poll.side_effect = [None, code]
        with mock.patch.object(self_update.subprocess, "Popen", return_value=process) as popen:
            self_update.apply(self.job, self.root, lambda text, percent: self.steps.append((text, percent)))
        return popen

    def test_silent_install_reports_until_restart(self) -> None:
        command = self._apply(0).call_args.args[0]
        self.assertIn("/VERYSILENT", command)
        self.assertEqual(("Redémarrage de NEMESIS…", 100), self.steps[-1])

    def test_refused_install_is_reported(self) -> None:
        with self.assertRaises(self_update.UpdateFailed):
            self._apply(1)

    def test_modified_file_is_never_run(self) -> None:
        self.setup_file.write_bytes(b"autre")
        with mock.patch.object(self_update.subprocess, "Popen") as popen, self.assertRaises(self_update.UpdateFailed):
            self_update.apply(self.job, self.root, lambda *_: None)
        popen.assert_not_called()

    def test_progress_page_stays_under_webview_limit(self) -> None:
        page = build_page("99.0.0<script>", Path(__file__).resolve().parents[1] / "assets" / "logo.png")
        self.assertLess(len(page), 1_000_000)
        self.assertIn("version 99.0.0<", page)
        self.assertNotIn("src=\"data:image/png;base64,\"", page)

    def test_clean_up_keeps_other_files(self) -> None:
        (self.root / self_update.HELPER_DIR).mkdir()
        other = self.root / "notes.txt"
        other.write_text("garder", encoding="utf-8")
        self_update.clean_up(self.root)
        self.assertEqual([other], list(self.root.iterdir()))


class OpenAdminTests(unittest.TestCase):
    def test_button_only_starts_the_fixed_admin_command(self) -> None:
        with mock.patch("nemesis.api.user_bridge.subprocess.Popen") as popen:
            self.assertEqual({"ok": True}, UserBridge(mock.Mock()).open_admin())
        command = popen.call_args.args[0]
        self.assertEqual("--admin", command[-1])
        self.assertNotIn("shell", popen.call_args.kwargs)


if __name__ == "__main__":
    unittest.main()
