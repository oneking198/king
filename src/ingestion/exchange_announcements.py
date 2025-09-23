"""Collectors for Shanghai and Shenzhen exchange announcements."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from bs4 import BeautifulSoup

from .base import BaseCollector


class ExchangeAnnouncementCollector(BaseCollector):
    """Collector for exchange announcements published on HTML bulletin boards."""

    def __init__(
        self,
        *,
        market: str = "sse",
        feed_url: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__("exchange_announcements", config=config)
        self.market = market
        self.feed_url = feed_url or self.config.get("feed_url")
        if not self.feed_url:
            raise ValueError("feed_url must be provided via argument or config")

    def fetch(self) -> str:
        response = self._request("GET", self.feed_url)
        return response.text

    def normalize(self, raw_data: str) -> Iterable[Dict[str, Any]]:
        soup = BeautifulSoup(raw_data, "html.parser")
        announcements = soup.select("li.announcement")
        normalized: List[Dict[str, Any]] = []
        for item in announcements:
            link_element = item.find("a")
            title = link_element.get_text(strip=True) if link_element else item.get_text(strip=True)
            url = link_element["href"] if link_element and link_element.has_attr("href") else None
            summary_tag = item.find("p", class_="summary") or item.find("span", class_="summary")
            summary = summary_tag.get_text(strip=True) if summary_tag else item.get_text(strip=True)
            published_raw = item.get("data-published") or item.get("data-time") or ""
            published_at = self._parse_datetime(published_raw)
            normalized.append(
                {
                    "source": self.source,
                    "market": self.market,
                    "title": title,
                    "url": url,
                    "published_at": published_at,
                    "summary": summary,
                }
            )
        return normalized

    @staticmethod
    def _parse_datetime(value: str) -> str:
        """Parse exchange timestamps into ISO format."""
        patterns = ["%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M", "%Y-%m-%d"]
        for pattern in patterns:
            try:
                return datetime.strptime(value, pattern).isoformat()
            except ValueError:
                continue
        return value
