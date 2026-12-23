from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

from nemesis.ai.providers import AIManager, AIError, extract_json_object
from nemesis.api.service import NemesisService
from nemesis.core.connectivity import NetworkMonitor
from nemesis.core.db import LocalDatabase
from nemesis.core.paths import ensure_dirs
from nemesis.engine.executor import TaskExecutor
from nemesis.engine.watcher import FolderWatcher
from nemesis.rules.cron import is_valid_cron, next_cron_run, next_cron_run_iso
from nemesis.rules.engine import RuleEngine
from nemesis.security.dpapi import SecretStore
from nemesis.security.permissions import PermissionManager
from nemesis.security.safety import is_safe_path, sanitize_filename


class ServiceTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.watch = self.root / "Downloads"
        self.watch.mkdir()
        self.data_dir = self.root / "appdata"
        self.service = NemesisService(data_dir=self.data_dir, auto_legacy=False)
        self.service.update_settings({"watched_folders": [str(self.watch)], "onboarding_completed": True})
        self.service.config["dry_run_default"] = True

    def tearDown(self) -> None:
        try:
            self.service.stop()
        except Exception:
            pass
        self.tmp.cleanup()


class TestCronAndRules(ServiceTestCase):
    def test_cron_parsing_and_next_run(self) -> None:
        self.assertTrue(is_valid_cron("*/5 * * * *"))
        self.assertTrue(is_valid_cron("0 9 * * 1-5"))
        self.assertFalse(is_valid_cron("* * *"))
        self.assertFalse(is_valid_cron("61 * * * *"))
        base = datetime(2026, 12, 23, 8, 58, tzinfo=timezone.utc)
        nxt = next_cron_run("*/5 * * * *", base)
        self.assertEqual(nxt, datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))
        iso = next_cron_run_iso("0 9 * * 1-5", datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc), "UTC")
        self.assertEqual(iso, "2026-12-28T09:00:00+00:00")

    def test_rule_validation_rejects_unknown_action_and_bad_cron(self) -> None:
        with self.assertRaises(ValueError):
            self.service.rules.create_rule({"name": "Bad", "action_type": "exec_shell", "action": {"cmd": "whoami"}})
        with self.assertRaises(ValueError):
            self.service.rules.create_rule(
                {"name": "Bad cron", "trigger_type": "schedule.cron", "trigger": {"cron": "bad"}, "action_type": "notify",
                 "action": {"message": "x"}}
            )
        with self.assertRaises(ValueError):
            self.service.rules.create_rule(
                {"name": "Bad regex", "conditions": {"name_regex": "("}, "action_type": "notify",
                 "action": {"message": "x"}}
            )

    def test_folder_watch_rule_with_auto_policy_moves_file(self) -> None:
        pdf = self.watch / "Facture_Client (1).pdf"
        pdf.write_text("facture", encoding="utf-8")
        rule = self.service.rules.create_rule(
            {
                "name": "Ranger les PDF",
                "trigger_type": "folder.watch",
                "trigger": {"events": ["created"]},
                "conditions": {"extensions": [".pdf"]},
                "action_type": "organize",
                "policy": "auto",
                "action": {"clean_names": True, "detect_duplicates": True},
            }
        )
        results = self.service.rules.handle_file_event(pdf, "created")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["status"], "completed")
        dest = self.watch / "Documents PDF" / "Facture Client.pdf"
        self.assertTrue(dest.exists())
        self.assertFalse(pdf.exists())
        runs = self.service.list_rule_runs(rule["id"])
        self.assertEqual(runs[0]["status"], "completed")

    def test_condition_mismatch_skips(self) -> None:
        img = self.watch / "photo.png"
        img.write_text("img", encoding="utf-8")
        self.service.rules.create_rule(
            {
                "name": "PDF only",
                "trigger_type": "folder.watch",
                "conditions": {"extensions": [".pdf"]},
                "action_type": "notify",
                "action": {"message": "pdf"},
            }
        )
        results = self.service.rules.handle_file_event(img, "created")
        self.assertEqual(results[0]["status"], "skipped")
        self.assertTrue(img.exists())

    def test_rule_cannot_leave_watched_scope(self) -> None:
        outside = self.root / "Outside"
        outside.mkdir()
        pdf = outside / "secret.pdf"
        pdf.write_text("secret", encoding="utf-8")
        rule = self.service.rules.create_rule(
            {
                "name": "Hors périmètre",
                "trigger_type": "folder.watch",
                "action_type": "organize",
                "policy": "auto",
                "action": {},
            }
        )
        results = self.service.rules.handle_file_event(pdf, "created")
        self.assertEqual(results[0]["status"], "rejected")
        self.assertTrue(pdf.exists())

    def test_schedule_rule_runs_due_once(self) -> None:
        rule = self.service.rules.create_rule(
            {
                "name": "Rappel planifié",
                "trigger_type": "schedule.cron",
                "trigger": {"cron": "* * * * *", "timezone": "UTC"},
                "action_type": "notify",
                "action": {"message": "Coucou planifié"},
            }
        )
        self.assertIsNotNone(rule["next_run_at"])
        past = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
        self.service.db.execute("UPDATE rules SET next_run_at = ? WHERE id = ?", (past, rule["id"]))
        results = self.service.rules.run_due()
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["status"], "completed")
        updated = self.service.db.get_rule(rule["id"])
        self.assertIsNotNone(updated["next_run_at"])
        self.assertGreater(updated["next_run_at"], past)
        self.assertEqual(self.service.rules.run_due(), [])

    def test_default_rules_are_disabled_and_seeded(self) -> None:
        rules = self.service.list_rules()
        self.assertEqual(len(rules), 2)
        self.assertTrue(all(not r["enabled"] for r in rules))


