"""Notifications through a generic incoming webhook.

The payload is {"text": "..."} which Mattermost, Rocket.Chat and Slack-compatible servers
all accept. Failures are swallowed on purpose: a broken chat must not break remediation.
"""

from __future__ import annotations

import logging

import httpx

log = logging.getLogger(__name__)


class Notifier:
    def __init__(self, webhook_url: str = "") -> None:
        self._url = webhook_url

    def send(self, text: str) -> None:
        if not self._url:
            return
        try:
            httpx.post(self._url, json={"text": text}, timeout=5.0)
        except Exception as exc:  # noqa: BLE001
            log.warning("notification failed: %s", exc)
