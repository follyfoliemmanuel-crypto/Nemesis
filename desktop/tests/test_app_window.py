"""Comportement de la fenêtre Windows : fermeture, démarrage discret, deuxième lancement."""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import types
import unittest
import uuid
from pathlib import Path
from unittest import mock

from nemesis import app


class Event:
    def __init__(self) -> None:
        self.handlers: list = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def fire(self):
        return [handler() for handler in self.handlers]


class FakeWindow:
    def __init__(self) -> None:
        self.calls: list = []
        self.events = types.SimpleNamespace(closing=Event(), closed=Event())

    def __getattr__(self, name):
        return lambda *args: self.calls.append(name)


class FakeTray:
    available = True
    last: "FakeTray"

    def __init__(self, _icon, on_open, on_quit) -> None:
        self.on_open, self.on_quit, self.started, self.stopped = on_open, on_quit, False, False
        FakeTray.last = self

    def notify(self, title, message) -> None:
        pass

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True


@unittest.skipUnless(sys.platform == "win32", "Windows uniquement")
class WindowTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.window = FakeWindow()
        self.options: dict = {}
        # Nom d'instance unique : les tests ne touchent jamais un NEMESIS ouvert sur ce PC.
        self.mutex = f"Local\\NEMESIS_Test_{uuid.uuid4().hex}"
        for patch in (
            mock.patch.dict(os.environ, {"NEMESIS_DATA_DIR": str(Path(tmp.name) / "data")}),
            mock.patch.object(app, "setup_logging"),
            mock.patch.object(app, "TrayIcon", FakeTray),
            mock.patch.object(app, "resolve_ui_url", return_value="file:///index.html"),
            mock.patch.object(app, "instance_mutex_name", return_value=self.mutex),
            mock.patch.object(app, "listen_for_open"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def run_app(self, during=lambda: None, **kwargs) -> int:
        def create_window(_title, **options):
            self.options = options
            return self.window

        webview = types.SimpleNamespace(create_window=create_window, start=lambda **_kw: during())
        with mock.patch.dict(sys.modules, {"webview": webview}):
            return app.run_desktop(**kwargs)

    def test_closing_hides_the_window_and_quit_really_quits(self) -> None:
        def during() -> None:
            self.assertEqual(self.window.events.closing.fire()[-1], False)
            self.assertIn("hide", self.window.calls)
            FakeTray.last.on_open()
            self.assertIn("show", self.window.calls)
            FakeTray.last.on_quit()
            self.assertIn("destroy", self.window.calls)
            self.assertEqual(self.window.events.closing.fire()[-1], True)

        self.assertEqual(self.run_app(during), 0)
        self.assertTrue(FakeTray.last.started and FakeTray.last.stopped)

    def test_started_with_windows_stays_hidden(self) -> None:
        self.run_app(background=True)
        self.assertTrue(self.options["hidden"])
        self.run_app()
        self.assertFalse(self.options["hidden"])

    def test_without_tray_icon_the_window_is_shown_and_closes(self) -> None:
        with mock.patch.object(FakeTray, "available", False):
            self.run_app(lambda: self.assertEqual(self.window.events.closing.fire()[-1], True), background=True)
        self.assertFalse(self.options["hidden"])

    def test_second_launch_reopens_the_first_window(self) -> None:
        first = app.SingleInstance(self.mutex)
        self.assertTrue(first.acquire())
        self.addCleanup(first.release)
        with mock.patch.object(app, "ask_running_app_to_open") as ask:
            self.assertEqual(self.run_app(), 0)
            ask.assert_called_once_with(self.mutex)
            ask.reset_mock()
            self.assertEqual(self.run_app(background=True), 0)
            ask.assert_not_called()
        self.assertEqual(self.options, {})

    def test_closing_admin_locks_the_session(self) -> None:
        with mock.patch.object(app.AdminBridge, "lock") as lock:
            self.run_app(lambda: self.assertEqual(self.window.events.closing.fire()[-1], True), admin=True)
        self.assertGreaterEqual(lock.call_count, 1)
        self.assertFalse(FakeTray.last.started)

    def test_window_error_is_reported_and_instance_released(self) -> None:
        def broken() -> None:
            raise RuntimeError("panne")

        with self.assertLogs("nemesis.app", "ERROR"), mock.patch("sys.stderr"):
            self.assertEqual(self.run_app(broken), 1)
        self.assertEqual(self.run_app(), 0)


@unittest.skipUnless(sys.platform == "win32", "Windows uniquement")
class SystemTests(unittest.TestCase):
    def test_windows_event_reaches_the_running_app(self) -> None:
        name, received = f"Local\\NEMESIS_Test_{uuid.uuid4().hex}", threading.Event()
        app.listen_for_open(name, received.set)
        app.ask_running_app_to_open(name)
        self.assertTrue(received.wait(5))

    def test_missing_tray_icon_makes_notification_fail_clearly(self) -> None:
        with mock.patch.dict(sys.modules, {"pystray": None}):
            tray = app.TrayIcon(Path("absent.ico"), lambda: None, lambda: None)
        self.assertFalse(tray.available)
        with self.assertRaises(RuntimeError):
            tray.notify("Titre", "Message")

    def test_command_line_opens_the_right_space(self) -> None:
        with mock.patch.object(app, "run_desktop", return_value=0) as run:
            app.main(["--autostart-start"])
            self.assertTrue(run.call_args.kwargs["background"])
            app.main(["--admin"])
            self.assertTrue(run.call_args.kwargs["admin"])


if __name__ == "__main__":
    unittest.main()