class TestPermissionsAndExecutor(ServiceTestCase):
    def test_dangerous_permissions_stay_denied(self) -> None:
        with self.assertRaises(ValueError):
            self.service.set_permission("files.delete", "allowed")
        with self.assertRaises(ValueError):
            self.service.set_permission("programs.execute", "allowed")
        perm = self.service.set_permission("files.delete", "denied")
        self.assertEqual(perm["permission"]["mode"], "denied")

    def test_whitelist_and_path_traversal(self) -> None:
        res = self.service._run_task("exec_shell", {"cmd": "whoami"})
        self.assertEqual(res["status"], "rejected")
        outside = self.root / "Secret" / "x.pdf"
        outside.parent.mkdir()
        outside.write_text("data", encoding="utf-8")
        res = self.service.scan_folder(str(outside.parent))
        self.assertEqual(res["status"], "failed")
        self.assertIn("Accès refusé", res["result"]["error"])

    def test_dry_run_and_real_sort_requires_confirmation(self) -> None:
        pdf = self.watch / "Rapport_final (1).pdf"
        pdf.write_text("contenu", encoding="utf-8")
        dry = self.service.sort_folder(str(self.watch), dry_run=True)
        self.assertEqual(dry["status"], "completed")
        self.assertTrue(pdf.exists())
        self.assertEqual(dry["result"]["operations"][0]["dest_name"], "Rapport final.pdf")
        self.assertEqual(self.service.list_confirmations(), [])

        real = self.service.sort_folder(str(self.watch), dry_run=False)
        self.assertEqual(real["status"], "pending_confirmation")
        self.assertTrue(pdf.exists())
        pending = self.service.list_confirmations()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["kind"], "task")
        outcome = self.service.resolve_confirmation(pending[0]["id"], True)
        self.assertEqual(outcome["execution"]["status"], "completed")
        moved = self.watch / "Documents PDF" / "Rapport final.pdf"
        self.assertTrue(moved.exists())
        self.assertFalse(pdf.exists())

    def test_deny_confirmation_does_nothing(self) -> None:
        pdf = self.watch / "doc.pdf"
        pdf.write_text("x", encoding="utf-8")
        res = self.service.sort_folder(str(self.watch), dry_run=False)
        self.assertEqual(res["status"], "pending_confirmation")
        conf = self.service.list_confirmations()[0]
        outcome = self.service.resolve_confirmation(conf["id"], False)
        self.assertFalse(outcome["approved"])
        self.assertTrue(pdf.exists())
        with self.assertRaises(ValueError):
            self.service.resolve_confirmation(conf["id"], True)

    def test_duplicate_detection_and_undo(self) -> None:
        a = self.watch / "a.pdf"
        b = self.watch / "a - Copie.pdf"
        c = self.watch / "notes.txt"
        a.write_bytes(b"same-bytes")
        b.write_bytes(b"same-bytes")
        c.write_text("unique", encoding="utf-8")
        res = self.service.sort_folder(str(self.watch), dry_run=False)
        conf = self.service.list_confirmations()[0]
        self.service.resolve_confirmation(conf["id"], True)
        self.assertTrue((self.watch / "Documents PDF" / "a.pdf").exists())
        self.assertTrue((self.watch / "Doublons" / "a.pdf").exists())
        self.assertTrue((self.watch / "Bureautique" / "notes.txt").exists())

        undo = self.service.undo_last_batch()
        self.assertEqual(undo["status"], "pending_confirmation")
        conf2 = self.service.list_confirmations()[0]
        outcome = self.service.resolve_confirmation(conf2["id"], True)
        self.assertEqual(outcome["execution"]["status"], "completed")
        self.assertEqual(outcome["execution"]["result"]["restored_count"], 3)
        self.assertTrue(a.exists() and b.exists() and c.exists())

    def test_organize_move_and_rename(self) -> None:
        pdf = self.watch / "Contrat_final.pdf"
        pdf.write_text("data", encoding="utf-8")
        res = self.service.organize_file(str(pdf), clean_names=True)
        self.assertEqual(res["status"], "pending_confirmation")
        self.service.resolve_confirmation(self.service.list_confirmations()[0]["id"], True)
        moved = self.watch / "Documents PDF" / "Contrat final.pdf"
        self.assertTrue(moved.exists())

        renamed = self.service.rename_file(str(moved), new_name="Contrat signe.pdf", dry_run=False)
        self.assertEqual(renamed["status"], "pending_confirmation")
        outcome = self.service.resolve_confirmation(self.service.list_confirmations()[0]["id"], True)
        self.assertEqual(outcome["execution"]["status"], "completed")
        self.assertTrue((self.watch / "Documents PDF" / "Contrat signe.pdf").exists())

        dest = self.watch / "Archives"
        dest.mkdir()
        target = self.watch / "Documents PDF" / "Contrat signe.pdf"
        moved_back = self.service.move_file(str(target), str(dest))
        self.assertEqual(moved_back["status"], "pending_confirmation")
        self.service.resolve_confirmation(self.service.list_confirmations()[0]["id"], True)
        self.assertTrue((dest / "Contrat signe.pdf").exists())

    def test_move_to_destination_outside_scope_is_refused(self) -> None:
        pdf = self.watch / "x.pdf"
        pdf.write_text("data", encoding="utf-8")
        outside = self.root / "Elsewhere"
        outside.mkdir()
        # Permission scopes vides : la destination hors périmètre est refusée avant confirmation.
        res = self.service.move_file(str(pdf), str(outside))
        self.assertEqual(res["status"], "failed")
        self.assertIn("hors du périmètre", res["result"]["error"])
        self.assertTrue(pdf.exists())
        # L'utilisateur peut explicitement ajouter un périmètre à la permission de déplacement.
        self.service.set_permission("files.move", "confirm", [str(outside)])
        res = self.service.move_file(str(pdf), str(outside))
        self.assertEqual(res["status"], "pending_confirmation")

    def test_process_pdf_and_excel(self) -> None:
        from openpyxl import Workbook
        from pypdf import PdfWriter

        xlsx = self.watch / "budget.xlsx"
        wb = Workbook()
        ws = wb.active
        ws.title = "Dépenses"
        ws.append(["Date", "Libellé", "Montant"])
        wb.save(xlsx)
        res = self.service.process_document("excel", str(xlsx))
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["result"]["sheets"][0]["headers"], ["Date", "Libellé", "Montant"])

        pdf = self.watch / "contrat.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        with pdf.open("wb") as fh:
            writer.write(fh)
        res = self.service.process_document("pdf", str(pdf))
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["result"]["pages_total"], 1)
        self.assertTrue(Path(res["result"]["report_path"]).exists())

    def test_network_permission_denied_blocks_cloud(self) -> None:
        with self.assertRaises(Exception):
            self.service.configure_services(
                {"enabled": True, "hub_url": "https://example.org", "agent_id": "pc",
                 "token": "tok", "hmac_secret": "hmac", "consent": True}
            )
        self.service.set_permission("network.access", "denied")
        status = self.service.services_status()
        self.assertFalse(status["cloud"]["cloud_enabled"])
        self.assertIn("skipped", self.service.cloud.sync_once(1))


