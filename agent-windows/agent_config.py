from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import List


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = BASE_DIR / "config.json"


@dataclass
class AgentConfig:
    hub_url: str = "http://localhost:8787"
    agent_id: str = "win-pc-01"
    agent_token: str = "CHANGE_ME_AT_PAIRING"
    hmac_secret: str = "CHANGE_ME_AT_PAIRING"
    poll_interval_seconds: int = 15
    max_backoff_seconds: int = 120
    dry_run_default: bool = True
    watched_folders: List[str] = field(default_factory=lambda: ["~/Downloads"])
    ignored_extensions: List[str] = field(
        default_factory=lambda: [".tmp", ".crdownload", ".part", ".opdownload", ".download"]
    )
    ignored_prefixes: List[str] = field(default_factory=lambda: ["~$", "."])

    def resolved_watched_folders(self) -> List[Path]:
        """Retourne les chemins absolus résolus des dossiers surveillés."""
        folders: List[Path] = []
        for raw in self.watched_folders:
            expanded = Path(raw).expanduser().resolve()
            folders.append(expanded)
        return folders


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> AgentConfig:
    """Charge config.json ou le crée à partir des valeurs par défaut sûres."""
    if not config_path.exists():
        default_cfg = AgentConfig()
        save_config(default_cfg, config_path)
        return default_cfg

    with config_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    return AgentConfig(
        hub_url=str(data.get("hub_url", "http://localhost:8787")).rstrip("/"),
        agent_id=str(data.get("agent_id", "win-pc-01")),
        agent_token=str(data.get("agent_token", "CHANGE_ME_AT_PAIRING")),
        hmac_secret=str(data.get("hmac_secret", "CHANGE_ME_AT_PAIRING")),
        poll_interval_seconds=max(5, int(data.get("poll_interval_seconds", 15))),
        max_backoff_seconds=max(30, int(data.get("max_backoff_seconds", 120))),
        dry_run_default=bool(data.get("dry_run_default", True)),
        watched_folders=list(data.get("watched_folders", ["~/Downloads"])),
        ignored_extensions=[ext.lower() for ext in data.get("ignored_extensions", [])],
        ignored_prefixes=list(data.get("ignored_prefixes", ["~$", "."])),
    )


def save_config(cfg: AgentConfig, config_path: Path = DEFAULT_CONFIG_PATH) -> None:
    """Sauvegarde la configuration sur disque."""
    payload = {
        "hub_url": cfg.hub_url,
        "agent_id": cfg.agent_id,
        "agent_token": cfg.agent_token,
        "hmac_secret": cfg.hmac_secret,
        "poll_interval_seconds": cfg.poll_interval_seconds,
        "max_backoff_seconds": cfg.max_backoff_seconds,
        "dry_run_default": cfg.dry_run_default,
        "watched_folders": cfg.watched_folders,
        "ignored_extensions": cfg.ignored_extensions,
        "ignored_prefixes": cfg.ignored_prefixes,
    }
    with config_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
