from __future__ import annotations

import json
import logging
from typing import Any, Dict, List

import httpx

from agent_config import AgentConfig
from security import sign_payload

logger = logging.getLogger("nemesis.hub")


class HubClient:
    """Client HTTPS sortant vers le Hub Cloud (aucun port entrant requis)."""

    def __init__(self, config: AgentConfig) -> None:
        self.config = config
        self._client = httpx.Client(
            base_url=config.hub_url,
            timeout=httpx.Timeout(10.0, connect=5.0),
        )

    def _signed_headers(self, body_bytes: bytes) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.agent_token}",
            "X-Agent-Id": self.config.agent_id,
            "X-Nemesis-Signature": sign_payload(body_bytes, self.config.hmac_secret),
            "Content-Type": "application/json",
        }

    def send_heartbeat(self, watched_count: int) -> bool:
        payload = {
            "agent_id": self.config.agent_id,
            "status": "online",
            "watched_folders": watched_count,
            "version": "0.5.0",
        }
        body = json.dumps(payload).encode("utf-8")
        try:
            res = self._client.post(
                "/api/agent/heartbeat",
                content=body,
                headers=self._signed_headers(body),
            )
            return res.status_code < 400
        except httpx.RequestError as exc:
            logger.debug("Hub inaccessible pour heartbeat : %s", exc)
            return False

    def fetch_pending_tasks(self) -> List[Dict[str, Any]]:
        try:
            res = self._client.get(
                f"/api/agent/tasks/pending?agent_id={self.config.agent_id}",
                headers={"Authorization": f"Bearer {self.config.agent_token}"},
            )
            if res.status_code != 200:
                return []
            data = res.json()
            tasks = data.get("tasks", [])
            return tasks if isinstance(tasks, list) else []
        except (httpx.RequestError, ValueError) as exc:
            logger.debug("Impossible de récupérer les tâches : %s", exc)
            return []

    def report_task_result(self, task_id: str, result: Dict[str, Any]) -> bool:
        body = json.dumps(result, ensure_ascii=False).encode("utf-8")
        try:
            res = self._client.post(
                f"/api/agent/tasks/{task_id}/result",
                content=body,
                headers=self._signed_headers(body),
            )
            return res.status_code < 400
        except httpx.RequestError:
            return False

    def push_logs(self, logs: List[Dict[str, Any]]) -> bool:
        if not logs:
            return True
        body = json.dumps({"agent_id": self.config.agent_id, "logs": logs}, ensure_ascii=False).encode("utf-8")
        try:
            res = self._client.post(
                "/api/agent/logs/batch",
                content=body,
                headers=self._signed_headers(body),
            )
            return res.status_code < 400
        except httpx.RequestError:
            return False

    def close(self) -> None:
        self._client.close()
