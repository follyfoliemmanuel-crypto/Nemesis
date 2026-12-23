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

from nemesis.core.paths import core_db_path, core_secrets_path, default_profile_dir, profile_dir
from nemesis.identity import IdentityStore
from nemesis.runtime import (
    CoreRuntime,
    ProfileError,
    UserRuntime,
    create_profile,
    delete_profile,
    ensure_profile,
    list_profiles,
    rename_profile,
    validate_profile_id,
)


class ProfilesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_profile_validation_and_metadata_have_no_auth_data(self) -> None:
        for bad in ("", "..", ".", "../evil", "a/b", "a\\b", "Majuscule", "-x", "a" * 33, "avec espace"):
            with self.assertRaises(ProfileError, msg=bad):
                validate_profile_id(bad)
        profile = ensure_profile(self.root, "local", "Profil local")
        self.assertEqual(profile.id, "local")
        self.assertEqual(profile.display_name, "Profil local")
        self.assertTrue(profile.path.is_dir())
        meta_path = profile.path / "profile.json"
        self.assertTrue(meta_path.is_file())
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(set(meta.keys()), {"version", "id", "kind", "display_name"})
        self.assertEqual(meta["kind"], "local")
        serialized = meta_path.read_text(encoding="utf-8").lower()
        for forbidden in ("password", "secret", "totp", "token", "recovery", "hash"):
            self.assertNotIn(forbidden, serialized)
        # Aucun fichier de compte ou d'authentification dans le profil.
        self.assertFalse((profile.path / "core.db").exists())

    def test_create_list_rename_delete_profiles_without_login(self) -> None:
        ensure_profile(self.root, "local")
        created = create_profile(self.root, "travail", "Travail")
        self.assertEqual(created.display_name, "Travail")
        with self.assertRaises(ProfileError):
            create_profile(self.root, "travail")
        with self.assertRaises(ProfileError):
            create_profile(self.root, "Local")  # identifiant normalisé refusé (majuscule)
        profiles = list_profiles(self.root)
        self.assertEqual([p.id for p in profiles], ["local", "travail"])
        renamed = rename_profile(self.root, "travail", "Bureau")
        self.assertEqual(renamed.display_name, "Bureau")
        with self.assertRaises(ProfileError):
            rename_profile(self.root, "travail", "   ")
        with self.assertRaises(ProfileError):
            rename_profile(self.root, "absent", "X")
        with self.assertRaises(ProfileError):
            delete_profile(self.root, "local")
        delete_profile(self.root, "travail")
        self.assertEqual([p.id for p in list_profiles(self.root)], ["local"])
        with self.assertRaises(ProfileError):
            delete_profile(self.root, "travail")


class CoreAndUserRuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "install"
        self.core = CoreRuntime(self.root, auto_migrate=False)

    def tearDown(self) -> None:
        try:
            self.core.close()
        finally:
            self.tmp.cleanup()

    def test_user_starts_without_account_password_or_core_db(self) -> None:
        self.assertFalse(core_db_path(self.root).exists())
        self.assertFalse(core_secrets_path(self.root).exists())
        self.assertFalse(self.core.owner_configured())
        runtime = self.core.open_profile(start=True)
        try:
            self.assertIsInstance(runtime, UserRuntime)
            self.assertEqual(runtime.profile_id, "local")
            self.assertTrue(default_profile_dir(self.root).is_dir())
            self.assertTrue((runtime.service.paths["root"] / "config.json").is_file())
            self.assertTrue((runtime.service.paths["root"] / "data" / "nemesis.db").is_file())
            self.assertEqual(runtime.service.permissions.check("files.read"), "allowed")
        finally:
            runtime.stop()
        # NEMESIS USER n'a créé ni base ADMIN ni secrets ADMIN.
        self.assertFalse(core_db_path(self.root).exists())
        self.assertFalse(core_secrets_path(self.root).exists())
        self.assertEqual(self.core.profiles()[0].id, "local")

    def test_profiles_are_isolated_and_have_no_shared_data(self) -> None:
        runtime_a = self.core.open_profile("local", start=False)
        runtime_b = self.core.open_profile("travail", start=False)
        try:
            runtime_a.service.db.set_setting("profil_marqueur", "A-uniquement")
            runtime_b.service.db.set_setting("profil_marqueur", "B-uniquement")
            self.assertEqual(runtime_a.service.db.get_setting("profil_marqueur"), "A-uniquement")
            self.assertEqual(runtime_b.service.db.get_setting("profil_marqueur"), "B-uniquement")
            db_a = runtime_a.service.paths["db"].resolve()
            db_b = runtime_b.service.paths["db"].resolve()
            self.assertNotEqual(db_a, db_b)
            self.assertEqual(db_a.parent.parent, profile_dir("local", self.root).resolve())
            self.assertEqual(db_b.parent.parent, profile_dir("travail", self.root).resolve())
            # Les répertoires racine de service sont les dossiers de profil, pas core/.
            self.assertNotEqual(runtime_a.service.paths["root"].resolve(), self.root.resolve())
            self.assertNotIn("core", runtime_a.service.paths["root"].resolve().parts)
            # La configuration IA/services n'est pas dupliquée dans core/.
            self.assertFalse((self.root / "core" / "config.json").exists())
        finally:
            runtime_a.stop()
            runtime_b.stop()
        # Supprimer un profil secondaire ne touche pas le profil local.
        data_b = profile_dir("travail", self.root)
        data_local = profile_dir("local", self.root)
        delete_profile(self.root, "travail")
        self.assertFalse(data_b.exists())
        self.assertTrue((data_local / "data" / "nemesis.db").is_file())

    def test_global_ceilings_apply_to_user_profiles(self) -> None:
        # Plafond fixé côté données système/administrateur.
        store = IdentityStore(core_db_path(self.root))
        try:
            store.set_ceiling("files.read", "denied", "[]", updated_by="owner")
            store.set_ceiling("files.organize", "confirm", "[]", updated_by="owner")
        finally:
            store.close()
        self.core.refresh_ceilings()
        runtime = self.core.open_profile("local", start=False)
        try:
            self.assertEqual(runtime.service.permissions.check("files.read"), "denied")
            self.assertEqual(runtime.service.permissions.check("files.organize"), "confirm")
            with self.assertRaises(ValueError):
                runtime.service.permissions.set("files.organize", "allowed")
            # Les capacités verrouillées restent denied malgré un plafond forgé.
            store = IdentityStore(core_db_path(self.root))
            try:
                store.set_ceiling("files.delete", "allowed", "[]", updated_by="owner")
            finally:
                store.close()
            self.core.refresh_ceilings()
            self.assertEqual(runtime.service.permissions.check("files.delete"), "denied")
            # Retrait du plafond : la permission locale par défaut redevient effective.
            store = IdentityStore(core_db_path(self.root))
            try:
                store.delete_ceiling("files.read")
            finally:
                store.close()
            runtime.refresh_ceilings()
            self.assertEqual(runtime.service.permissions.check("files.read"), "allowed")
        finally:
            runtime.stop()

    def test_ceiling_provider_fails_closed_on_corrupted_core_db(self) -> None:
        core_db_path(self.root).write_bytes(b"ceci n'est pas une base sqlite valide")
        corrupt_core = CoreRuntime(self.root, auto_migrate=False)
        try:
            runtime = corrupt_core.open_profile("local", start=False)
            try:
                self.assertEqual(runtime.service.permissions.check("files.read"), "denied")
                with self.assertRaises(ValueError):
                    runtime.service.permissions.set("files.read", "allowed")
            finally:
                runtime.stop()
        finally:
            corrupt_core.close()

    def test_user_runtime_exposes_no_admin_identity_surface(self) -> None:
        runtime = self.core.open_profile("local", start=False)
        try:
            # Le pont USER (façade de service) ne contient aucune méthode d'administration.
            for forbidden in (
                "create_user",
                "list_users",
                "set_user_disabled",
                "set_permission_ceiling",
                "auth_service",
                "owner_configured",
            ):
                self.assertFalse(hasattr(runtime.service, forbidden), forbidden)
            # Le runtime USER ne crée pas de session ni de jeton.
            self.assertFalse(hasattr(runtime, "token"))
            self.assertFalse((self.core.root / "core" / "core.db").exists())
        finally:
            runtime.stop()

    def test_owner_enrollment_is_independent_and_optional_for_user(self) -> None:
        # Un utilisateur peut ouvrir son profil même si aucun propriétaire n'est configuré.
        runtime = self.core.open_profile("local", start=False)
        runtime.stop()
        self.assertFalse(self.core.owner_configured())
        # L'ouverture de l'administration crée la base propriétaire séparément.
        auth = self.core.auth_service()
        self.assertIsNotNone(auth)
        self.assertTrue(core_db_path(self.root).is_file())
        self.assertFalse(self.core.owner_configured())
        self.assertEqual(auth.store.count_unused_recovery_codes(), 0)


class DesktopModeHardeningTests(unittest.TestCase):
    def test_instance_mutex_names_are_distinct_per_mode_and_profile(self) -> None:
        from nemesis import app as app_module

        user_local = app_module.instance_mutex_name(False, "local")
        user_work = app_module.instance_mutex_name(False, "travail")
        admin = app_module.instance_mutex_name(True, "local")
        self.assertTrue(user_local.startswith("Local\\"))
        self.assertNotEqual(user_local, user_work)
        self.assertNotEqual(admin, user_local)
        self.assertIn("ADMIN", admin)
        self.assertNotIn("..", app_module.instance_mutex_name(False, "../evil"))
        self.assertNotEqual(
            app_module.instance_mutex_name(False, "../evil"),
            app_module.instance_mutex_name(False, "evil"),
        )

    def test_resolve_ui_url_routes_user_and_admin_pages(self) -> None:
        from nemesis import app as app_module

        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp) / "ui-dist"
            dist.mkdir()
            (dist / "index.html").write_text("<html></html>", encoding="utf-8")
            (dist / "admin.html").write_text("<html></html>", encoding="utf-8")

            def fake_resource(relative: str) -> Path:
                return Path(tmp) / relative

            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("NEMESIS_UI_DEV_URL", None)
                with mock.patch.object(app_module, "resource_path", side_effect=fake_resource):
                    self.assertTrue(app_module.resolve_ui_url(False).endswith("/index.html"))
                    self.assertTrue(app_module.resolve_ui_url(True).endswith("/admin.html"))
                with mock.patch.dict(os.environ, {"NEMESIS_UI_DEV_URL": "http://localhost:5173"}):
                    self.assertEqual(app_module.resolve_ui_url(False), "http://localhost:5173")
                    self.assertEqual(
                        app_module.resolve_ui_url(True), "http://localhost:5173/admin.html"
                    )
            (dist / "admin.html").unlink()
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("NEMESIS_UI_DEV_URL", None)
                with mock.patch.object(app_module, "resource_path", side_effect=fake_resource):
                    self.assertTrue(app_module.resolve_ui_url(False).endswith("/index.html"))
                    with self.assertRaises(FileNotFoundError):
                        app_module.resolve_ui_url(True)


if __name__ == "__main__":
    unittest.main()
