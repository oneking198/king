"""Lightweight subset of the :mod:`requests` API used for unit testing."""
from __future__ import annotations

from typing import Any, Dict


class RequestException(Exception):
    """Base exception for HTTP related errors."""


class HTTPError(RequestException):
    """Raised when an HTTP response indicates a client or server error."""


class Session:
    """Minimal session implementation compatible with the collectors."""

    def __init__(self) -> None:
        self.headers: Dict[str, str] = {}

    def request(self, method: str, url: str, **kwargs: Any):  # pragma: no cover - patched in tests
        raise NotImplementedError("HTTP requests should be mocked in tests")

    def get(self, url: str, **kwargs: Any):
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any):
        return self.request("POST", url, **kwargs)
