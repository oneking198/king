"""Application logging configuration."""

from __future__ import annotations

import logging
import os
from typing import Any

import structlog


def _get_log_level() -> int:
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    return getattr(logging, level, logging.INFO)


def configure_logging() -> None:
    """Configure structlog to emit JSON logs."""
    timestamp_format = "%Y-%m-%dT%H:%M:%S%z"
    shared_processors: list[Any] = [
        structlog.processors.TimeStamper(fmt=timestamp_format, key="timestamp"),
        structlog.processors.add_log_level,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
    ]

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.processors.EventRenamer("message"),
            structlog.processors.dict_tracebacks,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(_get_log_level()),
        context_class=dict,
        cache_logger_on_first_use=True,
    )

    logging.basicConfig(level=_get_log_level())


def get_logger(name: str | None = None, **kwargs: dict[str, Any]) -> Any:
    """Return a configured structlog logger."""
    if not structlog.is_configured():
        configure_logging()
    logger = structlog.get_logger(name)
    if kwargs:
        logger = logger.bind(**kwargs)
    return logger
