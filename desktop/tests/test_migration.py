from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

from nemesis.api.service import NemesisService
from nemesis.core.db import LocalDatabase
from nemesis.core.paths import core_dir, core_db_path, default_profile_dir
from nemesis.runtime import CoreRuntime
from nemesis.runtime.migration import (
    MigrationError,
    detect_legacy_data,
    migrate_legacy_data,
    migration_status,
    restore_backup,
)


def _make_legacy_install(root: Path) -> dict:
    """Crée une arborescence v1.0 réaliste à la racine (sans aucun dossier core/ ni profiles/)."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "config.json").write_text(
        json.dumps({"theme": "dark", "onboarding_completed": True, "watched_folders": []}),
        encoding="utf-8",
    )
    (root / "secrets.json").write_text(json.dumps({"version": 1, "items": {}}), encoding="utf-8")
    db = LocalDatabase(root / "data" / "nemesis.db")
    db.set_setting("default_rules_seeded", "1")
    db.set_setting("marqueur_v1", "conserve")
    db.close()
    (root / "logs").mkdir(parents=True, exist_ok=True)
    (root / "logs" / "app.log").write_text("ligne de journal v1\n", encoding="utf-8")
    (root / "reports").mkdir(parents=True, exist_ok=True)
    (root / "reports" / "rapport.txt").write_text("rapport v1\n", encoding="utf-8")
    return {
        rel: (root / rel).read_bytes()
        for rel in (
            "config.json",
            "secrets.json",
            "data/nemesis.db",
            "logs/app.log",
            "reports/rapport.txt",
        )
    }


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "install"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_no_legacy_data_is_noop(self) -> None:
        self.root.mkdir()
        result = migrate_legacy_data(self.root)
        self.assertFalse(result["migrated"])
        self.assertEqual(result["status"], "no_legacy_data")
        self.assertIsNone(migration_status(self.root))
        self.assertFalse(default_profile_dir(self.root).exists())
        self.assertFalse(core_dir(self.root).exists())

    def test_migration_backs_up_copies_without_moving_and_is_idempotent(self) -> None:
        before = _make_legacy_install(self.root)
        self.assertEqual(
            set(detect_legacy_data(self.root)),
            {"config.json", "secrets.json", "data/nemesis.db"},
        )
        result = migrate_legacy_data(self.root, now_iso="2026-12-23T12:00:00+00:00")
        self.assertTrue(result["migrated"])
        self.assertEqual(result["status"], "migrated")
        # Sauvegarde zip préalable complète.
        backup = Path(result["backup"])
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.parent.resolve(), (self.root / "backups").resolve())
        with zipfile.ZipFile(backup) as archive:
            names = set(archive.namelist())
            self.assertEqual(
                names,
                {
                    "config.json",
                    "secrets.json",
                    "data/nemesis.db",
                    "logs/app.log",
                    "reports/rapport.txt",
                },
            )
            self.assertEqual(archive.read("config.json"), before["config.json"])
        # Copie (jamais déplacement) : les originaux sont strictement intacts.
        for rel, content in before.items():
            self.assertEqual((self.root / rel).read_bytes(), content, rel)
        # Le profil local contient une copie exacte.
        target = default_profile_dir(self.root)
        for rel, content in before.items():
            self.assertEqual((target / rel).read_bytes(), content, rel)
        self.assertTrue((target / "profile.json").is_file())
        # Marqueur idempotent et lisible.
        status = migration_status(self.root)
        self.assertEqual(status["status"], "migrated")
        self.assertEqual(status["target"], "profiles/local")
        self.assertEqual(status["migrated_at"], "2026-12-23T12:00:00+00:00")
        self.assertEqual(status["backup"], backup.relative_to(self.root).as_posix())
        marker_files = list((self.root / "backups").glob("migration-v1-*.zip"))
        self.assertEqual(len(marker_files), 1)
        # Deuxième exécution : aucun changement, aucune nouvelle sauvegarde.
        second = migrate_legacy_data(self.root)
        self.assertFalse(second["migrated"])
        self.assertEqual(second["status"], "already_migrated")
        self.assertEqual(len(list((self.root / "backups").glob("migration-v1-*.zip"))), 1)
        for rel, content in before.items():
            self.assertEqual((self.root / rel).read_bytes(), content, rel)
            self.assertEqual((target / rel).read_bytes(), content, rel)

    def test_migration_refuses_to_overwrite_non_empty_profile(self) -> None:
        before = _make_legacy_install(self.root)
        existing = default_profile_dir(self.root)
        existing.mkdir(parents=True)
        marker_file = existing / "config.json"
        marker_file.write_text('{"theme": "light"}', encoding="utf-8")
        with self.assertRaises(MigrationError):
            migrate_legacy_data(self.root)
        self.assertEqual(marker_file.read_text(encoding="utf-8"), '{"theme": "light"}')
        for rel, content in before.items():
            self.assertEqual((self.root / rel).read_bytes(), content, rel)
        self.assertIsNone(migration_status(self.root))
        self.assertFalse(list((self.root / "backups").glob("migration-v1-*.zip")) if (self.root / "backups").exists() else [])

    def test_rollback_restores_backup_and_v1_service_still_reads_root(self) -> None:
        before = _make_legacy_install(self.root)
        result = migrate_legacy_data(self.root)
        backup = Path(result["backup"])
        restore_root = Path(self.tmp.name) / "restauration"
        restore_backup(backup, restore_root)
        for rel, content in before.items():
            self.assertEqual((restore_root / rel).read_bytes(), content, rel)
        # Retour arrière : l'ancienne version (v1.0) relit directement la racine, inchangée.
        service = NemesisService(data_dir=self.root, auto_legacy=False)
        try:
            self.assertEqual(service.db.get_setting("marqueur_v1"), "conserve")
            self.assertTrue((self.root / "data" / "nemesis.db").is_file())
        finally:
            service.stop()

    def test_restore_backup_rejects_path_traversal(self) -> None:
        archive = Path(self.tmp.name) / "malveillant.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("../evil.txt", "x")
        with self.assertRaises(MigrationError):
            restore_backup(archive, Path(self.tmp.name) / "cible")
        self.assertFalse((Path(self.tmp.name) / "evil.txt").exists())

    def test_core_runtime_auto_migrates_and_user_opens_migrated_profile(self) -> None:
        _make_legacy_install(self.root)
        core = CoreRuntime(self.root)
        try:
            self.assertTrue(core.migration.get("migrated"))  # type: ignore[union-attr]
            self.assertFalse(core.owner_configured())
            self.assertFalse(core_db_path(self.root).is_file())
            runtime = core.open_profile(start=False)
            try:
                self.assertEqual(runtime.service.db.get_setting("marqueur_v1"), "conserve")
                self.assertEqual(runtime.service.paths["db"].parent.parent.resolve(), default_profile_dir(self.root).resolve())
            finally:
                runtime.stop()
            # Les originaux v1.0 restent en place.
            self.assertTrue((self.root / "config.json").is_file())
            self.assertTrue((self.root / "data" / "nemesis.db").is_file())
        finally:
            core.close()


if __name__ == "__main__":
    unittest.main()
