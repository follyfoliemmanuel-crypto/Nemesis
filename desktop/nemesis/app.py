from __future__ import annotations

import argparse
import logging
import os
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


class SingleInstance:
    """Instance unique Windows via mutex nommé (aucun fichier verrouillé)."""

    def __init__(self, name: str = "Local\\NEMESIS_Desktop_SingleInstance") -> None:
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
            self.available = True
        except Exception as exc:
            logger.info("Icône de zone de notification indisponible : %s", type(exc).__name__)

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


def resolve_ui_url() -> str:
    dev_url = os.environ.get("NEMESIS_UI_DEV_URL")
    if dev_url:
        return dev_url
    index = resource_path("ui-dist/index.html")
    if not index.exists():
        raise FileNotFoundError(
            "Interface compilée introuvable (desktop/ui-dist/index.html). "
            "Exécutez 'npm run build' dans desktop/ui-src."
        )
    return index.as_uri()


def run_desktop(debug: bool = False, admin: bool = False, profile_id: str = DEFAULT_PROFILE_ID) -> int:
    import webview

    paths = ensure_dirs()
    setup_logging(paths["logs"])

    instance = SingleInstance()
    if not instance.acquire():
        logger.warning("NEMESIS est déjà en cours d'exécution.")
        return 0

    # Deux ponts distincts et à liste blanche : USER (sans compte) ou ADMIN (portail privé).
    # Aucun pont unique `js_api=service` n'est exposé à l'interface.
    core = CoreRuntime()
    runtime: Optional[UserRuntime] = None
    if admin:
        bridge: Any = AdminBridge(core)
        logger.info("%s v%s — portail NEMESIS ADMIN démarré", APP_NAME, __version__)
    else:
        runtime = UserRuntime(core, profile_id, start=True)
        bridge = UserBridge(runtime.service, core)
        logger.info(
            "%s v%s — NEMESIS USER démarré (profil: %s, données : %s)",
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
        ui_url = resolve_ui_url()
        window = webview.create_window(
            APP_NAME,
            url=ui_url,
            js_api=bridge,
            width=1380,
            height=880,
            min_size=(1024, 700),
            background_color="#070A16",
            confirm_close=False,
        )
        state["window"] = window
        bridge._bind_window(window)

        tray = TrayIcon(resource_path("assets/nemesis.ico"), open_window, quit_app)
        state["tray"] = tray

        def on_closing() -> bool:
            if tray.available and not state["quitting"]:
                try:
                    window.hide()
                    return False
                except Exception:
                    return True
            return True

        window.events.closing += on_closing
        tray.start()

        start_kwargs: dict[str, Any] = {"debug": debug}
        storage = paths["root"] / "webview"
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
    parser.add_argument("--admin", action="store_true", help="Ouvre le portail privé NEMESIS ADMIN.")
    parser.add_argument(
        "--profile",
        default=DEFAULT_PROFILE_ID,
        help="Profil local NEMESIS USER à ouvrir (par défaut : local).",
    )
    parser.add_argument("--autostart-start", action="store_true", help="Lancement automatique au démarrage de session.")
    parser.add_argument("--check", action="store_true", help="Vérifie le noyau local sans ouvrir de fenêtre.")
    args = parser.parse_args(argv)
    if args.version or args.check:
        _attach_parent_console()
    if args.version:
        print(f"{APP_NAME} {__version__}")
        return 0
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
    return run_desktop(debug=args.debug, admin=args.admin, profile_id=args.profile)


if __name__ == "__main__":
    raise SystemExit(main())
