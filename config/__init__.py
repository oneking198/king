"""Configuration helpers for ingestion collectors."""
from __future__ import annotations

from typing import Any, Dict, Mapping

from .settings import COLLECTOR_CONFIG


def _merge_dicts(base: Mapping[str, Any], override: Mapping[str, Any]) -> Dict[str, Any]:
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


def get_collector_config(source: str) -> Dict[str, Any]:
    """Return configuration for the given collector source."""
    default = COLLECTOR_CONFIG.get("default", {})
    specific = COLLECTOR_CONFIG.get(source, {})
    return _merge_dicts(default, specific)
