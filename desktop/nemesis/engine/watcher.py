from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set

from watchdog.events import FileSystemEvent, FileSystemEventHandler

try:  # pragma: no cover - dépend de l'installation
    from watchdog.observers import Observer
    from watchdog.observers.polling import PollingObserver
except Exception as exc:  # pragma: no cover
    Observer = None  # type: ignore[assignment]
    PollingObserver = None  # type: ignore[assignment]
    _WATCHDOG_IMPORT_ERROR: Optional[str] = f"{type(exc).__name__}: {exc}"
else:
    _WATCHDOG_IMPORT_ERROR = None

from nemesis.core.config import resolved_folders
from nemesis.security.safety import is_temporary_file

logger = logging.getLogger("nemesis.watcher")

CATEGORY_FOLDERS: Set[str] = {
    "Documents PDF",
    "Images",
    "Vidéos",
    "Musique",
    "Bureautique",
    "Archives",
    "Autres fichiers",
    "Doublons",
}


class DebouncedFileHandler(FileSystemEventHandler):
    """Détecte les nouveaux fichiers sans boucle ni traitement des fichiers temporaires."""

    def __init__(self, config: Dict, callback: Callable[[Path, str], None], debounce_seconds: float = 1.5) -> None:
        super().__init__()
        self.config = config
        self.callback = callback
        self.debounce_seconds = debounce_seconds
        self._timers: Dict[str, threading.Timer] = {}
        self._lock = threading.Lock()

    def _ignore(self, path: Path) -> bool:
        if path.parent.name in CATEGORY_FOLDERS:
            return True
        ignored_ext = self.config.get("ignored_extensions", [])
        ignored_prefix = self.config.get("ignored_prefixes", ["~$", "."])
        return is_temporary_file(path, ignored_ext, ignored_prefix)

    def _schedule(self, path: Path, event: str) -> None:
        if self._ignore(path):
            return
        key = f"{event}:{path}".lower()
        with self._lock:
            existing = self._timers.get(key)
            if existing is not None:
                existing.cancel()
            timer = threading.Timer(self.debounce_seconds, self._fire, args=[path, event, key])
            timer.daemon = True
            self._timers[key] = timer
            timer.start()

    def _fire(self, path: Path, event: str, key: str) -> None:
        with self._lock:
            self._timers.pop(key, None)
        if not path.exists() or not path.is_file():
            return
        try:
            self.callback(path, event)
        except Exception:
            logger.exception("Erreur lors du traitement de l'événement fichier %s", path)

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._schedule(Path(str(event.src_path)), "created")

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            # Le fichier se trouve à sa nouvelle place : l'ancienne n'existe plus.
            self._schedule(Path(str(event.dest_path)), "moved")

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.modified(Path(str(event.src_path)))

    def modified(self, path: Path) -> None:
        """Un fichier en cours d'arrivée est « modifié » sans arrêt : on attend la fin, un seul événement."""
        for event in ("created", "moved"):
            with self._lock:
                arriving = f"{event}:{path}".lower() in self._timers
            if arriving:
                self._schedule(path, event)
                return
        self._schedule(path, "modified")


class FolderWatcher:
    """Observateur de dossiers robuste : watchdog natif, repli polling, jamais bloquant."""

    def __init__(
        self,
        config: Dict,
        callback: Callable[[Path, str], None],
        poll_interval_seconds: float = 3.0,
    ) -> None:
        self.config = config
        self.callback = callback
        self.poll_interval_seconds = max(0.5, poll_interval_seconds)
        self.watched: List[Path] = []
        self.mode = "stopped"
        self.last_error: Optional[str] = None
        self._observer = None
        self._handler: Optional[DebouncedFileHandler] = None
        self._stop = threading.Event()
        self._poll_thread: Optional[threading.Thread] = None
        self._snapshot: Dict[str, Dict[str, float]] = {}

    def start(self) -> List[Path]:
        self._stop.clear()
        self.watched = [
            folder
            for folder in resolved_folders(self.config)
            if folder.exists() and folder.is_dir()
        ]
        if not self.watched:
            self.last_error = "Aucun dossier surveillé valide."
            self.mode = "stopped"
            return []
        self._handler = DebouncedFileHandler(self.config, self.callback)
        if _WATCHDOG_IMPORT_ERROR:
            self.last_error = f"watchdog indisponible ({_WATCHDOG_IMPORT_ERROR})"
            logger.warning("Watchdog indisponible, repli en scrutation périodique : %s", self.last_error)
            self._start_polling()
            return list(self.watched)

        if self._try_observer(Observer, "watchdog"):
            return list(self.watched)
        if PollingObserver is not None and self._try_observer(PollingObserver, "polling-watchdog"):
            return list(self.watched)
        logger.warning("Impossible de démarrer watchdog (%s). Repli sur scrutation périodique.", self.last_error)
        self._start_polling()
        return list(self.watched)

    def _try_observer(self, observer_cls, label: str) -> bool:
        observer = None
        try:
            observer = observer_cls(timeout=self.poll_interval_seconds)
            for folder in self.watched:
                observer.schedule(self._handler, str(folder), recursive=False)
            observer.start()
            self._observer = observer
            self.mode = label
            self.last_error = None
            logger.info("Surveillance active (%s) : %d dossier(s).", label, len(self.watched))
            return True
        except Exception as exc:  # watchdog peut échouer selon droits/verrous
            self.last_error = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
            logger.warning("Échec du démarrage de l'observateur %s : %s", label, self.last_error)
            if observer is not None:
                try:
                    observer.stop()
                except Exception:
                    pass
                try:
                    observer.join(timeout=2)
                except Exception:
                    pass
            return False

    def _start_polling(self) -> None:
        self._snapshot = {}
        for folder in self.watched:
            self._snapshot[str(folder)] = self._scan(folder)
        self.mode = "polling"
        self._poll_thread = threading.Thread(target=self._poll_loop, name="nemesis-watcher", daemon=True)
        self._poll_thread.start()
        logger.info("Surveillance active (polling) : %d dossier(s).", len(self.watched))

    def _scan(self, folder: Path) -> Dict[str, float]:
        found: Dict[str, float] = {}
        try:
            for item in folder.iterdir():
                try:
                    if item.is_file():
                        found[str(item)] = item.stat().st_mtime
                except OSError:  # Fichier parti pendant la lecture.
                    continue
        except OSError as exc:
            logger.debug("Lecture dossier impossible (%s) : %s", folder, exc)
        return found

    def _poll_loop(self) -> None:
        while not self._stop.wait(self.poll_interval_seconds):
            for folder in self.watched:
                key = str(folder)
                current = self._scan(folder)
                previous = self._snapshot.get(key, {})
                self._snapshot[key] = current
                for raw in sorted(current):
                    if raw not in previous:
                        self._handler._schedule(Path(raw), "created")
                    elif current[raw] != previous[raw]:
                        self._handler.modified(Path(raw))

    def refresh(self) -> List[Path]:
        """Redémarre la surveillance après modification des dossiers surveillés."""
        self.stop()
        return self.start()

    def stop(self) -> None:
        self._stop.set()
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=5)
            except Exception:
                pass
            self._observer = None
        if self._poll_thread is not None and self._poll_thread.is_alive():
            self._poll_thread.join(timeout=2)
        self._poll_thread = None
        if self._handler is not None:
            with self._handler._lock:
                for timer in self._handler._timers.values():
                    timer.cancel()
                self._handler._timers.clear()
        self.mode = "stopped"
