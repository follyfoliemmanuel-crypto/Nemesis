from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

from nemesis.core.db import LocalDatabase
from nemesis.security.permissions import LOCKED_CAPABILITIES, PermissionManager


class PermissionCeilingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = LocalDatabase(self.root / "data" / "nemesis.db")
        self.ceilings: dict = {}
        self.pm = PermissionManager(self.db, {}, ceilings_provider=self._provider)

    def tearDown(self) -> None:
        self.db.close()
        self.tmp.cleanup()

    def _provider(self):
        return self.ceilings

    def test_without_provider_behavior_unchanged(self) -> None:
        pm = PermissionManager(self.db, {})
        self.assertEqual(pm.check("files.read"), "allowed")
        self.assertEqual(pm.check("files.move"), "confirm")
        pm.set("files.move", "allowed", scopes=[str(self.root)])
        self.assertEqual(pm.check("files.move"), "allowed")
        pm.set("files.move", "confirm")
        self.assertEqual(pm.check("files.move", override="auto"), "allowed")
        self.assertEqual(pm.check("files.delete"), "denied")

    def test_denied_ceiling_blocks_local_permission_and_set(self) -> None:
        self.ceilings["files.move"] = "denied"
        self.assertEqual(self.pm.check("files.move"), "denied")
        with self.assertRaises(ValueError):
            self.pm.set("files.move", "allowed")
        with self.assertRaises(ValueError):
            self.pm.set("files.move", "confirm")
        self.pm.set("files.move", "denied")
        self.assertEqual(self.pm.check("files.move"), "denied")

    def test_confirm_ceiling_caps_allowed_and_auto_override(self) -> None:
        self.ceilings["files.move"] = "allowed"
        self.pm.set("files.move", "allowed")
        self.assertEqual(self.pm.check("files.move"), "allowed")
        self.ceilings["files.move"] = "confirm"
        self.assertEqual(self.pm.check("files.move"), "confirm")
        # Même une confirmation déjà approuvée (override auto) reste plafonnée.
        self.assertEqual(self.pm.check("files.move", override="auto"), "confirm")
        self.ceilings["files.move"] = "denied"
        self.assertEqual(self.pm.check("files.move", override="auto"), "denied")

    def test_local_preference_cannot_exceed_ceiling_at_set_time(self) -> None:
        self.ceilings["files.rename"] = "confirm"
        with self.assertRaises(ValueError):
            self.pm.set("files.rename", "allowed")
        self.pm.set("files.rename", "confirm")
        self.pm.set("files.rename", "denied")
        self.assertEqual(self.pm.check("files.rename"), "denied")

    def test_locked_capabilities_stay_denied_even_with_forged_ceiling(self) -> None:
        self.ceilings["files.delete"] = "allowed"
        self.ceilings["programs.execute"] = "confirm"
        for capability in LOCKED_CAPABILITIES:
            self.assertEqual(self.pm.check(capability), "denied")
            with self.assertRaises(ValueError):
                self.pm.set(capability, "allowed")
            with self.assertRaises(ValueError):
                self.pm.set(capability, "confirm")
            self.pm.set(capability, "denied")
        # Même une altération directe de la base ne peut rouvrir une capacité verrouillée.
        self.db.execute("UPDATE permissions SET mode = 'allowed' WHERE capability = 'files.delete'")
        self.assertEqual(self.pm.check("files.delete"), "denied")

    def test_provider_failure_or_invalid_value_fails_closed(self) -> None:
        def broken_provider():
            raise RuntimeError("panne du fournisseur de plafonds")

        pm_broken = PermissionManager(self.db, {}, ceilings_provider=broken_provider)
        self.assertEqual(pm_broken.check("files.read"), "denied")
        with self.assertRaises(ValueError):
            pm_broken.set("files.read", "allowed")

        pm_bad_type = PermissionManager(self.db, {}, ceilings_provider=lambda: ["files.read"])
        self.assertEqual(pm_bad_type.check("files.read"), "denied")

        pm_bad_value = PermissionManager(self.db, {}, ceilings_provider=lambda: {"files.read": "inconnu"})
        self.assertEqual(pm_bad_value.check("files.read"), "denied")

    def test_scopes_still_enforced_under_ceiling(self) -> None:
        allowed_root = self.root / "Autorisé"
        allowed_root.mkdir()
        outside = self.root / "Ailleurs"
        outside.mkdir()
        self.ceilings["files.move"] = "confirm"
        self.pm.set("files.move", "confirm", scopes=[str(allowed_root)])
        self.assertEqual(self.pm.check("files.move", target_path=allowed_root / "a.txt"), "confirm")
        self.assertEqual(self.pm.check("files.move", target_path=outside / "a.txt"), "denied")
        self.assertEqual(
            self.pm.check("files.move", target_path=allowed_root / "a.txt", override="auto"),
            "confirm",
        )

    def test_unknown_capability_and_invalid_mode(self) -> None:
        self.assertEqual(self.pm.check("inconnue.capacite"), "denied")
        with self.assertRaises(ValueError):
            self.pm.set("inconnue.capacite", "allowed")
        with self.assertRaises(ValueError):
            self.pm.set("files.read", "peut-etre")


if __name__ == "__main__":
    unittest.main()
