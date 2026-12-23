from __future__ import annotations

import json
import re
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

from nemesis.core.paths import (
    core_db_path,
    core_secrets_path,
    ensure_dirs,
    user_profile_dir,
    users_dir,
)
from nemesis.identity import (
    ADMIN_CAPABILITIES,
    CORE_SCHEMA_VERSION,
    INVALID_CREDENTIALS,
    RECOVERY_ERROR,
    SENSITIVE_CAPABILITIES,
    AuthError,
    AuthenticationRequired,
    AuthService,
    IdentityStore,
    PolicyError,
    ReauthRequired,
    effective_mode,
    most_restrictive,
    validate_ceiling,
)
from nemesis.identity import passwords, recovery, totp
from nemesis.identity.sessions import SessionContext

OWNER_PASSWORD = "Correct-Horse-Battery-42!"
OWNER_PASSWORD_2 = "Nouveau-Cheval-Batterie-84!"
USER_PASSWORD = "Soleil-Rouge-42!"
CODE_RE = re.compile(r"^[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$")


class FakeClock:
    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.t = float(start)

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> float:
        self.t += float(seconds)
        return self.t


class MemorySecrets:
    def __init__(self) -> None:
        self.data: dict = {}

    def get(self, key: str):
        return self.data.get(key)

    def set(self, key: str, value: str) -> None:
        if value:
            self.data[key] = value
        else:
            self.data.pop(key, None)

    def delete(self, key: str) -> None:
        self.data.pop(key, None)

    def has(self, key: str) -> bool:
        return bool(self.data.get(key))

    def keys(self):
        return list(self.data)

    def clear(self) -> None:
        self.data.clear()


class PasswordTests(unittest.TestCase):
    def test_hash_and_verify(self) -> None:
        first = passwords.hash_password("Correct-Horse-Battery-42!")
        second = passwords.hash_password("Correct-Horse-Battery-42!")
        self.assertTrue(first.startswith("scrypt$16384$8$1$"))
        self.assertNotIn("Correct-Horse", first)
        self.assertNotEqual(first, second)  # sel aléatoire
        self.assertTrue(passwords.verify_password("Correct-Horse-Battery-42!", first))
        self.assertTrue(passwords.verify_password("Correct-Horse-Battery-42!", second))
        self.assertFalse(passwords.verify_password("Mauvais-Mot-De-Passe-42!", first))
        self.assertFalse(passwords.verify_password("", first))

    def test_verify_rejects_malformed_or_unsafe_parameters(self) -> None:
        for bad in (
            "",
            "pas-un-hash",
            "bcrypt$1$2$3$4$5",
            "scrypt$16384$8$1$%%%%$%%%%",
            "scrypt$1$8$1$c2FsdHNhbHRzYWx0$aGFzaA==",
            f"scrypt$99999999$8$1${passwords.hash_password('x').split('$')[4]}$abcd",
        ):
            self.assertFalse(passwords.verify_password("Correct-Horse-Battery-42!", bad), bad)

    def test_password_policy(self) -> None:
        passwords.validate_password_policy("Correct-Horse-Battery-42!", "owner", username="owner")
        passwords.validate_password_policy("Soleil-Rouge-42!", "user", username="alice")
        with self.assertRaises(ValueError):
            passwords.validate_password_policy("Court-42!", "owner", username="owner")
        with self.assertRaises(ValueError):
            passwords.validate_password_policy("Court-4", "user", username="alice")
        with self.assertRaises(ValueError):
            passwords.validate_password_policy("abcdefghijklmnop", "owner", username="owner")  # 1 classe
        with self.assertRaises(ValueError):
            passwords.validate_password_policy("Abcdefghijkl", "owner", username="owner")  # 2 classes < 3
        with self.assertRaises(ValueError):
            passwords.validate_password_policy("Nemesis-12345!", "owner", username="owner")
        with self.assertRaises(ValueError):
            passwords.validate_password_policy("Soleil-owner-42!", "owner", username="owner")
        with self.assertRaises(ValueError):
            passwords.validate_password_policy("aaaaaaaaaaaa", "owner", username="owner")
        with self.assertRaises(ValueError):
            passwords.validate_password_policy("A" * 300 + "b1!", "owner", username="owner")


