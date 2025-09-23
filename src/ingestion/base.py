"""Base collector infrastructure for data ingestion modules."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, Iterable, List, Mapping, Optional
import time

import requests

from config import get_collector_config


class CollectorError(Exception):
    """Base exception for collector failures."""


class AuthenticationError(CollectorError):
    """Raised when authentication fails."""


class CaptchaRequiredError(AuthenticationError):
    """Raised when the remote service requires a captcha challenge."""


def _merge_dicts(base: Mapping[str, Any], override: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Recursively merge two dictionaries."""
    if override is None:
        return dict(base)

    merged: Dict[str, Any] = dict(base)
    for key, value in override.items():
        if (
            key in merged
            and isinstance(merged[key], Mapping)
            and isinstance(value, Mapping)
        ):
            merged[key] = _merge_dicts(merged[key], value)
        else:
            merged[key] = value
    return merged


class BaseCollector(ABC):
    """Abstract base class for collectors.

    Subclasses implement :meth:`fetch` and :meth:`normalize` to retrieve raw
    channel data and transform it into the project standard schema. Consumers
    should call :meth:`collect` to obtain normalized payloads.
    """

    #: Whether the collector requires authentication before fetching data.
    requires_authentication: bool = False

    def __init__(
        self,
        source: str,
        *,
        config: Optional[Mapping[str, Any]] = None,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.source = source
        base_config = get_collector_config(source)
        self.config = _merge_dicts(base_config, config)
        self.session = session or requests.Session()
        self.session.headers.update(self.config.get("headers", {}))
        self._authenticated = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def collect(self) -> List[Dict[str, Any]]:
        """Fetch and normalize data from the channel."""
        if self.requires_authentication:
            self.ensure_authenticated()
        raw_payload = self.fetch()
        normalized = list(self.normalize(raw_payload))
        return normalized

    @abstractmethod
    def fetch(self) -> Any:
        """Return raw data from the upstream source."""

    @abstractmethod
    def normalize(self, raw_data: Any) -> Iterable[Dict[str, Any]]:
        """Yield normalized records from the raw payload."""

    # ------------------------------------------------------------------
    # Authentication helpers
    # ------------------------------------------------------------------
    def ensure_authenticated(self) -> None:
        """Authenticate once if required."""
        if not self.requires_authentication:
            return
        if self._authenticated:
            return
        self.authenticate()
        self._authenticated = True

    def authenticate(self) -> None:
        """Perform authentication for the collector.

        Subclasses overriding this method should set ``self._authenticated`` to
        ``True`` when authentication succeeds and raise
        :class:`AuthenticationError` otherwise.
        """
        raise AuthenticationError("Collector does not implement authentication")

    # ------------------------------------------------------------------
    # HTTP helpers
    # ------------------------------------------------------------------
    def _request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        """Perform an HTTP request with retry and configuration support."""
        max_retries = kwargs.pop("max_retries", self.config.get("max_retries", 3))
        retry_delay = kwargs.pop("retry_delay", self.config.get("retry_delay", 0))
        headers = _merge_dicts(self.config.get("headers", {}), kwargs.pop("headers", None))
        proxies = kwargs.pop("proxies", self.config.get("proxies"))
        timeout = kwargs.pop("timeout", self.config.get("timeout", 10))

        attempt = 0
        while True:
            try:
                response = self.session.request(
                    method,
                    url,
                    headers=headers,
                    proxies=proxies,
                    timeout=timeout,
                    **kwargs,
                )

                if response.status_code == 401 and self.requires_authentication:
                    # Token might have expired; attempt to re-authenticate once.
                    self._authenticated = False
                    self.ensure_authenticated()
                    raise AuthenticationError("Re-authenticated, retry request")

                response.raise_for_status()
                return response
            except (requests.RequestException, AuthenticationError) as exc:
                attempt += 1
                if attempt > max_retries:
                    raise CollectorError(str(exc)) from exc
                if retry_delay:
                    time.sleep(retry_delay)

    def _authenticated_request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        """Wrapper ensuring authentication before making the request."""
        if self.requires_authentication:
            self.ensure_authenticated()
        return self._request(method, url, **kwargs)
