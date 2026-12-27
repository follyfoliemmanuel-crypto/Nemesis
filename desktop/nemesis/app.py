from __future__ import annotations

import argparse
import logging
import os
import re
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Optional

from nemesis import APP_NAME, __version__
from nemesis.api.admin_bridge import AdminBridge
from nemesis.api.user_bridge import UserBridge
from nemesis.core.paths import DEFAULT_PROFILE_ID, ensure_dirs
from nemesis.runtime import CoreRuntime, UserRuntime

logger = logging.getLogger("nemesis.app")


def resource_path(relative: str) -> Path:
    """Chemin d'une ressource, compatible PyInstaller (sys._MEIPASS)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    candidate = base / relative
    if candidate.exists():
        return candidate
    return Path(__file__).resolve().parents[1] / relative


def focus_window(title: str) -> bool:
    """Ramène au premier plan une fenêtre NEMESIS déjà ouverte."""
    if sys.platform != "win32":
        return False
    import ctypes

    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = ctypes.c_void_p
    user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
    handle = user32.FindWindowW(None, title)
    if not handle:
        return False
    user32.ShowWindow(ctypes.c_void_p(handle), 9)  # SW_RESTORE
    user32.SetForegroundWindow(ctypes.c_void_p(handle))
    return True


def _open_event(name: str):
    """Événement Windows partagé : relancer NEMESIS rouvre la fenêtre cachée au lieu de ne rien faire."""
    import ctypes

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateEventW.restype = ctypes.c_void_p
    kernel32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.SetEvent.argtypes = [ctypes.c_void_p]
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    return kernel32, kernel32.CreateEventW(None, False, False, f"{name}-ouvrir")


def ask_running_app_to_open(name: str) -> None:
    if sys.platform != "win32":
        return
    import ctypes

    ctypes.windll.user32.AllowSetForegroundWindow(-1)
    kernel32, event = _open_event(name)
    if event:
        kernel32.SetEvent(event)


def listen_for_open(name: str, on_open) -> None:
    if sys.platform != "win32":
        return
    kernel32, event = _open_event(name)
    if not event:
        return

    def wait() -> None:
        while kernel32.WaitForSingleObject(event, 0xFFFFFFFF) == 0:
            on_open()

    threading.Thread(target=wait, name="nemesis-open", daemon=True).start()


def setup_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )
    handler = RotatingFileHandler(
        log_dir / "nemesis.log", maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stdout is not None and not getattr(sys, "frozen", False):
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(formatter)
        root.addHandler(stream)


ADMIN_WINDOW_TITLE = f"{APP_NAME} — Espace admin"
INSTANCE_PREFIX = "Local\\NEMESIS_Desktop"


def instance_mutex_name(admin: bool = False, profile_id: str = DEFAULT_PROFILE_ID) -> str:
    """Mutex d'instance distinct par mode et par profil local.

    USER et ADMIN (ou deux profils USER différents) peuvent donc tourner en parallèle sans
    partager de fenêtre ni de pont ; deux instances du même mode/profil restent interdites.
    """
    if admin:
        return f"{INSTANCE_PREFIX}_ADMIN"
    clean = re.sub(r"[^a-z0-9_-]", "_", str(profile_id or DEFAULT_PROFILE_ID).strip().lower())
    return f"{INSTANCE_PREFIX}_USER_{clean or DEFAULT_PROFILE_ID}"


class SingleInstance:
    """Instance unique Windows via mutex nommé (aucun fichier verrouillé)."""

    def __init__(self, name: str = f"{INSTANCE_PREFIX}_USER_{DEFAULT_PROFILE_ID}") -> None:
        self.name = name
        self.handle: Any = None
        self.already_running = False

    def acquire(self) -> bool:
        if sys.platform != "win32":
            return True
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            kernel32.CreateMutexW.restype = ctypes.c_void_p
            kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
            self.handle = kernel32.CreateMutexW(None, False, self.name)
            last_error = ctypes.get_last_error()
            if last_error == 183 or (self.handle and kernel32.GetLastError() == 183):
                self.already_running = True
                return False
            return True
        except Exception:
            logger.exception("Mutex d'instance unique indisponible")
            return True

    def release(self) -> None:
        if sys.platform == "win32" and self.handle:
            try:
                import ctypes

                ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self.handle))
            except Exception:
                pass
            self.handle = None


# Message Windows envoyé quand l'utilisateur clique sur la notification.
NIN_BALLOONUSERCLICK = 0x0405


class TrayIcon:
    """Icône de zone de notification facultative (pystray + Pillow)."""

    def __init__(self, icon_path: Path, on_open, on_quit) -> None:
        self.icon: Any = None
        self.available = False
        try:
            import pystray
            from PIL import Image

            image = Image.open(icon_path) if icon_path.exists() else Image.new("RGBA", (64, 64), (88, 80, 236, 255))
            menu = pystray.Menu(
                pystray.MenuItem("Ouvrir NEMESIS", lambda _icon, _item: on_open(), default=True),
                pystray.MenuItem("Quitter", lambda _icon, _item: on_quit()),
            )
            self.icon = pystray.Icon("nemesis", image, f"{APP_NAME} — assistant local", menu)
            self._open_on_notification_click(on_open)
            self.available = True
        except Exception as exc:
            logger.info("Icône de zone de notification indisponible : %s", type(exc).__name__)

    def _open_on_notification_click(self, on_open) -> None:
        """pystray ne signale pas le clic sur une notification : on complète son gestionnaire Windows."""
        handlers = getattr(self.icon, "_message_handlers", None)
        if not isinstance(handlers, dict):
            return
        try:
            from pystray._util import win32

            original = handlers[win32.WM_NOTIFY]
        except (ImportError, KeyError, AttributeError):
            return

        def handler(wparam, lparam):
            if lparam & 0xFFFF == NIN_BALLOONUSERCLICK:
                on_open()
                return None
            return original(wparam, lparam)

        handlers[win32.WM_NOTIFY] = handler

    def notify(self, title: str, message: str) -> None:
        """Affiche une notification Windows. Lève une erreur si elle ne peut pas être affichée."""
        if not self.available or self.icon is None:
            raise RuntimeError("Notifications Windows indisponibles.")
        self.icon.notify(message[:250], title[:60])

    def start(self) -> None:
        if not self.available or self.icon is None:
            return
        thread = threading.Thread(target=self.icon.run, name="nemesis-tray", daemon=True)
        thread.start()

    def stop(self) -> None:
        if self.available and self.icon is not None:
            try:
                self.icon.stop()
            except Exception:
                pass


def resolve_ui_url(admin: bool = False) -> str:
    """URL de l'interface compilée : `index.html` pour NEMESIS USER, `admin.html` pour ADMIN."""
    page = "admin.html" if admin else "index.html"
    dev_url = os.environ.get("NEMESIS_UI_DEV_URL")
    if dev_url:
        if admin:
            return dev_url.rstrip("/") + "/admin.html"
        return dev_url
    page_path = resource_path(f"ui-dist/{page}")
    if not page_path.exists():
        raise FileNotFoundError(
            f"Interface compilée introuvable (desktop/ui-dist/{page}). "
            "Exécutez 'npm run build' dans desktop/ui-src."
        )
    return page_path.as_uri()


