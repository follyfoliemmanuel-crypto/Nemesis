from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

from nemesis.api.service import NemesisService
from nemesis.assistant.planner import parse_request


class ParserTests(unittest.TestCase):
    def test_understood_requests(self) -> None:
        cases = {
            "Range mes téléchargements": ("sort", "downloads", None),
            "Trie les PDF du bureau": ("sort", "desktop", None),
            "Classe les photos de mes documents": ("sort", "documents", None),
            "Qu'est-ce que contient mon dossier Téléchargements ?": ("scan", "downloads", None),
            "Annule le dernier rangement": ("undo", None, None),
            "Chaque vendredi à 18h30, range mes téléchargements": ("automate", "downloads", "30 18 * * 5"),
            "Tous les jours à midi range le bureau": ("automate", "desktop", "0 12 * * *"),
            "Dès qu'un PDF arrive, range-le": ("automate", None, None),
        }
        for text, (intent, folder, cron) in cases.items():
            with self.subTest(text):
                parsed = parse_request(text)
                self.assertEqual((parsed.intent, parsed.folder_key, parsed.cron), (intent, folder, cron))
        self.assertEqual(parse_request("Trie les PDF du bureau").extensions, [".pdf"])
        self.assertEqual(parse_request(r"Range C:\Users\moi\Mes trucs").folder_path, r"C:\Users\moi\Mes trucs")

    def test_refuses_what_it_cannot_honour(self) -> None:
        for text in (
            "Supprime les vieux fichiers",
            "Range tout sauf les PDF",
            "Range les fichiers de plus de 30 jours",
            "Ne range pas mes téléchargements",
            "Envoie un mail à Paul",
            "Ouvre Word",
            "Chaque vendredi à 99h range le bureau",
        ):
            with self.subTest(text):
                self.assertEqual(parse_request(text).intent, "unsupported")
        self.assertEqual(parse_request("Bonjour").intent, "unknown")


class PlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name).resolve()
        self.watch = root / "Downloads"
        self.watch.mkdir()
        self.ceilings: dict[str, str] = {}
        self.service = NemesisService(root / "data", auto_legacy=False, ceilings_provider=lambda: self.ceilings)
        self.service.config["watched_folders"] = [str(self.watch)]
        (self.watch / "a.pdf").write_text("a", encoding="utf-8")
        (self.watch / "b.png").write_text("b", encoding="utf-8")

    def names(self) -> set[str]:
        return {p.name for p in self.watch.iterdir() if p.is_file()}

    def test_plan_moves_nothing_then_runs_only_what_was_shown(self) -> None:
        plan = self.service.assistant_prepare("Range mes téléchargements")
        self.assertEqual((plan["status"], plan["total"]), ("ready", 2))
        self.assertEqual(self.names(), {"a.pdf", "b.png"})
        (self.watch / "nouveau.pdf").write_text("n", encoding="utf-8")
        done = self.service.assistant_run(plan["plan_id"])
        self.assertTrue(done["ok"] and done["undoable"])
        self.assertEqual(self.names(), {"nouveau.pdf"})
        self.assertEqual(self.service.list_confirmations(), [])
        with self.assertRaises(ValueError):
            self.service.assistant_run(plan["plan_id"])

        undo = self.service.assistant_prepare("Annule")
        self.assertTrue(self.service.assistant_run(undo["plan_id"])["ok"])
        self.assertEqual(self.names(), {"a.pdf", "b.png", "nouveau.pdf"})

    def test_type_filter(self) -> None:
        plan = self.service.assistant_prepare("Range les PDF de mes téléchargements")
        self.assertEqual([f["name"] for f in plan["files"]], ["a.pdf"])

    def test_denied_permission_blocks_even_after_preparation(self) -> None:
        plan = self.service.assistant_prepare("Range mes téléchargements")
        self.ceilings["files.move"] = "denied"
        self.assertEqual(self.service.assistant_prepare("Range mes téléchargements")["status"], "blocked")
        self.assertFalse(self.service.assistant_run(plan["plan_id"])["ok"])
        self.assertEqual(self.names(), {"a.pdf", "b.png"})

    def test_unwatched_folder_needs_authorisation(self) -> None:
        other = Path(self.tmp.name).resolve() / "Autre"
        other.mkdir()
        plan = self.service.assistant_prepare(f"Range {other}")
        self.assertEqual((plan["status"], plan["folder"]), ("needs_folder", str(other)))

    def test_scheduled_rule_honours_file_type(self) -> None:
        plan = self.service.assistant_prepare("Chaque vendredi à 18h, range les PDF de mes téléchargements", None, "UTC")
        self.assertEqual(plan["kind"], "rule")
        rule = self.service.assistant_run(plan["plan_id"])["result"]
        self.service.permissions.set("files.move", "allowed")
        run = self.service.rules.run_rule(rule["id"], trigger="schedule.cron")
        self.assertEqual(run["status"], "completed")
        self.assertEqual(self.names(), {"b.png"})

    def test_automatic_rule_cannot_skip_admin_confirmation(self) -> None:
        self.ceilings["files.move"] = "confirm"
        rule = self.service.rules.create_rule(
            {"name": "Auto", "action_type": "organize", "policy": "auto", "action": {"folder": str(self.watch)}}
        )
        self.assertEqual(self.service.rules.run_rule(rule["id"])["status"], "pending_confirmation")
        self.assertEqual(self.names(), {"a.pdf", "b.png"})
        pending = self.service.list_confirmations()[0]
        self.service.resolve_confirmation(pending["id"], True)
        self.assertEqual(self.names(), set())

    def test_permission_list_shows_admin_limit(self) -> None:
        self.ceilings["files.rename"] = "denied"
        rows = {row["capability"]: row for row in self.service.permissions.list_all()}
        self.assertEqual(rows["files.rename"]["ceiling"], "denied")
        self.assertEqual(rows["files.rename"]["effective_mode"], "denied")
        self.assertIsNone(rows["files.read"]["ceiling"])


if __name__ == "__main__":
    unittest.main()
