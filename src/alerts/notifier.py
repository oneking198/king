"""Simple alerting helpers."""

from __future__ import annotations

import json
import os
from typing import Any

import requests

from src.config.logging import get_logger

LOGGER = get_logger(__name__)


def notify(message: str, *, metadata: dict[str, Any] | None = None) -> None:
    """Send an alert to the configured webhook endpoint."""
    webhook = os.getenv("ALERT_WEBHOOK_URL")
    payload = {"message": message, "metadata": metadata or {}}
    if not webhook:
        LOGGER.warning("Alert webhook is not configured", alert=payload)
        return

    try:
        response = requests.post(webhook, data=json.dumps(payload), timeout=5)
        response.raise_for_status()
    except Exception as exc:
        LOGGER.error("Failed to send alert", alert=payload, error=str(exc))
    else:
        LOGGER.info("Alert delivered", alert=payload)