class TestBackupSettingsAndMigration(ServiceTestCase):
    def test_export_contains_no_secret(self) -> None:
        self.service.db.add_log("INFO", "test_event", "hello")
        out = self.service.export_data()
        data = json.loads(Path(out["path"]).read_text(encoding="utf-8"))
        self.assertEqual(data["format"], "nemesis-export")
        self.assertIn("activity_logs", data["tables"])
        self.assertNotIn("secrets", json.dumps(data).lower())
        cfg = self.service.export_config()
        cfg_data = json.loads(Path(cfg["path"]).read_text(encoding="utf-8"))
        self.assertEqual(cfg_data["assistant_name"], "NEMESIS")

    def test_config_restore_sanitizes(self) -> None:
        src = self.root / "import.json"
        src.write_text(
            json.dumps({"assistant_name": "Nova", "theme": "light", "watched_folders": [str(self.watch)],
                        "evil_key": "ignored", "onboarding_completed": True}),
            encoding="utf-8",
        )
        res = self.service.restore_config(str(src))
        self.assertEqual(res["config"]["assistant_name"], "Nova")
        self.assertEqual(res["config"]["theme"], "light")
        self.assertNotIn("evil_key", res["config"])
        self.assertTrue((self.data_dir / "backups").exists())

    def test_wipe_requires_confirmation_and_clears_data(self) -> None:
        self.service.db.add_log("INFO", "temp_event", "à effacer")
        with self.assertRaises(ValueError):
            self.service.wipe_local_data("oui")
        res = self.service.wipe_local_data("EFFACER", keep_config=True)
        self.assertTrue(res["ok"])
        self.assertNotIn("temp_event", [l["event_type"] for l in self.service.db.list_logs()])
        kept = [Path(p).resolve() for p in self.service.config["watched_folders"]]
        self.assertEqual(kept, [self.watch.resolve()])

    def test_legacy_import(self) -> None:
        legacy = self.root / "legacy-agent"
        (legacy / "data").mkdir(parents=True)
        (legacy / "config.json").write_text(
            json.dumps({"watched_folders": [str(self.watch)], "dry_run_default": False}),
            encoding="utf-8",
        )
        conn = sqlite3.connect(str(legacy / "data" / "nemesis_agent.db"))
        conn.execute(
            "CREATE TABLE processed_tasks (idempotency_key TEXT PRIMARY KEY, task_id TEXT, action TEXT, status TEXT, result_json TEXT, executed_at TEXT)"
        )
        conn.execute(
            "INSERT INTO processed_tasks VALUES ('k1','t1','ping','completed','{}','2026-01-01T00:00:00+00:00')"
        )
        conn.execute(
            "CREATE TABLE sync_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, level TEXT, event_type TEXT, message TEXT, details_json TEXT, synced INTEGER, created_at TEXT)"
        )
        conn.execute(
            "INSERT INTO sync_logs (level, event_type, message, details_json, synced, created_at) VALUES ('INFO','scan','ancien log','{}',1,'2026-01-01T00:00:00+00:00')"
        )
        conn.commit()
        conn.close()
        data_dir = self.root / "appdata-legacy"
        svc = NemesisService(data_dir=data_dir, auto_legacy=False, legacy_dir=legacy)
        try:
            self.assertFalse(svc.config["dry_run_default"])
            self.assertEqual(svc.config["watched_folders"], [str(self.watch)])
            self.assertIsNotNone(svc.db.is_already_processed("k1"))
            legacy_logs = [l for l in svc.db.list_logs() if l["event_type"] == "legacy_scan"]
            self.assertEqual(len(legacy_logs), 1)
            # L'original n'est pas modifié
            self.assertTrue((legacy / "data" / "nemesis_agent.db").exists())
            # Une seconde ouverture n'importe pas à nouveau
            svc.stop()
            svc2 = NemesisService(data_dir=data_dir, auto_legacy=False, legacy_dir=legacy)
            legacy_logs2 = [l for l in svc2.db.list_logs() if l["event_type"] == "legacy_scan"]
            self.assertEqual(len(legacy_logs2), 1)
            svc2.stop()
        finally:
            try:
                svc.stop()
            except Exception:
                pass

    def test_onboarding_flow(self) -> None:
        data_dir = self.root / "onboarding-data"
        svc = NemesisService(data_dir=data_dir, auto_legacy=False)
        try:
            self.assertFalse(svc.get_bootstrap()["onboarding_completed"])
            boot = svc.complete_onboarding(
                {"assistant_name": "Nova", "watched_folders": [str(self.watch)], "auto_organize": False,
                 "theme": "dark", "ai_provider": "none"}
            )
            self.assertTrue(boot["onboarding_completed"])
            self.assertEqual(boot["config"]["assistant_name"], "Nova")
            self.assertEqual(boot["dashboard"]["assistant_name"], "Nova")
            with self.assertRaises(ValueError):
                svc.complete_onboarding({"watched_folders": [str(self.root / "missing")]})
        finally:
            svc.stop()

    def test_about_and_services_disabled(self) -> None:
        about = self.service.get_about()
        self.assertEqual(about["license"], "AGPL-3.0-or-later")
        status = self.service.services_status()
        self.assertFalse(status["cloud"]["cloud_enabled"])
        self.assertEqual(status["ai"]["provider"], "none")
        with self.assertRaises(ValueError):
            self.service.sync_cloud_now()


