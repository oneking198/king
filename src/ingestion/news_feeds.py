"""Collectors for RSS or API based news feeds."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, Iterable, Optional

from .base import BaseCollector


class NewsFeedCollector(BaseCollector):
    """Collector for RSS/Atom feeds served over HTTP."""

    def __init__(
        self,
        *,
        feed_url: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__("news_feeds", config=config)
        self.feed_url = feed_url or self.config.get("feed_url")
        if not self.feed_url:
            raise ValueError("feed_url must be provided")

    def fetch(self) -> str:
        response = self._request("GET", self.feed_url)
        return response.text

    def normalize(self, raw_data: str) -> Iterable[Dict[str, Any]]:
        root = ET.fromstring(raw_data)
        channel = root.find("channel") or root
        for item in channel.findall("item"):
            yield {
                "source": self.source,
                "title": self._get_text(item, "title"),
                "url": self._get_text(item, "link"),
                "published_at": self._parse_datetime(self._get_text(item, "pubDate")),
                "summary": self._get_text(item, "description"),
            }

    @staticmethod
    def _get_text(parent: ET.Element, name: str) -> Optional[str]:
        element = parent.find(name)
        if element is None:
            return None
        return element.text.strip() if element.text else None

    @staticmethod
    def _parse_datetime(value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        try:
            return datetime.strptime(value, "%a, %d %b %Y %H:%M:%S %z").isoformat()
        except ValueError:
            return value
