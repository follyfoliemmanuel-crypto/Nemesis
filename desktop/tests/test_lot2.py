"""Corrections fonctionnelles de la 1.3.3 (lot 2) : réglages, permissions, IA, historique, annulation."""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

import httpx

TESTS_ROOT = Path(__file__).resolve().parent
for entry in (TESTS_ROOT.parent, TESTS_ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from nemesis.api.service import NemesisService
from nemesis.core.global_config import GlobalConfigStore
from nemesis.engine import sorter
from nemesis.engine.watcher import DebouncedFileHandler, FolderWatcher
from nemesis.identity.policy import validate_ceiling
from nemesis.identity.store import IdentityStore
from nemesis.runtime import core_runtime
from nemesis.security.permissions import ON_OFF_CAPABILITIES
from test_bridges import BridgeTestCase as _Base


def wait_for(condition, seconds: float = 12.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


class ServiceCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root / "Bureau"
        self.outside = self.root / "Ailleurs"
        self.folder.mkdir()
        self.outside.mkdir()
        self.service = self.open()
        self.service.update_settings({"watched_folders": [str(self.folder)]})
        self.service.set_permission("files.move", "allowed")

    def open(self) -> NemesisService:
        service = NemesisService(self.root / "donnees", auto_legacy=False)
        self.addCleanup(service.stop)
        return service

    def file(self, name: str = "a.pdf", content: bytes = b"contenu", folder: Path | None = None) -> Path:
        path = (folder or self.folder) / name
        path.write_bytes(content)
        return path


class SettingsTests(ServiceCase):
    def test_settings_survive_a_restart(self) -> None:
        wanted = {"theme": "light", "clean_names": False, "detect_duplicates": False, "auto_organize": True,
                  "dry_run_default": True, "assistant_name": "Atlas"}
        self.service.update_settings({**wanted, "watched_events": ["modified"]})
        self.service.stop()
        again = self.open()
        self.assertEqual({key: again.config[key] for key in wanted}, wanted)
        self.assertEqual(again.config["watcher_events"], ["modified"])

    def test_one_invalid_setting_changes_nothing(self) -> None:
        before = json.dumps(self.service.config, sort_keys=True, default=str)
        for bad in ({"watched_events": []}, {"clean_names": "non"}, {"autostart": "oui"}):
            with self.assertRaises(ValueError):
                self.service.update_settings({"assistant_name": "Atlas", "theme": "light", **bad})
            self.assertEqual(json.dumps(self.service.config, sort_keys=True, default=str), before)

    def test_failed_save_is_reported_and_undone(self) -> None:
        name = self.service.config["assistant_name"]
        with mock.patch.object(self.service, "_save_config", side_effect=PermissionError("occupé")):
            with self.assertRaisesRegex(ValueError, "non enregistrés"):
                self.service.update_settings({"assistant_name": "Atlas"})
        self.assertEqual(self.service.config["assistant_name"], name)

    def test_clean_names_setting_is_respected(self) -> None:
        self.service.update_settings({"clean_names": False})
        self.service.organize_file(str(self.file("mon_fichier (1).pdf")))
        self.assertTrue(list(self.folder.rglob("mon_fichier (1).pdf")))
        self.service.update_settings({"clean_names": True})
        self.service.organize_file(str(self.file("autre_fichier (1).pdf", b"autre")))
        self.assertTrue(list(self.folder.rglob("autre fichier.pdf")))

    def test_settings_permission_is_enforced(self) -> None:
        self.service.set_permission("system.settings", "denied")
        with self.assertRaisesRegex(ValueError, "refusé"):
            self.service.update_settings({"theme": "light"})
        with self.assertRaises(ValueError):
            self.service.set_notifications(True)
        with self.assertRaises(ValueError):
            self.service.complete_onboarding({"assistant_name": "Atlas"})
        self.assertNotEqual(self.service.config["assistant_name"], "Atlas")
        self.service.set_permission("system.settings", "allowed")  # Toujours réversible.
        self.service.update_settings({"theme": "light"})

    def test_autostart_permission_blocks_only_turning_it_on(self) -> None:
        self.service.set_permission("system.autostart", "denied")
        with mock.patch("nemesis.api.service.autostart_module.set_enabled", return_value=True) as switch:
            with self.assertRaises(ValueError):
                self.service.update_settings({"autostart": True})
            switch.assert_not_called()
            self.service.update_settings({"autostart": False})
            switch.assert_called_once_with(False)

    def test_on_off_permissions_have_no_false_middle_choice(self) -> None:
        for capability in ON_OFF_CAPABILITIES:
            with self.assertRaises(ValueError):
                self.service.set_permission(capability, "confirm")
            with self.assertRaises(ValueError):
                validate_ceiling(capability, "confirm")
            validate_ceiling(capability, "denied")

    def test_corrupt_admin_config_is_kept_aside_and_busy_one_is_never_overwritten(self) -> None:
        path = self.root / "core.json"
        path.write_text("{abîmé", encoding="utf-8")
        store = GlobalConfigStore(path)
        store.mutate(lambda cfg: None)
        self.assertEqual([p.read_text(encoding="utf-8") for p in self.root.glob("core*corrupt*")]
                         or [p.read_text(encoding="utf-8") for p in self.root.glob("config.corrupt-*")], ["{abîmé"])
        content = path.read_bytes()
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("occupé")):
            with self.assertRaises(ValueError):
                store.mutate(lambda cfg: cfg.clear())
        self.assertEqual(path.read_bytes(), content)


class WatcherTests(ServiceCase):
    def events(self, path: Path, *names: str) -> list:
        """Joue les événements Windows sur un vrai gestionnaire, avec un délai court."""
        seen: list = []
        handler = DebouncedFileHandler({}, lambda p, e: seen.append((p.name, e)), debounce_seconds=0.15)
        for name in names:
            event = mock.Mock(is_directory=False, src_path=str(self.folder / "ancien.part"), dest_path=str(path))
            if name != "moved":
                event.src_path = str(path)
            getattr(handler, f"on_{name}")(event)
        time.sleep(0.5)
        return seen

    def test_events_reach_the_right_file_once(self) -> None:
        path = self.file()
        self.assertEqual(self.events(path, "moved"), [("a.pdf", "moved")])
        self.assertEqual(self.events(path, "modified"), [("a.pdf", "modified")])
        self.assertEqual(self.events(path, "created", "modified", "modified"), [("a.pdf", "created")])

    def test_polling_keeps_the_real_name(self) -> None:
        seen: list = []
        watcher = FolderWatcher({"watched_folders": [str(self.folder)]}, lambda p, e: seen.append((p.name, e)), 0.5)
        with mock.patch.object(watcher, "_try_observer", return_value=False):
            watcher.start()
        self.addCleanup(watcher.stop)
        self.assertEqual(watcher.mode, "polling")
        self.file("Facture ÉTÉ.pdf")
        self.assertTrue(wait_for(lambda: seen))
        self.assertEqual(seen, [("Facture ÉTÉ.pdf", "created")])

    def waiting(self) -> int:
        return len([i for i in self.service.db.fetch_pending_queue(50) if i["payload"].get("trigger") == "auto_organize"])

    def test_automatic_sort_follows_settings_and_permission(self) -> None:
        path = self.file()
        self.service.update_settings({"auto_organize": True, "watched_events": ["moved"]})
        self.service._on_file_event(path, "created")
        self.assertEqual(self.waiting(), 0)
        self.service.set_permission("files.watch", "denied")
        self.service._on_file_event(path, "moved")
        self.assertEqual(self.waiting(), 0)
        self.service.set_permission("files.watch", "allowed")
        self.service._on_file_event(path, "moved")
        self.service._on_file_event(self.file("b.pdf"), "moved")
        self.assertEqual(self.waiting(), 1)  # Un seul classement par dossier, pas un par fichier.

    def test_undone_file_is_not_sorted_again(self) -> None:
        path = self.file()
        self.service.update_settings({"auto_organize": True})
        self.service.sort_folder(str(self.folder), False)
        self.assertFalse(path.exists())
        self.assertEqual(self.service.undo_last_batch()["result"]["restored_count"], 1)
        self.service._on_file_event(path, "created")
        self.assertEqual(self.waiting(), 0)

    def test_file_moved_to_another_watched_folder_still_triggers_its_rules(self) -> None:
        other = self.root / "Autre"
        other.mkdir()
        self.service.update_settings({"watched_folders": [str(self.folder), str(other)], "auto_organize": True})
        self.service.move_file(str(self.file()), str(other))
        self.service._on_file_event(other / "a.pdf", "created")
        self.assertEqual(self.waiting(), 1)


class PermissionTests(ServiceCase):
    def test_organize_cannot_leave_the_allowed_folders(self) -> None:
        path = self.file()
        payload = {"file_path": str(path), "base_folder": str(self.outside)}
        result = self.service.executor.execute("k-1", "t-1", "organize_file", payload)
        self.assertEqual(result["status"], "failed")
        self.assertIn("hors du périmètre", result["result"]["error"])
        self.assertTrue(path.exists())
        self.service.set_permission("files.move", "allowed", [str(self.outside)])
        result = self.service.executor.execute("k-2", "t-2", "organize_file", payload)
        self.assertEqual(result["status"], "completed")
        self.assertTrue(list(self.outside.rglob("a.pdf")))

    def test_changing_the_level_keeps_the_folders(self) -> None:
        self.service.set_permission("files.move", "allowed", [str(self.outside)])
        self.assertEqual(self.service.set_permission("files.move", "confirm")["permission"]["scopes"], [str(self.outside)])
        self.assertEqual(self.service.set_permission("files.move", "allowed", [])["permission"]["scopes"], [])

    def test_a_confirmation_counts_once(self) -> None:
        self.service.set_permission("files.move", "confirm")
        self.service.sort_folder(str(self.folder), False)
        conf = self.service.permissions.list_pending(True)[0]
        outcomes: list = []

        def answer() -> None:
            try:
                self.service.permissions.resolve(conf["id"], True)
                outcomes.append("ok")
            except ValueError:
                outcomes.append("refus")

        threads = [threading.Thread(target=answer) for _ in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(outcomes.count("ok"), 1)


class HistoryTests(ServiceCase):
    def status_of(self, key: str) -> str:
        return self.service.db.is_already_processed(key)["status"]

    def ask(self) -> tuple[dict, str]:
        self.file()
        self.service.set_permission("files.move", "confirm")
        self.service.executor.execute("k-1", "t-1", "sort_downloads", {"folder": str(self.folder), "dry_run": False})
        return self.service.permissions.list_pending(True)[0], "k-1"

    def test_answers_close_the_original_task(self) -> None:
        conf, key = self.ask()
        self.assertEqual(self.status_of(key), "pending_confirmation")
        self.service.resolve_confirmation(conf["id"], False)
        self.assertEqual(self.status_of(key), "rejected")
        self.assertTrue((self.folder / "a.pdf").exists())

        self.service.executor.execute("k-2", "t-2", "sort_downloads", {"folder": str(self.folder), "dry_run": False})
        self.service.resolve_confirmation(self.service.permissions.list_pending(True)[0]["id"], True)
        self.assertEqual(self.status_of("k-2"), "completed")
        self.assertFalse((self.folder / "a.pdf").exists())

    def test_history_is_coherent_after_a_restart(self) -> None:
        conf, key = self.ask()
        self.service.permissions.resolve(conf["id"], False)  # Arrêt brutal avant la mise à jour de la tâche.
        self.service.stop()
        self.service = self.open()
        self.assertEqual(self.status_of(key), "rejected")

    def test_unanswered_question_survives_a_restart(self) -> None:
        conf, key = self.ask()
        self.service.stop()
        self.service = self.open()
        self.assertEqual(self.status_of(key), "pending_confirmation")
        self.service.resolve_confirmation(conf["id"], True)
        self.assertEqual(self.status_of(key), "completed")

    def test_undo_comes_back_from_an_allowed_folder(self) -> None:
        path = self.file()
        self.service.set_permission("files.move", "allowed", [str(self.outside)])
        self.assertEqual(self.service.move_file(str(path), str(self.outside))["status"], "completed")
        self.assertEqual(self.service.undo_last_batch()["status"], "completed")
        self.assertTrue(path.exists())

    def test_undo_never_restores_another_file(self) -> None:
        path = self.file()
        self.service.sort_folder(str(self.folder), False)
        moved = next(self.folder.rglob("a.pdf"))
        moved.write_bytes(b"un tout autre document")
        undo = self.service.undo_last_batch()
        self.assertEqual(undo["status"], "failed")
        self.assertIn("a.pdf", undo["result"]["error"])
        self.assertFalse(path.exists())
        self.assertEqual(moved.read_bytes(), b"un tout autre document")
        last = self.service.db.list_logs(1)[0]
        self.assertEqual((last["level"], last["event_type"]), ("WARNING", "task_undo_batch"))

    def test_partial_undo_says_so(self) -> None:
        self.file("a.pdf", b"1")
        self.file("b.pdf", b"2")
        self.service.sort_folder(str(self.folder), False)
        next(self.folder.rglob("b.pdf")).unlink()
        undo = self.service.undo_last_batch()
        self.assertEqual((undo["status"], undo["result"]["restored_count"]), ("completed", 1))
        last = self.service.db.list_logs(1)[0]
        self.assertEqual(last["level"], "WARNING")
        self.assertIn("en partie", last["message"])

    def test_move_without_history_is_put_back(self) -> None:
        path = self.file()
        with mock.patch.object(self.service.db, "record_file_move", side_effect=sqlite3.OperationalError("disque plein")):
            result = self.service.sort_folder(str(self.folder), False)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(path.exists())

    def test_rule_changes_are_recorded(self) -> None:
        rule = self.service.create_rule({"name": "Test", "trigger_type": "manual", "action_type": "organize"})
        self.service.toggle_rule(rule["id"], False)
        self.service.update_rule(rule["id"], {"name": "Autre"})
        kinds = [log["event_type"] for log in self.service.db.list_logs(5)]
        self.assertIn("rule_toggled", kinds)
        self.assertIn("rule_updated", kinds)


class AdminLimitTests(_Base):
    def test_admin_limit_reaches_a_running_client(self) -> None:
        """L'espace admin est un autre processus : il écrit dans la base, sans prévenir le client."""
        self.enroll_and_login()
        _runtime, user = self.open_user()
        user.set_permission("files.move", "allowed")
        other = IdentityStore(self.core.core_db_path)
        other.set_ceiling("files.move", "denied", "[]", updated_by=None)
        other.close()
        with mock.patch.object(core_runtime, "CEILINGS_MAX_AGE_SECONDS", 0.0):
            self.assertEqual(user._service.permissions.check("files.move"), "denied")
            with self.assertRaises(ValueError):
                user.set_permission("files.move", "allowed")

    def test_admin_refuses_a_false_middle_limit(self) -> None:
        self.enroll_and_login()
        self.reauth()
        with self.assertRaises(ValueError):
            self.admin.set_permission_ceiling("files.watch", "confirm", [])
        self.assertTrue(self.admin.set_permission_ceiling("files.watch", "denied", [])["ok"])


class AITests(_Base):
    def setUp(self) -> None:
        super().setUp()
        self.gateway = self.core.ai_gateway()

    def probe(self, provider: str, status: int, body) -> dict:
        if provider != "ollama":
            self.gateway.set_key(provider, "cle-de-test-0123456789")
        with mock.patch.object(httpx.Client, "get", autospec=True) as get:
            get.side_effect = lambda _c, url, **_k: httpx.Response(status, json=body, request=httpx.Request("GET", url))
            return self.gateway.probe(provider)

    def test_probe_never_claims_a_missing_model_works(self) -> None:
        result = self.probe("ollama", 200, {"models": [{"name": "autre:latest"}]})
        self.assertFalse(result["ok"])
        self.assertIn("pas installé", result["message"])
        result = self.probe("groq", 200, {"data": [{"id": "autre-modele"}]})
        self.assertFalse(result["ok"])

    def test_probe_explains_failures(self) -> None:
        self.assertIn("API refusée", self.probe("groq", 401, {})["message"])
        self.assertIn("limite", self.probe("groq", 429, {})["message"])
        for odd in (["liste"], "texte", 3):
            for provider in ("groq", "gemini", "ollama"):
                self.assertFalse(self.probe(provider, 200, odd)["ok"], (provider, odd))

    def test_daily_limit_uses_the_same_day_everywhere(self) -> None:
        """23 h 30 UTC = déjà demain à Paris : la demande doit compter pour le jour du PC."""
        module = sys.modules[type(self.gateway).__module__]
        fake_date = mock.Mock(wraps=date)
        fake_date.today.return_value = date(2030, 1, 2)
        fake_now = mock.Mock(wraps=datetime)
        fake_now.now.return_value = datetime(2030, 1, 1, 23, 30, tzinfo=timezone.utc)
        self.gateway.set_quotas(global_daily=1, per_profile_daily=1)
        with mock.patch.object(module, "date", fake_date), mock.patch.object(module, "datetime", fake_now):
            self.assertTrue(self.gateway.quota_status("local")["allowed"])
            self.gateway.record_request("local", "ollama", ok=True, latency_ms=1)
            self.assertFalse(self.gateway.quota_status("local")["allowed"])


class OwnMoveTests(unittest.TestCase):
    def test_memory_is_short(self) -> None:
        path = Path("C:/essai/Nom.pdf")
        sorter._mark_own_move(path)
        self.assertTrue(sorter.is_own_move(Path("c:/ESSAI/nom.pdf")))
        with mock.patch.object(sorter, "_OWN_MOVE_SECONDS", -1.0):
            self.assertFalse(sorter.is_own_move(path))


del _Base  # Ne pas rejouer ici les tests des classes de base.


if __name__ == "__main__":
    unittest.main()