class TotpTests(unittest.TestCase):
    def test_rfc6238_reference_vectors(self) -> None:
        # Secret RFC 6238 (ASCII "12345678901234567890") encodé en base32.
        import base64

        secret = base64.b32encode(b"12345678901234567890").decode("ascii")
        self.assertEqual(totp.hotp(secret, 59 // 30, digits=8), "94287082")
        self.assertEqual(totp.hotp(secret, 1111111109 // 30, digits=8), "07081804")
        self.assertEqual(totp.hotp(secret, 20000000000 // 30, digits=8), "65353130")

    def test_generate_verify_window_and_replay(self) -> None:
        secret = totp.generate_secret()
        now = 1_700_000_000.0
        code = totp.totp_at(secret, now)
        self.assertEqual(len(code), 6)
        self.assertTrue(code.isdigit())
        step = totp.time_step(now)
        self.assertEqual(totp.verify_code(secret, code, now=now), step)
        # Fenêtre ±1 acceptée
        self.assertEqual(totp.verify_code(secret, totp.totp_at(secret, now - 30), now=now), step - 1)
        self.assertEqual(totp.verify_code(secret, totp.totp_at(secret, now + 30), now=now), step + 1)
        # Hors fenêtre refusé
        self.assertIsNone(totp.verify_code(secret, totp.totp_at(secret, now - 60), now=now))
        self.assertIsNone(totp.verify_code(secret, totp.totp_at(secret, now + 60), now=now))
        # Mauvais format / mauvais code
        self.assertIsNone(totp.verify_code(secret, "abcdef", now=now))
        self.assertIsNone(totp.verify_code(secret, None, now=now))
        other = totp.generate_secret()
        wrong = totp.totp_at(other, now + 300)
        self.assertNotEqual(wrong, code)
        if wrong != code:
            self.assertIsNone(totp.verify_code(secret, wrong, now=now + 300))
        # Anti-rejeu : pas déjà utilisé ou antérieur refusé
        self.assertIsNone(totp.verify_code(secret, code, now=now, last_used_step=step))
        next_code = totp.totp_at(secret, now + 30)
        self.assertIsNone(totp.verify_code(secret, next_code, now=now + 30, last_used_step=step + 1))
        self.assertEqual(totp.verify_code(secret, next_code, now=now + 30, last_used_step=step), step + 1)

    def test_uri_format(self) -> None:
        secret = totp.generate_secret()
        uri = totp.build_uri(secret, "owner")
        self.assertTrue(uri.startswith("otpauth://totp/NEMESIS:owner?"))
        self.assertIn(f"secret={secret}", uri)
        self.assertIn("issuer=NEMESIS", uri)
        self.assertIn("algorithm=SHA1", uri)
        self.assertIn("digits=6", uri)
        self.assertIn("period=30", uri)


class IdentityTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.clock = FakeClock()
        self.secrets = MemorySecrets()
        self.db_path = core_db_path(self.root)
        self.auth = AuthService(
            self.db_path,
            self.secrets,
            idle_timeout=300,
            absolute_timeout=8 * 3600,
            reauth_window=120,
            now=self.clock,
        )

    def tearDown(self) -> None:
        try:
            self.auth.close()
        except Exception:
            pass
        self.tmp.cleanup()

    # ------------------------------------------------------------------ helpers
    def _enroll_owner(self, username: str = "owner", password: str = OWNER_PASSWORD):
        bundle = self.auth.begin_owner_enrollment(username, password, "Propriétaire")
        secret = bundle["totp_secret"]
        confirmed = self.auth.confirm_owner_enrollment(totp.totp_at(secret, self.clock.t))
        return bundle, secret, confirmed

    def _login_owner(self, secret: str, password: str = OWNER_PASSWORD, advance: float = 30) -> dict:
        self.clock.advance(advance)
        return self.auth.login("owner", password, totp.totp_at(secret, self.clock.t))

    def _owner_session(self, password: str = OWNER_PASSWORD):
        bundle, secret, _ = self._enroll_owner(password=password)
        login = self._login_owner(secret, password)
        return bundle, secret, login["token"]

    def _assert_no_secret_values(self, *values: str) -> None:
        serialized = json.dumps(self.auth.store.list_audit(1000), ensure_ascii=False, default=str)
        for value in values:
            self.assertNotIn(value, serialized)


class OwnerEnrollmentTests(IdentityTestCase):
    def test_enrollment_bundle_is_shown_once_and_secret_not_in_db(self) -> None:
        bundle = self.auth.begin_owner_enrollment("owner", OWNER_PASSWORD, "Propriétaire")
        user = bundle["user"]
        secret = bundle["totp_secret"]
        codes = bundle["recovery_codes"]
        self.assertEqual(user["role"], "owner")
        self.assertFalse(user["totp_enabled"])
        self.assertFalse(user["disabled"])
        self.assertEqual(len(codes), 10)
        self.assertEqual(len(set(codes)), 10)
        for code in codes:
            self.assertRegex(code, CODE_RE)
        self.assertTrue(bundle["totp_uri"].startswith("otpauth://totp/NEMESIS:owner?"))
        self.assertEqual(self.secrets.get(f"identity.totp.{user['id']}"), secret)
        for forbidden in ("password_hash", "totp_secret", "recovery_codes", "failed_attempts", "locked_until"):
            self.assertNotIn(forbidden, user)
        # La base ne contient ni le mot de passe, ni le secret TOTP, ni les codes en clair.
        self.auth.store.execute("PRAGMA wal_checkpoint(FULL)")
        raw_db = self.db_path.read_bytes()
        self.assertNotIn(secret.encode("ascii"), raw_db)
        self.assertNotIn(recovery.normalize_code(codes[0]).encode("ascii"), raw_db)
        self.assertNotIn(OWNER_PASSWORD.encode("utf-8"), raw_db)
        rows = self.auth.store.unused_recovery_codes(user["id"])
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(row["code_hash"].startswith("scrypt$") for row in rows))
        self._assert_no_secret_values(secret, codes[0], OWNER_PASSWORD)

    def test_login_refused_until_totp_enrollment_confirmed(self) -> None:
        bundle = self.auth.begin_owner_enrollment("owner", OWNER_PASSWORD)
        secret = bundle["totp_secret"]
        with self.assertRaises(AuthError) as ctx:
            self.auth.login("owner", OWNER_PASSWORD, totp.totp_at(secret, self.clock.t))
        self.assertIn("incomplète", str(ctx.exception))
        with self.assertRaises(AuthError):
            self.auth.confirm_owner_enrollment("000000")
        confirmed = self.auth.confirm_owner_enrollment(totp.totp_at(secret, self.clock.t))
        self.assertTrue(confirmed["confirmed"])
        self.assertTrue(confirmed["user"]["totp_enabled"])
        # Le code de confirmation ne peut pas être rejoué pour la connexion.
        with self.assertRaises(AuthError):
            self.auth.login("owner", OWNER_PASSWORD, totp.totp_at(secret, self.clock.t))
        self.clock.advance(30)
        login = self.auth.login("owner", OWNER_PASSWORD, totp.totp_at(secret, self.clock.t))
        self.assertIn("token", login)

    def test_owner_login_requires_totp_and_rejects_bad_code(self) -> None:
        bundle, secret, _ = self._enroll_owner()
        with self.assertRaises(AuthError) as ctx:
            self.auth.login("owner", OWNER_PASSWORD, None)
        self.assertEqual(str(ctx.exception), INVALID_CREDENTIALS)
        self.clock.advance(30)
        with self.assertRaises(AuthError) as ctx:
            self.auth.login("owner", OWNER_PASSWORD, "000000")
        self.assertEqual(str(ctx.exception), INVALID_CREDENTIALS)
        login = self.auth.login("owner", OWNER_PASSWORD, totp.totp_at(secret, self.clock.t))
        self.assertIn("token", login)
        self.assertEqual(login["session"]["user"]["username"], "owner")
        self._assert_no_secret_values(secret, OWNER_PASSWORD)

    def test_pending_owner_enrollment_can_be_restarted(self) -> None:
        first = self.auth.begin_owner_enrollment("owner", OWNER_PASSWORD)
        secret1 = first["totp_secret"]
        codes1 = set(first["recovery_codes"])
        second = self.auth.begin_owner_enrollment("owner", OWNER_PASSWORD, "Propriétaire")
        secret2 = second["totp_secret"]
        codes2 = set(second["recovery_codes"])
        self.assertNotEqual(secret1, secret2)
        self.assertTrue(codes1.isdisjoint(codes2))
        self.assertEqual(self.secrets.get(f"identity.totp.{second['user']['id']}"), secret2)
        self.assertEqual(self.auth.store.count_users(), 1)
        with self.assertRaises(AuthError):
            self.auth.confirm_owner_enrollment(totp.totp_at(secret1, self.clock.t))
        self.auth.confirm_owner_enrollment(totp.totp_at(secret2, self.clock.t))
        self.clock.advance(30)
        self.assertIn("token", self.auth.login("owner", OWNER_PASSWORD, totp.totp_at(secret2, self.clock.t)))

    def test_single_owner_and_weak_registration_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.auth.begin_owner_enrollment("owner", "court")
        with self.assertRaises(ValueError):
            self.auth.begin_owner_enrollment("a b", OWNER_PASSWORD)
        with self.assertRaises(ValueError):
            self.auth.begin_owner_enrollment("ab", OWNER_PASSWORD)
        self._enroll_owner()
        with self.assertRaises(AuthError):
            self.auth.begin_owner_enrollment("second", OWNER_PASSWORD)
        self.assertEqual(self.auth.store.count_users(), 1)
        self.assertEqual(self.auth.store.get_owner()["role"], "owner")

    def test_owner_cannot_be_disabled(self) -> None:
        bundle, secret, token = self._owner_session()
        with self.assertRaises(AuthError):
            self.auth.set_user_disabled(token, bundle["user"]["id"], True)
        me = self.auth.session_info(token)
        self.assertFalse(me["user"]["disabled"])


class LockoutTests(IdentityTestCase):
    def test_progressive_lockout_persists_across_restart(self) -> None:
        bundle, secret, _ = self._enroll_owner()
        owner_id = bundle["user"]["id"]
        for _ in range(4):
            with self.assertRaises(AuthError) as ctx:
                self.auth.login("owner", "Mauvais-Mot-De-Passe-99!")
            self.assertEqual(str(ctx.exception), INVALID_CREDENTIALS)
            self.assertIsNone(self.auth.store.get_user(owner_id)["locked_until"])
        with self.assertRaises(AuthError) as ctx:
            self.auth.login("owner", "Mauvais-Mot-De-Passe-99!")
        self.assertEqual(str(ctx.exception), INVALID_CREDENTIALS)
        locked = self.auth.store.get_user(owner_id)
        self.assertEqual(locked["failed_attempts"], 5)
        self.assertAlmostEqual(locked["locked_until"], self.clock.t + 60, places=3)
        # Mot de passe correct + TOTP valide refusés pendant le verrouillage.
        self.clock.advance(30)
        with self.assertRaises(AuthError) as ctx:
            self.auth.login("owner", OWNER_PASSWORD, totp.totp_at(secret, self.clock.t))
        self.assertEqual(str(ctx.exception), INVALID_CREDENTIALS)
        # Verrouillage persistant après recréation du service (même base).
        self.auth.close()
        self.auth = AuthService(self.db_path, self.secrets, idle_timeout=300, absolute_timeout=8 * 3600, reauth_window=120, now=self.clock)
        with self.assertRaises(AuthError):
            self.auth.login("owner", OWNER_PASSWORD, totp.totp_at(secret, self.clock.t))
        # Après expiration, la connexion réussit et remet les compteurs à zéro.
        self.clock.advance(31)
        self.assertIn("token", self.auth.login("owner", OWNER_PASSWORD, totp.totp_at(secret, self.clock.t)))
        reset = self.auth.store.get_user(owner_id)
        self.assertEqual(reset["failed_attempts"], 0)
        self.assertIsNone(reset["locked_until"])
        entries = self.auth.store.list_audit(200)
        auth_failures = [e for e in entries if e["action"] == "auth.login" and e["result"] == "denied"]
        self.assertTrue(any(e["details"].get("lock_seconds") == 60 for e in auth_failures))

    def test_backoff_increases_after_lock_expiry(self) -> None:
        bundle, secret, _ = self._enroll_owner()
        owner_id = bundle["user"]["id"]
        for _ in range(5):
            with self.assertRaises(AuthError):
                self.auth.login("owner", "Mauvais-Mot-De-Passe-99!")
        self.clock.advance(61)
        with self.assertRaises(AuthError):
            self.auth.login("owner", "Mauvais-Mot-De-Passe-99!")
        locked = self.auth.store.get_user(owner_id)
        self.assertEqual(locked["failed_attempts"], 6)
        self.assertAlmostEqual(locked["locked_until"], self.clock.t + 120, places=3)

    def test_generic_error_does_not_reveal_account_existence(self) -> None:
        self._enroll_owner()
        messages = []
        for username, password in (
            ("inconnu", "Mauvais-Mot-De-Passe-99!"),
            ("owner", "Mauvais-Mot-De-Passe-99!"),
        ):
            with self.assertRaises(AuthError) as ctx:
                self.auth.login(username, password)
            messages.append(str(ctx.exception))
        self.assertEqual(messages[0], messages[1])
        self.assertEqual(messages[0], INVALID_CREDENTIALS)

    def test_totp_failures_count_toward_lockout(self) -> None:
        bundle, secret, _ = self._enroll_owner()
        owner_id = bundle["user"]["id"]
        for _ in range(5):
            with self.assertRaises(AuthError):
                self.auth.login("owner", OWNER_PASSWORD, "000000")
        locked = self.auth.store.get_user(owner_id)
        self.assertEqual(locked["failed_attempts"], 5)
        self.assertIsNotNone(locked["locked_until"])
        self.clock.advance(30)
        with self.assertRaises(AuthError):
            self.auth.login("owner", OWNER_PASSWORD, totp.totp_at(secret, self.clock.t))


class RecoveryTests(IdentityTestCase):
    def test_recovery_rotates_password_totp_codes_and_revokes_sessions(self) -> None:
        bundle, secret, token = self._owner_session()
        owner_id = bundle["user"]["id"]
        old_codes = bundle["recovery_codes"]
        # Deuxième session active pour vérifier la révocation globale.
        second_login = self._login_owner(secret)
        second_token = second_login["token"]
        result = self.auth.recover_owner(old_codes[0], OWNER_PASSWORD_2)
        self.assertTrue(result["requires_enrollment"])
        new_secret = result["totp_secret"]
        new_codes = result["recovery_codes"]
        self.assertNotEqual(new_secret, secret)
        self.assertEqual(len(new_codes), 10)
        self.assertTrue(set(old_codes).isdisjoint(set(new_codes)))
        self.assertEqual(self.auth.store.count_unused_recovery_codes(owner_id), 10)
        # Toutes les sessions sont révoquées.
        for revoked in (token, second_token):
            with self.assertRaises(AuthenticationRequired):
                self.auth.session_info(revoked)
        # Le nouveau TOTP doit être confirmé avant toute connexion.
        with self.assertRaises(AuthError):
            self.auth.login("owner", OWNER_PASSWORD_2, totp.totp_at(new_secret, self.clock.t))
        self.auth.confirm_owner_enrollment(totp.totp_at(new_secret, self.clock.t))
        # Ancien mot de passe refusé.
        with self.assertRaises(AuthError):
            self.auth.login("owner", OWNER_PASSWORD, totp.totp_at(new_secret, self.clock.t + 30))
        # Ancien secret TOTP refusé avec le nouveau mot de passe.
        self.clock.advance(30)
        with self.assertRaises(AuthError):
            self.auth.login("owner", OWNER_PASSWORD_2, totp.totp_at(secret, self.clock.t))
        self.clock.advance(30)
        login = self.auth.login("owner", OWNER_PASSWORD_2, totp.totp_at(new_secret, self.clock.t))
        self.assertIn("token", login)
        # Ancien code de récupération inutilisable (compte re-confirmé : on vérifie via l'absence de code actif).
        with self.assertRaises(AuthError):
            self.auth.recover_owner(old_codes[1], "Encore-Un-Autre-Mot-77!")
        self._assert_no_secret_values(
            old_codes[0],
            old_codes[1],
            new_codes[0],
            secret,
            new_secret,
            OWNER_PASSWORD,
            OWNER_PASSWORD_2,
        )

    def test_recovery_weak_password_does_not_consume_code(self) -> None:
        bundle, secret, _ = self._owner_session()
        code = bundle["recovery_codes"][0]
        with self.assertRaises(AuthError) as ctx:
            self.auth.recover_owner("AAAA-BBBB-CCCC", OWNER_PASSWORD_2)
        self.assertEqual(str(ctx.exception), RECOVERY_ERROR)
        # Code valide mais nouveau mot de passe faible : refusé sans consommer le code.
        with self.assertRaises(ValueError):
            self.auth.recover_owner(code, "court")
        self.assertEqual(self.auth.store.count_unused_recovery_codes(bundle["user"]["id"]), 10)
        result = self.auth.recover_owner(code, OWNER_PASSWORD_2)
        self.assertEqual(result["user"]["role"], "owner")

    def test_recovery_locked_account_and_attempt_limit(self) -> None:
        bundle, secret, _ = self._enroll_owner()
        owner_id = bundle["user"]["id"]
        code = bundle["recovery_codes"][0]
        for _ in range(5):
            with self.assertRaises(AuthError):
                self.auth.recover_owner("AAAA-BBBB-CCCC", OWNER_PASSWORD_2)
        locked = self.auth.store.get_user(owner_id)
        self.assertEqual(locked["failed_attempts"], 5)
        self.assertIsNotNone(locked["locked_until"])
        with self.assertRaises(AuthError) as ctx:
            self.auth.recover_owner(code, OWNER_PASSWORD_2)
        self.assertEqual(str(ctx.exception), RECOVERY_ERROR)
        self.assertEqual(self.auth.store.count_unused_recovery_codes(owner_id), 10)
        entries = self.auth.store.list_audit(100)
        self.assertTrue(any(e["action"] == "auth.recovery" and e["result"] == "denied" for e in entries))
        self._assert_no_secret_values(code, OWNER_PASSWORD_2)


class RbacAndSessionTests(IdentityTestCase):
    def test_user_denied_all_admin_capabilities_and_owner_allowed(self) -> None:
        bundle, secret, owner_token = self._owner_session()
        created = self.auth.create_user(owner_token, "alice", USER_PASSWORD, "Alice")
        self.assertEqual(created["role"], "user")
        for capability in ADMIN_CAPABILITIES:
            self.assertTrue(self.auth.require(owner_token, capability))
        user_login = self.auth.login("alice", USER_PASSWORD)
        user_token = user_login["token"]
        for capability in ADMIN_CAPABILITIES:
            with self.assertRaises(PolicyError):
                self.auth.require(user_token, capability)
        denied = [
            entry
            for entry in self.auth.store.list_audit(500)
            if entry["action"] == "policy.denied" and entry["result"] == "denied"
        ]
        self.assertGreaterEqual(len(denied), len(ADMIN_CAPABILITIES))
        self.assertTrue(all(entry["actor_username"] == "alice" for entry in denied))
        with self.assertRaises(PolicyError):
            self.auth.require(owner_token, "admin.inconnue")

    def test_sensitive_capabilities_require_fresh_reauth(self) -> None:
        created_ctx = self._owner_session()
        bundle, secret, owner_token = created_ctx
        # À la connexion, la fenêtre de ré-authentification est fraîche.
        for capability in SENSITIVE_CAPABILITIES:
            self.assertTrue(self.auth.require(owner_token, capability))
        self.clock.advance(121)
        for capability in SENSITIVE_CAPABILITIES:
            with self.assertRaises(ReauthRequired):
                self.auth.require(owner_token, capability)
        for capability in set(ADMIN_CAPABILITIES) - set(SENSITIVE_CAPABILITIES):
            self.assertTrue(self.auth.require(owner_token, capability))
        # Ré-authentification : mot de passe + TOTP obligatoires pour le propriétaire.
        with self.assertRaises(AuthError):
            self.auth.reauthenticate(owner_token, OWNER_PASSWORD)
        self.clock.advance(30)
        with self.assertRaises(AuthError):
            self.auth.reauthenticate(owner_token, OWNER_PASSWORD, "000000")
        self.clock.advance(30)
        fresh = self.auth.reauthenticate(owner_token, OWNER_PASSWORD, totp.totp_at(secret, self.clock.t))
        self.assertIn("session", fresh)
        for capability in SENSITIVE_CAPABILITIES:
            self.assertTrue(self.auth.require(owner_token, capability))
        reauth_denied = [
            e for e in self.auth.store.list_audit(500) if e["action"] == "policy.reauth_required"
        ]
        self.assertTrue(reauth_denied)

    def test_session_idle_absolute_logout_and_disable(self) -> None:
        bundle, secret, owner_token = self._owner_session()
        # Inactivité > 300 s
        self.clock.advance(301)
        with self.assertRaises(AuthenticationRequired):
            self.auth.session_info(owner_token)
        # Expiration absolue malgré des contacts réguliers (8 h)
        bundle2, secret2, token2 = self._owner_session_for_same_owner(secret, bundle)
        for _ in range(143):
            self.clock.advance(200)
            self.auth.session_info(token2)
        self.clock.advance(200)
        with self.assertRaises(AuthenticationRequired):
            self.auth.session_info(token2)
        # Déconnexion
        token3 = self._login_owner(secret)["token"]
        self.assertTrue(self.auth.logout(token3)["ok"])
        with self.assertRaises(AuthenticationRequired):
            self.auth.session_info(token3)
        # Désactivation d'un utilisateur : session révoquée + connexion refusée
        owner_token4 = self._login_owner(secret)["token"]
        created = self.auth.create_user(owner_token4, "alice", USER_PASSWORD, "Alice")
        alice_token = self.auth.login("alice", USER_PASSWORD)["token"]
        self.auth.set_user_disabled(owner_token4, created["id"], True)
        with self.assertRaises(AuthenticationRequired):
            self.auth.session_info(alice_token)
        with self.assertRaises(AuthError):
            self.auth.login("alice", USER_PASSWORD)
        self.auth.set_user_disabled(owner_token4, created["id"], False)
        self.assertIn("token", self.auth.login("alice", USER_PASSWORD))

    def _owner_session_for_same_owner(self, secret: str, bundle: dict):
        login = self._login_owner(secret)
        return bundle, secret, login["token"]

    def test_change_password_revokes_sessions(self) -> None:
        bundle, secret, token = self._owner_session()
        with self.assertRaises(AuthError):
            self.auth.change_password(token, "Mauvais-Mot-De-Passe-99!", OWNER_PASSWORD_2, None)
        self.clock.advance(30)
        code = totp.totp_at(secret, self.clock.t)
        with self.assertRaises(ValueError):
            self.auth.change_password(token, OWNER_PASSWORD, "court", code)
        result = self.auth.change_password(token, OWNER_PASSWORD, OWNER_PASSWORD_2, code)
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(result["sessions_revoked"], 1)
        with self.assertRaises(AuthenticationRequired):
            self.auth.session_info(token)
        with self.assertRaises(AuthError):
            self.auth.login("owner", OWNER_PASSWORD, totp.totp_at(secret, self.clock.t + 30))
        self.clock.advance(30)
        login = self.auth.login("owner", OWNER_PASSWORD_2, totp.totp_at(secret, self.clock.t))
        self.assertIn("token", login)

    def test_reauth_failures_and_logout_do_not_leak_session_token(self) -> None:
        bundle, secret, token = self._owner_session()
        info = self.auth.session_info(token)
        self.assertNotIn("token", info)
        self.assertNotIn("token", info["session"])
        self.assertNotIn(token, json.dumps(info))
        for forbidden_key in (
            "password_hash",
            "totp_secret",
            "totp_last_step",
            "recovery_codes",
            "failed_attempts",
            "locked_until",
        ):
            self.assertNotIn(forbidden_key, info["user"])
        # Rejeu du code TOTP de connexion (encore dans la fenêtre ±1 pas) : refusé par l'anti-rejeu.
        self.clock.advance(31)
        login_code = totp.totp_at(secret, self.clock.t - 31)
        with self.assertRaises(AuthError):
            self.auth.reauthenticate(token, OWNER_PASSWORD, login_code)
        self.assertEqual(self.auth.store.get_user(bundle["user"]["id"])["failed_attempts"], 1)
        # Un code neuf est accepté, puis la déconnexion révoque la session.
        self.clock.advance(30)
        fresh_code = totp.totp_at(secret, self.clock.t)
        self.assertIn("session", self.auth.reauthenticate(token, OWNER_PASSWORD, fresh_code))
        self.assertTrue(self.auth.logout(token)["ok"])
        with self.assertRaises(AuthenticationRequired):
            self.auth.session_info(token)
        # Le jeton de session n'apparaît jamais dans le journal d'audit.
        serialized_audit = json.dumps(self.auth.store.list_audit(500), ensure_ascii=False)
        self.assertNotIn(token, serialized_audit)

    def test_create_user_validation_and_public_projection(self) -> None:
        bundle, secret, owner_token = self._owner_session()
        created = self.auth.create_user(owner_token, "alice", USER_PASSWORD, "Alice")
        self.assertEqual(created["role"], "user")
        self.assertEqual(created["recovery_codes_remaining"], 0)
        with self.assertRaises(AuthError):
            self.auth.create_user(owner_token, "ALICE", USER_PASSWORD)
        with self.assertRaises(ValueError):
            self.auth.create_user(owner_token, "bob", "court")
        users = self.auth.list_users(owner_token)
        self.assertEqual({u["username"] for u in users}, {"owner", "alice"})
        serialized = json.dumps(users)
        for forbidden in ("password_hash", "totp_secret", "code_hash", "totp_last_step", "failed_attempts", "locked_until", "scrypt$"):
            self.assertNotIn(forbidden, serialized)
        user_token = self.auth.login("alice", USER_PASSWORD)["token"]
        with self.assertRaises(PolicyError):
            self.auth.list_users(user_token)
        with self.assertRaises(PolicyError):
            self.auth.create_user(user_token, "bob", USER_PASSWORD)
        with self.assertRaises(TypeError):
            self.auth.list_users(user_token, role="owner")  # type: ignore[call-arg]
        with self.assertRaises(AuthenticationRequired):
            self.auth.list_users("jeton-invente")

    def test_session_context_forged_user_role_cannot_pass_policy(self) -> None:
        now = self.clock.t
        forged = SessionContext(
            user_id="u1",
            username="alice",
            role="user",
            created_at=now,
            last_seen_at=now,
            authenticated_at=now,
            reauthenticated_at=now,
            idle_expires_at=now + 300,
            absolute_expires_at=now + 3600,
        )
        with self.assertRaises(PolicyError):
            self.auth.policy.require(forged, "admin.users", now=now)
        stale_owner = SessionContext(
            user_id="o1",
            username="owner",
            role="owner",
            created_at=now,
            last_seen_at=now,
            authenticated_at=now,
            reauthenticated_at=now - 121,
            idle_expires_at=now + 300,
            absolute_expires_at=now + 3600,
        )
        with self.assertRaises(ReauthRequired):
            self.auth.policy.require(stale_owner, "admin.secrets", now=now)
        self.assertTrue(self.auth.policy.require(stale_owner, "admin.logs", now=now))
        with self.assertRaises(PolicyError):
            self.auth.policy.require(None, "admin.logs", now=now)


class CeilingsAndAuditTests(IdentityTestCase):
    def test_ceiling_management_owner_only_and_audited(self) -> None:
        bundle, secret, owner_token = self._owner_session()
        result = self.auth.set_permission_ceiling(owner_token, "network.access", "denied", [str(self.root)])
        self.assertEqual(result["ceilings"].get("network.access"), "denied")
        self.assertEqual(self.auth.ceilings_map()["network.access"], "denied")
        rows = self.auth.store.list_ceilings()
        self.assertEqual(rows[0]["capability"], "network.access")
        self.assertEqual(rows[0]["updated_by"], bundle["user"]["id"])
        with self.assertRaises(ValueError):
            self.auth.set_permission_ceiling(owner_token, "inconnue.capacite", "denied")
        with self.assertRaises(ValueError):
            self.auth.set_permission_ceiling(owner_token, "files.delete", "allowed")
        with self.assertRaises(ValueError):
            self.auth.set_permission_ceiling(owner_token, "files.read", "bizarre")
        self.auth.set_permission_ceiling(owner_token, "ai.external", "confirm")
        self.auth.clear_permission_ceiling(owner_token, "ai.external")
        self.assertNotIn("ai.external", self.auth.ceilings_map())
        # Un utilisateur standard ne peut pas modifier les plafonds.
        created = self.auth.create_user(owner_token, "alice", USER_PASSWORD)
        user_token = self.auth.login("alice", USER_PASSWORD)["token"]
        with self.assertRaises(PolicyError):
            self.auth.set_permission_ceiling(user_token, "files.read", "denied")
        actions = [entry["action"] for entry in self.auth.store.list_audit(100)]
        self.assertIn("admin.ceiling_changed", actions)
        self.assertIn("admin.ceiling_cleared", actions)
        self.assertIn("admin.user_created", actions)
        self.assertTrue(created["id"])

    def test_audit_is_append_only(self) -> None:
        self.auth.audit.log(None, "system", "test.event", target="x", result="ok", details={"clé": "valeur"})
        rows = self.auth.store.list_audit(10)
        self.assertGreaterEqual(len(rows), 1)
        audit_id = rows[0]["id"]
        with self.assertRaises(sqlite3.DatabaseError):
            self.auth.store.execute("UPDATE admin_audit SET action = 'modifié' WHERE id = ?", (audit_id,))
        with self.assertRaises(sqlite3.DatabaseError):
            self.auth.store.execute("DELETE FROM admin_audit WHERE id = ?", (audit_id,))
        self.assertEqual(self.auth.store.list_audit(10)[0]["action"], "test.event")

    def test_audit_details_are_redacted(self) -> None:
        self.auth.audit.log(
            "actor1",
            "owner",
            "test.redaction",
            target="cible",
            result="ok",
            details={
                "password": "Secret-Password-42!",
                "totp_secret": "JBSWY3DPEHPK3PXP",
                "recovery_codes": ["ABCD-EFGH-IJKL"],
                "token": "jeton-tres-secret",
                "api_key": "sk-secret-key",
                "nested": {"secret": "valeur-cachee", "safe": "visible"},
                "safe_count": 3,
            },
        )
        row = self.auth.store.list_audit(5)[0]
        self.assertEqual(row["details"]["password"], "[masqué]")
        self.assertEqual(row["details"]["totp_secret"], "[masqué]")
        self.assertEqual(row["details"]["recovery_codes"], "[masqué]")
        self.assertEqual(row["details"]["token"], "[masqué]")
        self.assertEqual(row["details"]["api_key"], "[masqué]")
        self.assertEqual(row["details"]["nested"]["secret"], "[masqué]")
        self.assertEqual(row["details"]["nested"]["safe"], "visible")
        self.assertEqual(row["details"]["safe_count"], 3)
        serialized = json.dumps(row, ensure_ascii=False)
        for raw in ("Secret-Password-42!", "JBSWY3DPEHPK3PXP", "ABCD-EFGH-IJKL", "jeton-tres-secret", "sk-secret-key", "valeur-cachee"):
            self.assertNotIn(raw, serialized)

    def test_list_audit_requires_admin_logs(self) -> None:
        bundle, secret, owner_token = self._owner_session()
        self.auth.create_user(owner_token, "alice", USER_PASSWORD)
        entries = self.auth.list_audit(owner_token, 10)
        self.assertTrue(any(e["action"] == "auth.login" for e in entries))
        user_token = self.auth.login("alice", USER_PASSWORD)["token"]
        with self.assertRaises(PolicyError):
            self.auth.list_audit(user_token, 10)

    def test_effective_mode_helpers(self) -> None:
        self.assertEqual(effective_mode("allowed", None), "allowed")
        self.assertEqual(effective_mode("allowed", "confirm"), "confirm")
        self.assertEqual(effective_mode("confirm", "allowed"), "confirm")
        self.assertEqual(effective_mode("allowed", "denied"), "denied")
        self.assertEqual(effective_mode("inconnu", "allowed"), "denied")
        self.assertEqual(effective_mode("allowed", "inconnu"), "denied")
        self.assertEqual(most_restrictive("allowed", "bizarre"), "denied")
        with self.assertRaises(ValueError):
            validate_ceiling("files.delete", "allowed")
        with self.assertRaises(ValueError):
            validate_ceiling("inconnue.capacite", "denied")
        with self.assertRaises(ValueError):
            validate_ceiling("files.read", "bizarre")


class StorageAndWindowsTests(IdentityTestCase):
    def test_paths_helpers_and_legacy_layout_unchanged(self) -> None:
        base = self.root / "layout"
        self.assertEqual(core_db_path(base), base / "core" / "core.db")
        self.assertEqual(core_secrets_path(base), base / "core" / "secrets.json")
        self.assertEqual(users_dir(base), base / "users")
        self.assertEqual(user_profile_dir("abc123", base), base / "users" / "abc123")
        for bad in ("", "..", ".", "../evil", "a/b", "a\\b", "x\x00y"):
            with self.assertRaises(ValueError):
                user_profile_dir(bad, base)
        legacy = ensure_dirs(base)
        self.assertEqual(
            set(legacy.keys()),
            {"root", "config", "db", "secrets", "logs", "reports", "backups"},
        )
        self.assertTrue(legacy["logs"].is_dir())
        self.assertTrue(legacy["db"].parent.is_dir())

    def test_core_schema_creation_is_idempotent_and_refuses_newer_version(self) -> None:
        base = self.root / "schema"
        path = core_db_path(base)
        store = IdentityStore(path)
        self.assertEqual(store.schema_version, CORE_SCHEMA_VERSION)
        self.assertEqual(len(store.query("SELECT name FROM roles ORDER BY name")), 2)
        owner_caps = store.query("SELECT capability FROM role_capabilities WHERE role = 'owner'")
        self.assertEqual({row["capability"] for row in owner_caps}, set(ADMIN_CAPABILITIES))
        self.assertEqual(store.query("SELECT capability FROM role_capabilities WHERE role = 'user'"), [])
        store.close()
        reopened = IdentityStore(path)
        self.assertEqual(reopened.schema_version, CORE_SCHEMA_VERSION)
        self.assertEqual(len(reopened.query("SELECT name FROM roles")), 2)
        reopened.close()
        newer = base / "newer.db"
        conn = sqlite3.connect(str(newer))
        conn.execute(f"PRAGMA user_version = {CORE_SCHEMA_VERSION + 1}")
        conn.commit()
        conn.close()
        with self.assertRaises(RuntimeError):
            IdentityStore(newer)

    @unittest.skipUnless(sys.platform == "win32", "DPAPI Windows uniquement")
    def test_totp_secret_is_encrypted_with_dpapi(self) -> None:
        from nemesis.security.dpapi import SecretStore

        base = self.root / "dpapi"
        secrets_store = SecretStore(core_secrets_path(base))
        auth = AuthService(core_db_path(base), secrets_store, now=self.clock)
        try:
            bundle = auth.begin_owner_enrollment("owner", OWNER_PASSWORD)
            secret = bundle["totp_secret"]
            secrets_text = core_secrets_path(base).read_text(encoding="utf-8")
            self.assertNotIn(secret, secrets_text)
            self.assertNotIn(secret.encode("ascii"), core_db_path(base).read_bytes())
            auth.confirm_owner_enrollment(totp.totp_at(secret, self.clock.t))
            self.clock.advance(30)
            login = auth.login("owner", OWNER_PASSWORD, totp.totp_at(secret, self.clock.t))
            self.assertIn("token", login)
        finally:
            auth.close()


if __name__ == "__main__":
    unittest.main()
