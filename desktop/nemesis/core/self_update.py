"""Mise à jour de l'application par elle-même.

Windows interdit de remplacer un programme ouvert. NEMESIS copie donc son propre programme dans
le dossier des mises à jour et lance cette copie : c'est elle qui affiche la progression, remplace
l'application puis la rouvre.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from nemesis.core import updates as updates_module

HELPER_DIR = "assistant"
JOB_FILE = "installation.json"
LOG_FILE = "installation.log"
# Aucune fenêtre d'installateur : la progression est affichée par NEMESIS.
SETUP_ARGUMENTS = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/FORCECLOSEAPPLICATIONS")
INSTALL_TIMEOUT_SECONDS = 15 * 60


class UpdateFailed(RuntimeError):
    """Installation non terminée ; l'ancienne version reste utilisable."""


def _child_env() -> Dict[str, str]:
    # PyInstaller : le processus lancé doit être une instance indépendante.
    return {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}


def start_helper(updates_dir: Path, setup: Path, sha256: str, version: str) -> None:
    """Copie le programme puis lance la copie, qui attend la fermeture de NEMESIS."""
    executable = Path(sys.executable)
    helper = updates_dir / HELPER_DIR
    shutil.rmtree(helper, ignore_errors=True)
    shutil.copytree(executable.parent, helper, dirs_exist_ok=True)
    job = updates_dir / JOB_FILE
    job.write_text(
        json.dumps(
            {
                "setup": str(setup),
                "sha256": sha256,
                "version": version,
                "executable": str(executable),
                "pid": os.getpid(),
            }
        ),
        encoding="utf-8",
    )
    subprocess.Popen(
        [str(helper / executable.name), "--apply-update", str(job)],
        cwd=str(updates_dir),
        env=_child_env(),
        close_fds=True,
    )


def clean_up(updates_dir: Path) -> None:
    """Supprime la copie de travail et les installateurs une fois la mise à jour terminée."""
    shutil.rmtree(updates_dir / HELPER_DIR, ignore_errors=True)
    for path in [updates_dir / JOB_FILE, *updates_dir.glob("nemesis-setup-*.exe"), *updates_dir.glob("*.part")]:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def wait_for_exit(pid: int, timeout: float) -> bool:
    """Attend la fin d'un processus Windows. Vrai s'il est terminé."""
    import ctypes

    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = ctypes.c_void_p
    handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        return True
    try:
        return kernel32.WaitForSingleObject(ctypes.c_void_p(handle), int(timeout * 1000)) == 0
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def installed_files(log: Path) -> int:
    try:
        return log.read_bytes().count(b"Dest filename:")
    except OSError:
        return 0


def apply(job: Dict[str, Any], updates_dir: Path, report: Callable[[str, Optional[int]], None]) -> None:
    """Installe la mise à jour. `report(texte, pourcentage)` ; `None` = durée inconnue."""
    setup = Path(job["setup"])
    report("Fermeture de NEMESIS…", None)
    wait_for_exit(int(job["pid"]), 20)
    if not setup.is_file() or not updates_module.verify_sha256(setup, str(job["sha256"])):
        raise UpdateFailed("Le fichier de mise à jour est abîmé. Relance la mise à jour depuis NEMESIS.")

    log = updates_dir / LOG_FILE
    log.unlink(missing_ok=True)
    total = max(1, sum(1 for item in (updates_dir / HELPER_DIR).rglob("*") if item.is_file()))
    report("Autorise la mise à jour si Windows le demande…", None)
    process = subprocess.Popen([str(setup), *SETUP_ARGUMENTS, f"/LOG={log}"], cwd=str(updates_dir), env=_child_env())
    deadline = time.monotonic() + INSTALL_TIMEOUT_SECONDS
    while process.poll() is None:
        if time.monotonic() > deadline:
            raise UpdateFailed("L'installation prend trop de temps.")
        done = installed_files(log)
        if done:
            report("Installation…", min(99, done * 100 // total))
        time.sleep(0.25)
    if process.returncode != 0:
        raise UpdateFailed("La mise à jour n'a pas été installée (annulée ou refusée par Windows).")
    report("Redémarrage de NEMESIS…", 100)


def reopen(job: Dict[str, Any]) -> None:
    executable = Path(job["executable"])
    subprocess.Popen([str(executable)], cwd=str(executable.parent), env=_child_env(), close_fds=True)
