"""Collectors for social sentiment sources such as Weibo or Xueqiu."""
from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping, Optional

from .base import AuthenticationError, BaseCollector, CaptchaRequiredError


class SocialSentimentCollector(BaseCollector):
    """Collector for social media sentiment APIs that require authentication."""

    requires_authentication = True

    def __init__(
        self,
        *,
        api_url: Optional[str] = None,
        config: Optional[Mapping[str, Any]] = None,
        max_auth_attempts: int = 3,
    ) -> None:
        super().__init__("social_sentiment", config=config)
        self.api_url = api_url or self.config.get("api_url")
        if not self.api_url:
            raise ValueError("api_url must be provided")
        self.max_auth_attempts = max_auth_attempts

    def authenticate(self) -> None:
        auth_config = self.config.get("auth", {})
        login_url = auth_config.get("login_url")
        if not login_url:
            raise AuthenticationError("Missing login_url in configuration")

        username = auth_config.get("username")
        password = auth_config.get("password")
        captcha_code = auth_config.get("captcha_code")

        for attempt in range(self.max_auth_attempts):
            payload = {"username": username, "password": password}
            if attempt > 0 and captcha_code:
                payload["captcha"] = captcha_code

            response = self.session.post(login_url, json=payload)
            data = response.json() if response.content else {}

            if data.get("captcha_required"):
                if not captcha_code:
                    raise CaptchaRequiredError("Captcha required but no code provided")
                # Retry with captcha code in next iteration.
                continue

            token = data.get("token")
            if token:
                self.session.headers["Authorization"] = f"Bearer {token}"
                self._authenticated = True
                return

        raise AuthenticationError("Unable to authenticate after retries")

    def fetch(self) -> Mapping[str, Any]:
        response = self._authenticated_request("GET", self.api_url)
        return response.json()

    def normalize(self, raw_data: Mapping[str, Any]) -> Iterable[Dict[str, Any]]:
        posts = raw_data.get("posts", [])
        for post in posts:
            yield {
                "source": self.source,
                "platform": post.get("platform"),
                "user": post.get("user"),
                "content": post.get("content"),
                "sentiment": post.get("sentiment"),
                "published_at": post.get("published_at"),
                "url": post.get("url"),
            }