def run_desktop(
    debug: bool = False, admin: bool = False, profile_id: str = DEFAULT_PROFILE_ID, background: bool = False
) -> int:
    import webview

    paths = ensure_dirs()
    setup_logging(paths["logs"])

    instance = SingleInstance(instance_mutex_name(admin, profile_id))
    if not instance.acquire():
        logger.warning("NEMESIS est déjà en cours d'exécution (%s).", instance.name)
        if admin:
            focus_window(ADMIN_WINDOW_TITLE)
        elif not background:
            ask_running_app_to_open(instance.name)
        return 0

    # Deux ponts distincts et à liste blanche : USER (sans compte) ou ADMIN (portail privé).
    # Aucun pont unique `js_api=service` n'est exposé à l'interface.
    core = CoreRuntime()
    runtime: Optional[UserRuntime] = None
    if admin:
        bridge: Any = AdminBridge(core)
        logger.info("%s v%s — espace admin démarré", APP_NAME, __version__)
    else:
        runtime = UserRuntime(core, profile_id, start=True)
        bridge = UserBridge(runtime.service, core)
        logger.info(
            "%s v%s — démarré (profil: %s, données : %s)",
            APP_NAME,
            __version__,
            runtime.profile_id,
            paths["root"],
        )

    state: dict[str, Any] = {"window": None, "tray": None, "quitting": False}

    def quit_app() -> None:
        state["quitting"] = True
        tray = state.get("tray")
        if tray is not None:
            tray.stop()
        window = state.get("window")
        if window is not None:
            try:
                window.destroy()
            except Exception:
                pass

    def open_window() -> None:
        window = state.get("window")
        if window is not None:
            try:
                window.show()
                window.restore()
            except Exception:
                pass

    try:
        ui_url = resolve_ui_url(admin=admin)
        window_title = ADMIN_WINDOW_TITLE if admin else APP_NAME
        tray = TrayIcon(resource_path("assets/nemesis.ico"), open_window, quit_app)
        window = webview.create_window(
            window_title,
            url=ui_url,
            js_api=bridge,
            width=1380,
            height=880,
            min_size=(1024, 700),
            background_color="#070A16",
            confirm_close=False,
            # Lancé avec Windows : NEMESIS reste discret, près de l'horloge.
            hidden=background and not admin and tray.available,
        )
        state["window"] = window
        bridge._bind_window(window)

        state["tray"] = tray
        if runtime is not None:
            runtime.service.desktop_notifier = tray.notify
            runtime.service.quit_callback = quit_app

        def on_closing() -> bool:
            # Fermer l'espace admin verrouille la session et quitte vraiment (aucune icône cachée).
            if admin:
                try:
                    bridge.lock()
                except Exception:
                    logger.exception("Verrouillage ADMIN impossible lors de la fermeture de fenêtre")
                return True
            if tray.available and not state["quitting"]:
                try:
                    window.hide()
                    return False
                except Exception:
                    return True
            return True

        window.events.closing += on_closing
        if not admin:
            tray.start()
            listen_for_open(instance.name, open_window)

        start_kwargs: dict[str, Any] = {"debug": debug}
        # Dossiers séparés : pywebview efface le sien à la fermeture, sans toucher à l'autre fenêtre.
        storage = paths["root"] / ("webview-admin" if admin else "webview")
        storage.mkdir(parents=True, exist_ok=True)
        try:
            webview.start(storage_path=str(storage), **start_kwargs)
        except TypeError:
            webview.start(**start_kwargs)
    except Exception as exc:
        logger.exception("Erreur fatale de l'interface Desktop")
        print(f"Erreur NEMESIS : {exc}", file=sys.stderr)
        return 1
    finally:
        tray = state.get("tray")
        if tray is not None:
            tray.stop()
        if admin:
            try:
                bridge.lock()
            except Exception:
                pass
        if runtime is not None:
            runtime.stop()
        try:
            core.close()
        except Exception:
            pass
        instance.release()
        logger.info("%s arrêté.", APP_NAME)
    return 0


