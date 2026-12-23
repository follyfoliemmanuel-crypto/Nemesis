from __future__ import annotations

import logging
import threading
import uuid
from pathlib import Path
from typing import Dict, List, Set

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from agent_config import AgentConfig
from local_db import LocalDatabase
from security import is_temporary_file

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


class DebouncedFolderHandler(FileSystemEventHandler):
    """Détecte les nouveaux fichiers à la racine des dossiers surveillés sans boucle."""

    def __init__(self, config: AgentConfig, db: LocalDatabase, debounce_seconds: float = 2.0) -> None:
        super().__init__()
        self.config = config
        self.db = db
        self.debounce_seconds = debounce_seconds
        self._timers: Dict[str, threading.Timer] = {}
        self._lock = threading.Lock()

    def _schedule_scan(self, folder: Path) -> None:
        key = str(folder)
        with self._lock:
            existing = self._timers.get(key)
            if existing is not None:
                existing.cancel()

            timer = threading.Timer(self.debounce_seconds, self._enqueue_scan, args=[folder])
            timer.daemon = True
            self._timers[key] = timer
            timer.start()

    def _enqueue_scan(self, folder: Path) -> None:
        with self._lock:
            self._timers.pop(str(folder), None)

        task_id = f"watch-{uuid.uuid4().hex[:12]}"
        self.db.enqueue_task(
            idempotency_key=task_id,
            task_id=task_id,
            action="scan_folder",
            payload={"folder": str(folder), "trigger": "watchdog"},
        )
        logger.info("Nouveau fichier détecté — scan mis en file pour : %s", folder)

    def on_created(self, event: FileSystemEvent) -> None:
        self._handle_event(event)

    def on_moved(self, event: FileSystemEvent) -> None:
        self._handle_event(event)

    def _handle_event(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return

        src_path = Path(str(event.src_path))
        # Anti-boucle : ignorer les fichiers déjà déplacés dans un sous-dossier de catégorie
        if src_path.parent.name in CATEGORY_FOLDERS:
            return

        if is_temporary_file(
            src_path,
            self.config.ignored_extensions,
            self.config.ignored_prefixes,
        ):
            return

        self._schedule_scan(src_path.parent)


class FolderWatcher:
    """Gestionnaire de l'observateur watchdog."""

    def __init__(self, config: AgentConfig, db: LocalDatabase) -> None:
        self.config = config
        self.db = db
        self.observer = Observer()
        self.handler = DebouncedFolderHandler(config, db)
        self._started = False

    def start(self) -> List[Path]:
        watched: List[Path] = []
        for folder in self.config.resolved_watched_folders():
            if not folder.exists() or not folder.is_dir():
                logger.warning("Dossier surveillé introuvable, ignoré : %s", folder)
                continue
            self.observer.schedule(self.handler, str(folder), recursive=False)
            watched.append(folder)
            logger.info("Surveillance active sur : %s", folder)

        if watched:
            try:
                self.observer.start()
                self._started = True
            except Exception as exc:
                logger.warning("Impossible de démarrer watchdog (%s). Mode polling uniquement.", exc)
                self._started = False
                return []
        return watched

    def stop(self) -> None:
        if self._started:
            self.observer.stop()
            self.observer.join(timeout=5)
            self._started = False
