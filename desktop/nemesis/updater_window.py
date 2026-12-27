"""Fenêtre affichée pendant l'installation d'une mise à jour."""
from __future__ import annotations

import base64
import io
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

from nemesis import APP_NAME
from nemesis.core import self_update

logger = logging.getLogger("nemesis.updater")

WINDOW_TITLE = f"{APP_NAME} — Mise à jour"

PAGE = """<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>NEMESIS</title><style>
*{box-sizing:border-box}html,body{height:100%;margin:0}
body{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;padding:32px;
background:#0b0f20;color:#f4f5fb;font:14px "Segoe UI",sans-serif;text-align:center;user-select:none;cursor:default}
img{width:84px;height:84px;border-radius:24px;padding:6px;background:linear-gradient(135deg,#7c5cff,#3b82f6);object-fit:contain}
h1{margin:6px 0 0;font-size:19px;font-weight:650}p{margin:0;min-height:20px;color:#b4bad3}
.bar{width:100%;height:8px;border-radius:8px;background:#232a47;overflow:hidden}
.bar i{display:block;height:100%;width:0;border-radius:8px;background:linear-gradient(90deg,#7c5cff,#3b82f6);transition:width .3s}
.bar.wait i{width:35%;animation:run 1.3s ease-in-out infinite}
@keyframes run{from{transform:translateX(-110%)}to{transform:translateX(300%)}}
@media (prefers-reduced-motion:reduce){.bar.wait i{animation:none;width:100%;opacity:.5}}
button{display:none;border:0;border-radius:10px;padding:10px 18px;font:600 14px "Segoe UI";color:#fff;background:#6d4aff;cursor:pointer}
button:focus-visible{outline:2px solid #fff;outline-offset:2px}
.error button{display:block}.error .bar{display:none}.error p{color:#ffb4b4}
</style></head><body><img alt="" src="data:image/png;base64,__LOGO__"><h1 id="title">Mise à jour vers la version __VERSION__</h1>
<p id="text" role="status">Préparation…</p><div class="bar wait" id="bar"><i id="fill"></i></div>
<button id="reopen" onclick="pywebview.api.reopen()">Rouvrir NEMESIS</button><script>
function show(text,percent){document.getElementById('text').textContent=text+(percent===null?'':' '+percent+' %');
document.getElementById('bar').className=percent===null?'bar wait':'bar';
document.getElementById('fill').style.width=percent===null?'':percent+'%'}
function fail(text){document.body.className='error';document.getElementById('title').textContent='Mise à jour non installée';
document.getElementById('text').textContent=text;document.getElementById('reopen').focus()}
</script></body></html>"""


def _logo_base64(path: Path) -> str:
    """Logo réduit : WebView2 refuse les pages de plus de 2 Mo."""
    try:
        from PIL import Image

        with Image.open(path) as image:
            image.thumbnail((192, 192))
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("ascii")
    except Exception:
        logger.exception("Logo indisponible")
        return ""


def build_page(version: str, logo: Path) -> str:
    clean = "".join(c for c in version if c in "0123456789.")
    return PAGE.replace("__LOGO__", _logo_base64(logo)).replace("__VERSION__", clean)


class _Api:
    def __init__(self, job: Dict[str, Any]) -> None:
        self._job = job
        self._window: Any = None

    def reopen(self) -> None:
        self_update.reopen(self._job)
        self._window.destroy()


def run_updater(job_path: Path, logo: Path, storage: Path) -> int:
    import webview

    job = json.loads(job_path.read_text(encoding="utf-8"))
    updates_dir = job_path.parent
    api = _Api(job)
    window = webview.create_window(
        WINDOW_TITLE, html=build_page(str(job["version"]), logo), js_api=api, width=460, height=340, resizable=False, frameless=True,
        easy_drag=True, on_top=True, background_color="#0b0f20",
    )
    api._window = window
    loaded = threading.Event()
    last: list[Any] = [None]

    def script(code: str) -> bool:
        """Faux si la fenêtre n'a pas pu s'afficher : l'installation ne doit pas en dépendre."""
        if not loaded.is_set():
            return False
        try:
            window.evaluate_js(code)
            return True
        except Exception:
            logger.exception("Affichage de la progression impossible")
            return False

    def report(text: str, percent: Optional[int]) -> None:
        if last[0] != (text, percent):
            last[0] = (text, percent)
            logger.info("%s %s", text, "" if percent is None else f"{percent} %")
            script(f"show({json.dumps(text)},{json.dumps(percent)})")

    def work() -> None:
        loaded.wait(15)
        try:
            self_update.apply(job, updates_dir, report)
            self_update.reopen(job)
            time.sleep(2.5)
            window.destroy()
        except Exception as exc:
            logger.exception("Mise à jour non installée")
            text = str(exc) if isinstance(exc, self_update.UpdateFailed) else "Une erreur est survenue. Ta version actuelle est gardée."
            if not script(f"fail({json.dumps(text)})"):
                api.reopen()

    window.events.loaded += lambda: loaded.set()
    webview.start(lambda: threading.Thread(target=work, daemon=True).start(), storage_path=str(storage))
    return 0
