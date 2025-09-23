"""Notification utilities for dispatching daily reports."""
from __future__ import annotations

import base64
import hmac
import hashlib
import json
import logging
import smtplib
import time
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

import requests

_LOGGER = logging.getLogger(__name__)


class NotificationError(RuntimeError):
    """Raised when a notification channel fails to deliver a message."""


@dataclass
class MessagePayload:
    """Structured payload passed to notifiers."""

    subject: str
    body: str
    body_format: str = "markdown"
    attachments: List[Path] = field(default_factory=list)

    def as_email(self) -> EmailMessage:
        message = EmailMessage()
        message["Subject"] = self.subject
        message.set_content(self.body, subtype=_email_subtype(self.body_format))
        for attachment in self.attachments:
            attachment = Path(attachment)
            if not attachment.exists():
                _LOGGER.warning("Attachment %s is missing and will be skipped", attachment)
                continue
            with attachment.open("rb") as handle:
                data = handle.read()
            maintype, subtype = _guess_mime_type(attachment)
            message.add_attachment(
                data,
                maintype=maintype,
                subtype=subtype,
                filename=attachment.name,
            )
        return message


@dataclass
class EmailConfig:
    host: str
    port: int = 587
    username: Optional[str] = None
    password: Optional[str] = None
    use_tls: bool = True
    sender: Optional[str] = None


@dataclass
class WebhookConfig:
    url: str
    secret: Optional[str] = None


class Notifier:
    """Abstract notifier interface."""

    def send(self, payload: MessagePayload, recipients: Iterable[str] | None = None) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class EmailNotifier(Notifier):
    """Send reports via SMTP."""

    def __init__(self, config: EmailConfig) -> None:
        self._config = config

    def send(self, payload: MessagePayload, recipients: Iterable[str] | None = None) -> None:
        if not recipients:
            raise NotificationError("Email recipients must be provided")
        email = payload.as_email()
        sender = self._config.sender or (self._config.username if self._config.username else "noreply@example.com")
        email["From"] = sender
        email["To"] = ", ".join(recipients)

        try:
            with smtplib.SMTP(self._config.host, self._config.port, timeout=30) as smtp:
                if self._config.use_tls:
                    smtp.starttls()
                if self._config.username and self._config.password:
                    smtp.login(self._config.username, self._config.password)
                smtp.send_message(email)
        except Exception as exc:  # pragma: no cover - depends on external SMTP
            raise NotificationError(f"Failed to send email: {exc}") from exc


class FeishuNotifier(Notifier):
    """Send markdown reports to Feishu robots."""

    def __init__(self, config: WebhookConfig) -> None:
        self._config = config

    def send(self, payload: MessagePayload, recipients: Iterable[str] | None = None) -> None:  # pylint: disable=unused-argument
        body = payload.body
        if payload.attachments:
            body += "\n\n附件:\n" + "\n".join(_summarize_attachments(payload.attachments))

        headers = {"Content-Type": "application/json"}
        json_data: Dict[str, Any]
        if payload.body_format == "markdown":
            json_data = {
                "msg_type": "post",
                "content": {
                    "post": {
                        "zh_cn": {
                            "title": payload.subject,
                            "content": [[{"tag": "text", "text": body}]],
                        }
                    }
                },
            }
        else:
            json_data = {"msg_type": "text", "content": {"text": body}}

        params: Dict[str, str] = {}
        if self._config.secret:
            timestamp, sign = _sign(self._config.secret)
            params.update({"timestamp": timestamp, "sign": sign})

        response = requests.post(self._config.url, params=params, headers=headers, data=json.dumps(json_data), timeout=15)
        if response.status_code >= 300:
            raise NotificationError(f"Feishu webhook failed: {response.text}")


class WeComNotifier(Notifier):
    """Send markdown messages to WeCom robot webhooks."""

    def __init__(self, config: WebhookConfig) -> None:
        self._config = config

    def send(self, payload: MessagePayload, recipients: Iterable[str] | None = None) -> None:  # pylint: disable=unused-argument
        body = payload.body
        if payload.attachments:
            body += "\n\n附件:\n" + "\n".join(_summarize_attachments(payload.attachments))

        json_data = {
            "msgtype": "markdown" if payload.body_format in {"markdown", "html"} else "text",
            "markdown" if payload.body_format in {"markdown", "html"} else "text": {
                "content": body if payload.body_format != "html" else _strip_html(payload.body)
            },
        }

        params: Dict[str, str] = {}
        if self._config.secret:
            timestamp, sign = _sign(self._config.secret)
            params.update({"timestamp": timestamp, "sign": sign})

        response = requests.post(self._config.url, params=params, json=json_data, timeout=15)
        if response.status_code >= 300:
            raise NotificationError(f"WeCom webhook failed: {response.text}")


class NotifierFactory:
    """Factory method to build notifiers from dictionaries."""

    @staticmethod
    def from_config(config: Mapping[str, Any]) -> Notifier:
        channel = config.get("channel")
        if channel == "email":
            email_config = EmailConfig(**config["params"])
            return EmailNotifier(email_config)
        if channel == "feishu":
            return FeishuNotifier(WebhookConfig(**config["params"]))
        if channel in {"wecom", "wechat"}:
            return WeComNotifier(WebhookConfig(**config["params"]))
        raise ValueError(f"Unsupported notification channel: {channel}")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _email_subtype(format_name: str) -> str:
    mapping = {
        "markdown": "markdown",
        "html": "html",
        "text": "plain",
    }
    return mapping.get(format_name.lower(), "plain")


def _guess_mime_type(path: Path) -> tuple[str, str]:
    suffix = path.suffix.lower()
    if suffix in {".htm", ".html"}:
        return "text", "html"
    if suffix in {".md", ".markdown"}:
        return "text", "markdown"
    if suffix == ".pdf":
        return "application", "pdf"
    return "application", "octet-stream"


def _strip_html(html_body: str) -> str:
    """Naive HTML to text conversion suitable for webhook payloads."""

    try:
        from html.parser import HTMLParser
    except ImportError:  # pragma: no cover
        return html_body

    class _StrippingParser(HTMLParser):
        def __init__(self) -> None:
            super().__init__()
            self._chunks: List[str] = []

        def handle_data(self, data: str) -> None:  # pragma: no cover - trivial
            self._chunks.append(data)

        def get_data(self) -> str:
            return "".join(self._chunks)

    parser = _StrippingParser()
    parser.feed(html_body)
    return parser.get_data()


def _summarize_attachments(paths: Iterable[Path]) -> List[str]:
    summary = []
    for path in paths:
        path = Path(path)
        if path.exists():
            size = path.stat().st_size
            summary.append(f"- {path.name} ({size / 1024:.1f} KB) -> {path.resolve()}")
        else:
            summary.append(f"- {path.name} (missing)")
    return summary


def _sign(secret: str) -> tuple[str, str]:
    timestamp = str(int(time.time()))
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(secret.encode("utf-8"), string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
    sign = base64.b64encode(hmac_code).decode("utf-8")
    return timestamp, sign

