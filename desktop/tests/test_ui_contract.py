"""Chaque méthode appelée par l'interface doit exister sur le bon pont Python.

Une page qui appelle une méthode absente compile sans erreur mais ne fonctionne pas :
ce test lit le code TypeScript et compare avec les ponts réels.
"""
from __future__ import annotations

import inspect
import re
import unittest
from pathlib import Path

from nemesis.api.admin_bridge import AdminBridge
from nemesis.api.user_bridge import UserBridge

SRC = Path(__file__).resolve().parent.parent / "ui-src" / "src"
_GENERIC = r"(?:<(?:[^<>()]|<[^<>]*>)*>)?"
_CALL = re.compile(r"\bcall" + _GENERIC + r"\(\s*'([a-z_]+)'")
# Côté client, `run('clé', …)` ne désigne qu'une clé d'attente : seul `run` de l'admin nomme une méthode.
_RUN = re.compile(r"\brun" + _GENERIC + r"\(\s*'([a-z_]+)'")
_METHOD_LITERAL = re.compile(r"'([a-z]+(?:_[a-z]+)+)'")


def _methods(bridge: type) -> set:
    return {name for name, _ in inspect.getmembers(bridge, callable) if not name.startswith("_")}


def _calls(files, *patterns) -> dict:
    found: dict = {}
    for path in files:
        text = path.read_text(encoding="utf-8")
        for pattern in patterns:
            for name in pattern.findall(text):
                found.setdefault(name, path.name)
    return found


class UiContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.admin_files = sorted((SRC / "admin").rglob("*.tsx"))
        self.user_files = [
            p for p in sorted(SRC.rglob("*.ts*")) if "admin" not in p.relative_to(SRC).parts and p.name != "main-admin.tsx"
        ]

    def test_client_calls_exist_on_user_bridge(self) -> None:
        calls = _calls(self.user_files, _CALL)
        self.assertGreater(len(calls), 20)
        self.assertEqual({}, {k: v for k, v in calls.items() if k not in _methods(UserBridge)})

    def test_admin_calls_exist_on_admin_bridge(self) -> None:
        calls = _calls(self.admin_files, _CALL, _RUN)
        # `act(clé, message, 'methode', …)` : la méthode est le premier nom en snake_case après le message.
        for path in self.admin_files:
            for chunk in re.split(r"\bact" + _GENERIC + r"\(", path.read_text(encoding="utf-8"))[1:]:
                match = _METHOD_LITERAL.search(chunk[:300])
                if match:
                    calls.setdefault(match.group(1), path.name)
        self.assertGreater(len(calls), 25)
        self.assertEqual({}, {k: v for k, v in calls.items() if k not in _methods(AdminBridge)})

    def test_interface_never_calls_the_network_itself(self) -> None:
        """Tout passe par les ponts : l'interface ne contacte aucun serveur directement."""
        pattern = re.compile(r"\bfetch\(|XMLHttpRequest|new WebSocket|react-router")
        bad = [p.name for p in SRC.rglob("*.ts*") if pattern.search(p.read_text(encoding="utf-8"))]
        self.assertEqual([], bad)

    def test_audit_actions_have_a_plain_name(self) -> None:
        """Le journal admin parle français : aucune action ne s'affiche sous son code interne."""
        kernel = SRC.parent.parent / "nemesis"
        code = "".join((kernel / name).read_text(encoding="utf-8") for name in ("admin/service.py", "identity/auth.py"))
        actions = set(re.findall(r'"((?:owner|auth)\.[a-z_]+|admin\.[a-z]+_[a-z_]+)"', code))
        journal = (SRC / "admin" / "screens" / "Journal.tsx").read_text(encoding="utf-8")
        self.assertGreater(len(actions), 25)
        self.assertEqual([], sorted(a for a in actions if f"'{a}':" not in journal))

    def test_interface_waits_for_a_filled_bridge(self) -> None:
        """pywebview crée d'abord un pont vide : le croire prêt affichait « Méthode du noyau indisponible »."""
        bridge = (SRC / "lib" / "bridge.ts").read_text(encoding="utf-8")
        self.assertIn("Object.keys(window.pywebview?.api ?? {}).length > 0", bridge)


if __name__ == "__main__":
    unittest.main()