class TestAIAndWatcher(unittest.TestCase):
    def test_extract_json_and_rule_validation(self) -> None:
        draft = extract_json_object('```json\n{"name":"Test","action_type":"notify","action":{"message":"salut"}}\n```')
        self.assertEqual(draft["name"], "Test")
        with self.assertRaises(AIError):
            extract_json_object("pas de json")

    def test_ai_none_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = NemesisService(data_dir=root / "data", auto_legacy=False)
            try:
                status = service.ai_status()
                self.assertEqual(status["provider"], "none")
                self.assertTrue(status["available"])
                res = service.ai_chat("Bonjour", explicit_consent=True)
                self.assertFalse(res["enabled"])
                with self.assertRaises(AIError):
                    service.ai_configure({"provider": "gemini", "api_key": "fake", "consent": False, "model": "x"})
            finally:
                service.stop()

    def test_dpapi_secret_store_roundtrip(self) -> None:
        if sys.platform != "win32":
            self.skipTest("DPAPI Windows uniquement")
        with tempfile.TemporaryDirectory() as tmp:
            store = SecretStore(Path(tmp) / "secrets.json")
            store.set("ai.test", "valeur-secrete")
            raw = (Path(tmp) / "secrets.json").read_text(encoding="utf-8")
            self.assertNotIn("valeur-secrete", raw)
            store2 = SecretStore(Path(tmp) / "secrets.json")
            self.assertEqual(store2.get("ai.test"), "valeur-secrete")
            store2.delete("ai.test")
            self.assertIsNone(store2.get("ai.test"))

    def test_ai_external_requires_permissions_and_consent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            watch = root / "Downloads"
            watch.mkdir()
            service = NemesisService(data_dir=root / "data", auto_legacy=False)
            try:
                service.update_settings({"watched_folders": [str(watch)]})
                status = service.ai_configure(
                    {"provider": "gemini", "model": "test-model", "api_key": "cle-test", "consent": True,
                     "memory_enabled": True}
                )
                self.assertTrue(status["ai"]["has_key"])
                self.assertTrue(status["ai"]["available"])
                # Consentement explicite requis pour chaque envoi
                with self.assertRaises(AIError):
                    service.ai_chat("Bonjour")
                # Permission IA externe refusée : aucun appel réseau
                with self.assertRaises(AIError):
                    service.ai_chat("Bonjour", explicit_consent=True)
                self.assertNotIn("cle-test", json.dumps(service.get_bootstrap(), default=str))
            finally:
                service.stop()

    def test_watcher_detects_new_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            watch = root / "Downloads"
            watch.mkdir()
            config = {
                "watched_folders": [str(watch)],
                "ignored_extensions": [".part", ".tmp"],
                "ignored_prefixes": ["~$", "."],
            }
            events = []
            done = threading.Event()

            def on_file(path: Path, event: str) -> None:
                events.append((path.name, event))
                done.set()

            watcher = FolderWatcher(config, on_file, poll_interval_seconds=0.5)
            watched = watcher.start()
            try:
                self.assertEqual(len(watched), 1)
                (watch / "nouveau.pdf").write_text("hello", encoding="utf-8")
                self.assertTrue(done.wait(6), f"Événement non reçu (mode {watcher.mode})")
                self.assertEqual(events[0][0], "nouveau.pdf")
                # Les fichiers temporaires sont ignorés
                done.clear()
                (watch / "x.part").write_text("tmp", encoding="utf-8")
                self.assertFalse(done.wait(1.0))
            finally:
                watcher.stop()

    def test_network_monitor_change_callback(self) -> None:
        state = {"online": False}
        changes = []
        monitor = NetworkMonitor(interval_seconds=5, checker=lambda: state["online"], on_change=changes.append)
        self.assertFalse(monitor.check_now())
        state["online"] = True
        self.assertTrue(monitor.check_now())
        self.assertEqual(changes, [True])
        self.assertEqual(monitor.status()["mode"], "connected")
        self.assertEqual(monitor.status()["online"], True)


class TestSafety(unittest.TestCase):
    def test_sanitize_filename(self) -> None:
        self.assertEqual(sanitize_filename("..\\..\\evil.pdf"), "evil.pdf")
        self.assertNotIn(":", sanitize_filename("a:b?.txt"))
        self.assertEqual(sanitize_filename("CON.txt"), "_CON.txt")


if __name__ == "__main__":
    unittest.main(verbosity=2)
