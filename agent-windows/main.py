from __future__ import annotations

import argparse
import logging
import signal
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from agent_config import BASE_DIR, load_config
from executor import TaskExecutor
from hub_client import HubClient
from local_db import LocalDatabase
from watcher import FolderWatcher


def setup_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "agent.log"

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_file, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(file_handler)

    # Évite d'écrire sur stdout si lancé avec pythonw.exe
    if sys.stdout is not None:
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(formatter)
        root.addHandler(stream_handler)


def run_cycle(
    watcher_count: int,
    db: LocalDatabase,
    hub: HubClient,
    executor: TaskExecutor,
) -> bool:
    """Exécute un cycle complet : file locale -> sync Hub -> tâches distantes."""
    # 1. Traiter la file d'attente locale (ex: événements watchdog ou hors-ligne)
    for item in db.fetch_pending_queue():
        res = executor.execute(
            idempotency_key=item["idempotency_key"],
            task_id=item["task_id"],
            action=item["action"],
            payload=item["payload"],
        )
        db.update_queue_status(item["id"], "done")
        hub.report_task_result(item["task_id"], res)

    # 2. Heartbeat vers le Hub
    hub_online = hub.send_heartbeat(watcher_count)
    if not hub_online:
        return False

    # 3. Synchroniser les journaux locaux non envoyés
    unsynced = db.get_unsynced_logs()
    if unsynced and hub.push_logs(unsynced):
        db.mark_logs_synced([entry["id"] for entry in unsynced])

    # 4. Récupérer et exécuter les tâches en attente côté Hub
    remote_tasks = hub.fetch_pending_tasks()
    for task in remote_tasks:
        task_id = str(task.get("task_id", ""))
        idem_key = str(task.get("idempotency_key") or task_id)
        action = str(task.get("action", ""))
        payload = task.get("payload") or {}
        if not task_id or not action:
            continue

        result = executor.execute(
            idempotency_key=idem_key,
            task_id=task_id,
            action=action,
            payload=payload if isinstance(payload, dict) else {},
        )
        hub.report_task_result(task_id, result)

    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Agent local Windows NEMESIS")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Exécute un seul cycle de vérification puis quitte (utile pour les tests).",
    )
    args = parser.parse_args()

    setup_logging(BASE_DIR / "logs")
    logger = logging.getLogger("nemesis.main")

    config = load_config()
    db = LocalDatabase(BASE_DIR / "data" / "nemesis_agent.db")
    hub = HubClient(config)
    executor = TaskExecutor(config, db)
    watcher = FolderWatcher(config, db)

    running = True

    def handle_stop(signum: int, _frame: object) -> None:
        nonlocal running
        logger.info("Signal d'arrêt reçu (%s), fermeture propre...", signum)
        running = False

    signal.signal(signal.SIGINT, handle_stop)
    signal.signal(signal.SIGTERM, handle_stop)

    watched = watcher.start()
    db.add_log(
        "INFO",
        "agent_started",
        f"Agent démarré ({len(watched)} dossier(s) surveillé(s))",
        {"watched": [str(p) for p in watched]},
    )
    logger.info("Agent NEMESIS démarré — %d dossier(s) surveillé(s).", len(watched))

    backoff = config.poll_interval_seconds
    try:
        while running:
            online = run_cycle(len(watched), db, hub, executor)
            if args.once:
                break

            if online:
                backoff = config.poll_interval_seconds
            else:
                backoff = min(config.max_backoff_seconds, backoff * 2)

            # Sommeil interruptible par tranches de 1s
            for _ in range(backoff):
                if not running:
                    break
                time.sleep(1)
    finally:
        watcher.stop()
        hub.close()
        db.close()
        logger.info("Agent NEMESIS arrêté proprement.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
