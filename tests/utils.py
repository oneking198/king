"""Testing utilities."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

import requests


class FakeResponse:
    """A minimal response object that mimics :class:`requests.Response`."""

    def __init__(
        self,
        *,
        status: int = 200,
        text: Optional[str] = None,
        json_data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.status_code = status
        self.headers = headers or {}
        self._json = json_data
        if json_data is not None:
            encoded = json.dumps(json_data).encode("utf-8")
            self.content = encoded
            self._text = text if text is not None else encoded.decode("utf-8")
        else:
            self._text = text or ""
            self.content = self._text.encode("utf-8")

    @property
    def text(self) -> str:
        return self._text

    def json(self) -> Dict[str, Any]:
        if self._json is None:
            raise ValueError("No JSON payload configured")
        return self._json

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")
