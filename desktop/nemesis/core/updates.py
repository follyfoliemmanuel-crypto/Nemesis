from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from nemesis import __version__


def _parse_version(tag: str) -> tuple[int, ...]:
    numbers = re.findall(r"\d+", str(tag or ""))
    return tuple(int(n) for n in numbers[:4]) if numbers else (0,)


def _repo_slug(value: str) -> Optional[str]:
    raw = str(value or "").strip()
    if not raw:
        return None
    match = re.search(r"github\.com[/:]([^/]+/[^/#?]+)", raw)
    if match:
        slug = match.group(1)
    elif re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", raw):
        slug = raw
    else:
        return None
    return slug.removesuffix(".git")


def fetch_latest_release(repo: str, timeout: float = 10.0) -> Dict[str, Any]:
    slug = _repo_slug(repo)
    if not slug:
        raise ValueError("Dépôt GitHub invalide (format attendu : proprietaire/depot ou URL GitHub).")
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            res = client.get(
                f"https://api.github.com/repos/{slug}/releases/latest",
                headers={"Accept": "application/vnd.github+json", "User-Agent": f"NEMESIS/{__version__}"},
            )
    except httpx.RequestError as exc:
        raise RuntimeError(f"Service de mises à jour injoignable ({type(exc).__name__}).") from exc
    if res.status_code == 404:
        raise RuntimeError("Aucune release publiée n'a été trouvée pour ce dépôt.")
    if res.status_code >= 400:
        raise RuntimeError(f"GitHub a répondu HTTP {res.status_code}.")
    data = res.json()
    assets = []
    for asset in data.get("assets") or []:
        assets.append(
            {
                "name": str(asset.get("name") or ""),
                "size": int(asset.get("size") or 0),
                "url": str(asset.get("browser_download_url") or ""),
            }
        )
    latest = str(data.get("tag_name") or data.get("name") or "")
    return {
        "repo": slug,
        "tag": latest,
        "name": str(data.get("name") or latest),
        "notes": str(data.get("body") or "")[:4000],
        "published_at": data.get("published_at"),
        "html_url": str(data.get("html_url") or ""),
        "assets": assets,
    }


def is_release_url(url: str, repo: str) -> bool:
    """L'installateur doit venir des releases du dépôt configuré, en HTTPS."""
    slug = _repo_slug(repo)
    return bool(slug) and str(url).lower().startswith(f"https://github.com/{slug}/releases/download/".lower())


def parse_checksums(text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in (text or "").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            out[parts[-1].lstrip("*")] = parts[0].lower()
    return out


def evaluate_update(release: Dict[str, Any], current_version: str = __version__) -> Dict[str, Any]:
    latest = release.get("tag", "")
    update_available = _parse_version(latest) > _parse_version(current_version)
    installer = None
    checksums_name = None
    for asset in release.get("assets", []):
        lname = asset["name"].lower()
        if lname in ("checksums.txt", "sha256sums.txt", "sha256sums"):
            checksums_name = asset["name"]
        if lname.endswith(".exe") and "setup" in lname:
            installer = asset
    return {
        "current_version": current_version,
        "latest_version": latest,
        "update_available": update_available,
        "release": release,
        "installer": installer,
        "checksums_asset_name": checksums_name,
    }


def verify_sha256(path: Path, expected_hex: str) -> bool:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().lower() == expected_hex.lower()