def _attach_parent_console() -> None:
    """Réattache la console parente pour --check/--version (exe fenêtré sans console)."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    try:
        import ctypes

        if ctypes.windll.kernel32.AttachConsole(-1):
            sys.stdout = open("CONOUT$", "w", encoding="utf-8", buffering=1, errors="replace")
            sys.stderr = open("CONOUT$", "w", encoding="utf-8", buffering=1, errors="replace")
    except Exception:
        pass


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="nemesis", description=f"{APP_NAME} — assistant local Windows")
    parser.add_argument("--version", action="store_true", help="Affiche la version et quitte.")
    parser.add_argument("--debug", action="store_true", help="Active le mode debug de l'interface.")
    parser.add_argument("--admin", action="store_true", help="Ouvre l'espace admin.")
    parser.add_argument(
        "--profile",
        default=DEFAULT_PROFILE_ID,
        help="Profil local à ouvrir (par défaut : local).",
    )
    parser.add_argument("--autostart-start", action="store_true", help="Lancement automatique au démarrage de session.")
    parser.add_argument("--apply-update", metavar="FICHIER", help=argparse.SUPPRESS)
    parser.add_argument("--check", action="store_true", help="Vérifie le noyau local sans ouvrir de fenêtre.")
    args = parser.parse_args(argv)
    if args.version or args.check:
        _attach_parent_console()
    if args.version:
        print(f"{APP_NAME} {__version__}")
        return 0
    if args.apply_update:
        from nemesis.updater_window import run_updater

        paths = ensure_dirs()
        setup_logging(paths["logs"])
        return run_updater(Path(args.apply_update), resource_path("assets/logo.png"), paths["root"] / "webview-update")
    if args.check:
        paths = ensure_dirs()
        setup_logging(paths["logs"])
        core = CoreRuntime()
        runtime = UserRuntime(core, DEFAULT_PROFILE_ID, start=True)
        try:
            info = runtime.service.get_about()
            dash = runtime.service.get_dashboard()
            summary = f"{APP_NAME} {__version__} — noyau local OK (règles: {dash['rules']['total']}, mode: {dash['network']['mode']})"
            data_line = f"Données : {info['app']['data_dir']}"
            if getattr(sys, "frozen", False):
                # Exécutable fenêtré : la console parente n'est pas toujours disponible, le journal fait foi.
                print(summary)
                print(data_line)
            logger.info(summary)
            logger.info(data_line)
        finally:
            runtime.stop()
            core.close()
        return 0
    return run_desktop(debug=args.debug, admin=args.admin, profile_id=args.profile, background=args.autostart_start)


if __name__ == "__main__":
    raise SystemExit(main())
