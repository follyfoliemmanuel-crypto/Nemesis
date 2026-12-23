from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from agent_config import AgentConfig
from executor import TaskExecutor
from local_db import LocalDatabase
from security import is_action_allowed, is_safe_path, is_temporary_file, sign_payload, verify_hmac_signature


class TestNemesisAgent(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.watched_dir = self.root / "Downloads"
        self.watched_dir.mkdir()

        self.db = LocalDatabase(self.root / "test_agent.db")
        self.config = AgentConfig(
            hub_url="http://localhost:8787",
            watched_folders=[str(self.watched_dir)],
            hmac_secret="super-secret-test",
        )
        self.executor = TaskExecutor(self.config, self.db)

    def tearDown(self) -> None:
        self.db.close()
        self.tmp_dir.cleanup()

    def test_whitelist_blocks_dangerous_actions(self) -> None:
        self.assertTrue(is_action_allowed("scan_folder"))
        self.assertFalse(is_action_allowed("exec_shell"))
        res = self.executor.execute("idem-1", "task-1", "exec_shell", {"cmd": "whoami"})
        self.assertEqual(res["status"], "rejected")

    def test_idempotency_prevents_duplicate_execution(self) -> None:
        first = self.executor.execute("idem-dup", "task-2", "ping", {})
        self.assertEqual(first["status"], "completed")
        self.assertNotIn("deduplicated", first)

        second = self.executor.execute("idem-dup", "task-2", "ping", {})
        self.assertTrue(second.get("deduplicated"))
        self.assertEqual(second["status"], "completed")

    def test_path_traversal_protection(self) -> None:
        outside = self.root / "SecretDocs" / "pass.txt"
        inside = self.watched_dir / "facture.pdf"
        self.assertTrue(is_safe_path(inside, [self.watched_dir]))
        self.assertFalse(is_safe_path(outside, [self.watched_dir]))

    def test_temporary_files_ignored(self) -> None:
        self.assertTrue(
            is_temporary_file(
                Path("video.mp4.crdownload"),
                self.config.ignored_extensions,
                self.config.ignored_prefixes,
            )
        )
        self.assertTrue(
            is_temporary_file(
                Path("~$rapport.docx"),
                self.config.ignored_extensions,
                self.config.ignored_prefixes,
            )
        )
        self.assertFalse(
            is_temporary_file(
                Path("facture.pdf"),
                self.config.ignored_extensions,
                self.config.ignored_prefixes,
            )
        )

    def test_hmac_signature_verification(self) -> None:
        payload = b'{"action":"ping"}'
        sig = sign_payload(payload, "super-secret-test")
        self.assertTrue(verify_hmac_signature(payload, sig, "super-secret-test"))
        self.assertFalse(verify_hmac_signature(payload, sig, "wrong-secret"))

    def test_scan_folder_classifies_without_moving(self) -> None:
        (self.watched_dir / "cours.pdf").write_text("pdf", encoding="utf-8")
        (self.watched_dir / "photo.png").write_text("img", encoding="utf-8")
        (self.watched_dir / "dl.part").write_text("tmp", encoding="utf-8")

        res = self.executor.execute(
            "idem-scan",
            "task-scan",
            "scan_folder",
            {"folder": str(self.watched_dir)},
        )
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["result"]["total_files"], 2)
        self.assertEqual(res["result"]["ignored_temporary"], 1)
        self.assertEqual(res["result"]["categories"]["Documents PDF"], 1)
        self.assertEqual(res["result"]["categories"]["Images"], 1)

    def test_sort_dry_run_does_not_move_files(self) -> None:
        pdf_file = self.watched_dir / "Facture_Client (1).pdf"
        pdf_file.write_text("contenu facture", encoding="utf-8")

        res = self.executor.execute(
            "idem-dry",
            "task-dry",
            "sort_downloads",
            {"folder": str(self.watched_dir), "dry_run": True},
        )
        self.assertEqual(res["status"], "completed")
        self.assertTrue(res["result"]["dry_run"])
        self.assertEqual(res["result"]["moved_count"], 0)
        self.assertEqual(res["result"]["total_processed"], 1)
        self.assertTrue(pdf_file.exists())
        self.assertEqual(res["result"]["operations"][0]["dest_name"], "Facture Client.pdf")

    def test_sort_real_duplicates_clean_names_and_undo(self) -> None:
        f1 = self.watched_dir / "Mon_Rapport (1).pdf"
        f2 = self.watched_dir / "Mon_Rapport - Copie.pdf"
        f3 = self.watched_dir / "vacances_2026.jpg"
        f1.write_bytes(b"identical-pdf-bytes")
        f2.write_bytes(b"identical-pdf-bytes")
        f3.write_bytes(b"image-bytes")

        res = self.executor.execute(
            "idem-real-sort",
            "task-real-sort",
            "sort_downloads",
            {"folder": str(self.watched_dir), "dry_run": False},
        )
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["result"]["moved_count"], 3)
        self.assertEqual(res["result"]["duplicates_detected"], 1)

        # Vérifie que les fichiers ont bien été classés et le doublon isolé
        self.assertTrue((self.watched_dir / "Documents PDF" / "Mon Rapport.pdf").exists())
        self.assertTrue((self.watched_dir / "Doublons" / "Mon Rapport.pdf").exists())
        self.assertTrue((self.watched_dir / "Images" / "vacances 2026.jpg").exists())
        self.assertTrue(Path(res["result"]["report_path"]).exists())

        # Vérifie l'annulation complète (Undo)
        undo_res = self.executor.execute(
            "idem-undo",
            "task-undo",
            "undo_batch",
            {"batch_id": res["result"]["batch_id"]},
        )
        self.assertEqual(undo_res["status"], "completed")
        self.assertEqual(undo_res["result"]["restored_count"], 3)
        self.assertTrue(f1.exists())
        self.assertTrue(f2.exists())
        self.assertTrue(f3.exists())

    def test_process_excel_and_pdf_and_backup(self) -> None:
        from openpyxl import Workbook
        from pypdf import PdfWriter

        xlsx_path = self.watched_dir / "budget.xlsx"
        wb = Workbook()
        ws = wb.active
        ws.title = "Dépenses"
        ws.append(["Date", "Libellé", "Montant"])
        ws.append(["2026-12-21", "Serveur", 0])
        wb.save(xlsx_path)

        res_xlsx = self.executor.execute(
            "idem-xlsx",
            "task-xlsx",
            "process_excel",
            {"file_path": str(xlsx_path)},
        )
        self.assertEqual(res_xlsx["status"], "completed")
        self.assertEqual(res_xlsx["result"]["sheets_count"], 1)
        self.assertEqual(res_xlsx["result"]["sheets"][0]["headers"], ["Date", "Libellé", "Montant"])
        self.assertTrue(Path(res_xlsx["result"]["report_path"]).exists())

        pdf_path = self.watched_dir / "contrat.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        with pdf_path.open("wb") as f:
            writer.write(f)

        res_pdf = self.executor.execute(
            "idem-pdf",
            "task-pdf",
            "process_pdf",
            {"file_path": str(pdf_path)},
        )
        self.assertEqual(res_pdf["status"], "completed")
        self.assertEqual(res_pdf["result"]["pages_total"], 1)
        self.assertTrue(Path(res_pdf["result"]["report_path"]).exists())

        backup_file = self.db.backup_to(self.root / "backups")
        self.assertTrue(backup_file.exists())
        self.assertGreater(backup_file.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
