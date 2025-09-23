"""Collector for company announcements from official sources."""
from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping, Optional

from .base import (
    AuthenticationError,
    BaseCollector,
    CaptchaRequiredError,
)


class CompanyAnnouncementCollector(BaseCollector):
    """Collector that integrates with JSON based company announcement APIs."""

    requires_authentication = True

    def __init__(
        self,
        *,
        api_url: Optional[str] = None,
        config: Optional[Mapping[str, Any]] = None,
    ) -> None:
        super().__init__("company_announcements", config=config)
        self.api_url = api_url or self.config.get("api_url")
        if not self.api_url:
            raise ValueError("api_url must be provided")
        self._token: Optional[str] = None

    # Authentication -----------------------------------------------------
    def authenticate(self) -> None:
        auth_config = self.config.get("auth", {})
        login_url = auth_config.get("login_url")
        if not login_url:
            raise AuthenticationError("Missing login_url in configuration")

        credentials = {
            "username": auth_config.get("username"),
            "password": auth_config.get("password"),
        }
        captcha_code = auth_config.get("captcha_code")

        response = self.session.post(login_url, json=credentials)
        data = response.json() if response.content else {}

        if data.get("captcha_required"):
            if not captcha_code:
                raise CaptchaRequiredError("Captcha required but not provided")
            credentials["captcha"] = captcha_code
            response = self.session.post(login_url, json=credentials)
            data = response.json() if response.content else {}

        token = data.get("token")
        if not token:
            raise AuthenticationError("Authentication failed")

        self._token = token
        self.session.headers["Authorization"] = f"Bearer {token}"
        self._authenticated = True

    # Data retrieval -----------------------------------------------------
    def fetch(self) -> Dict[str, Any]:
        response = self._authenticated_request("GET", self.api_url)
        return response.json()

    def normalize(self, raw_data: Mapping[str, Any]) -> Iterable[Dict[str, Any]]:
        announcements = raw_data.get("announcements", [])
        normalized = []
        for item in announcements:
            normalized.append(
                {
                    "source": self.source,
                    "title": item.get("title"),
                    "url": item.get("url"),
                    "published_at": item.get("published_at") or item.get("date"),
                    "summary": item.get("summary") or item.get("content"),
                }
            )
        return normalized
