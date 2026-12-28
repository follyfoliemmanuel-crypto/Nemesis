"""Essais RÉELS et facultatifs des fournisseurs d'IA. Ignorés par défaut.

Pour les lancer, dans une fenêtre PowerShell ouverte par toi, dossier desktop :

    $env:NEMESIS_TEST_REAL_AI = "1"
    $env:GROQ_API_KEY = "…"      # seulement les fournisseurs à essayer
    .venv\\Scripts\\python.exe -m unittest tests.test_real_providers -v

Les clés viennent uniquement de ces variables : celles enregistrées dans NEMESIS ne sont ni lues ni modifiées,
et rien n'est écrit sur le disque. Chaque essai envoie une seule courte question.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

TESTS_ROOT = Path(__file__).resolve().parent
if str(TESTS_ROOT) not in sys.path:
    sys.path.insert(0, str(TESTS_ROOT))

from test_ai_gateway import AIGatewayTests as _Base

QUESTION = [{"role": "user", "content": "Réponds seulement par le mot : bonjour"}]


@unittest.skipUnless(os.environ.get("NEMESIS_TEST_REAL_AI") == "1", "essais réels non demandés")
class RealProviderTests(unittest.TestCase):
    setUp = _Base.setUp
    tearDown = _Base.tearDown
    make_gateway = _Base.make_gateway

    def check(self, provider: str, key_variable: str | None = None) -> None:
        if key_variable:
            key = os.environ.get(key_variable)
            if not key:
                self.skipTest(f"{key_variable} absente")
            self.gateway.set_key(provider, key)
        prefix = provider.upper()
        options = {"model": os.environ.get(f"NEMESIS_TEST_{prefix}_MODEL")}
        if provider in ("openai", "ollama"):
            options["base_url"] = os.environ.get(f"NEMESIS_TEST_{prefix}_URL")
        self.gateway.update_provider(provider, enabled=True, **options)
        probe = self.gateway.probe(provider)
        self.assertTrue(probe["ok"], probe["message"])
        self.assertTrue(self.gateway.invoke(provider, QUESTION, profile_id="local").strip())

    def test_ollama(self) -> None:
        self.check("ollama")

    def test_gemini(self) -> None:
        self.check("gemini", "GEMINI_API_KEY")

    def test_groq(self) -> None:
        self.check("groq", "GROQ_API_KEY")

    def test_openai_compatible(self) -> None:
        self.check("openai", "OPENAI_API_KEY")


del _Base


if __name__ == "__main__":
    unittest.main()
