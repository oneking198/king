"""Utilities for cleaning and normalising textual content."""
from __future__ import annotations

import datetime as _dt
import json
import logging
import re
from dataclasses import dataclass
from html import unescape
from typing import Any, Iterable, Mapping, MutableMapping, Optional, Sequence

try:  # pragma: no-cover - optional dependency
    from bs4 import BeautifulSoup  # type: ignore
except Exception:  # pragma: no-cover - fallback when bs4 is not available
    BeautifulSoup = None  # type: ignore

try:  # pragma: no-cover - optional dependency
    from dateutil import parser as date_parser  # type: ignore
except Exception:  # pragma: no-cover - fallback when python-dateutil is not available
    date_parser = None  # type: ignore

try:  # pragma: no-cover - optional dependency
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no-cover - Python < 3.9 fallback
    from backports.zoneinfo import ZoneInfo  # type: ignore


_LOGGER = logging.getLogger(__name__)

_WHITESPACE_RE = re.compile(r"\s+")
_TAG_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class NormalisationConfig:
    """Configuration for :func:`standardise_record`.

    Parameters
    ----------
    text_fields:
        Textual fields to clean using :func:`standardise_text`.
    datetime_fields:
        Fields whose value should be parsed as datetimes using
        :func:`format_datetime`.
    datetime_format:
        Format string used when serialising datetime values.
    timezone:
        Timezone applied when normalising timestamps.
    """

    text_fields: Sequence[str]
    datetime_fields: Sequence[str] = ()
    datetime_format: str = "%Y-%m-%d %H:%M:%S"
    timezone: str | None = "Asia/Shanghai"


def clean_html(text: str) -> str:
    """Remove HTML tags and entities from the provided *text*.

    The function prefers :mod:`bs4` when available for robust HTML parsing.
    When BeautifulSoup cannot be imported a conservative regular-expression
    fallback is used instead. The output string is unescaped to convert common
    HTML entities into their unicode representation.
    """

    if not text:
        return ""

    text = str(text)
    if BeautifulSoup is not None:  # pragma: no-cover - optional dependency
        try:
            soup = BeautifulSoup(text, "lxml")
        except Exception:  # pragma: no-cover - fall back to built-in parser
            soup = BeautifulSoup(text, "html.parser")
        cleaned = soup.get_text(separator=" ")
    else:
        cleaned = _TAG_RE.sub(" ", text)
    cleaned = unescape(cleaned)
    return normalize_whitespace(cleaned)


def normalize_whitespace(text: str) -> str:
    """Collapse multiple whitespace characters into a single space."""

    if not text:
        return ""
    return _WHITESPACE_RE.sub(" ", str(text)).strip()


def format_datetime(
    value: Any,
    *,
    fmt: str = "%Y-%m-%d %H:%M:%S",
    timezone: str | None = "Asia/Shanghai",
) -> Optional[str]:
    """Parse *value* into a timezone-aware datetime string.

    The function accepts :class:`datetime.datetime`, :class:`datetime.date`,
    or string-like objects. Parsing relies on :mod:`python-dateutil` when
    available and otherwise falls back to ``fromisoformat`` and a limited set
    of common date/time formats.
    """

    if value in (None, ""):
        return None

    if isinstance(value, _dt.datetime):
        dt_value = value
    elif isinstance(value, _dt.date):
        dt_value = _dt.datetime.combine(value, _dt.time.min)
    else:
        text = normalize_whitespace(str(value))
        dt_value: Optional[_dt.datetime] = None
        if date_parser is not None:  # pragma: no-cover - optional dependency
            try:
                dt_value = date_parser.parse(text)
            except (ValueError, TypeError) as exc:  # pragma: no-cover
                _LOGGER.debug("dateutil failed to parse %s: %s", text, exc)
        if dt_value is None:
            for pattern in (
                "%Y-%m-%d %H:%M:%S",
                "%Y/%m/%d %H:%M:%S",
                "%Y-%m-%d",
                "%Y/%m/%d",
                "%Y%m%d",
            ):
                try:
                    dt_value = _dt.datetime.strptime(text, pattern)
                    break
                except ValueError:
                    continue
        if dt_value is None:
            try:
                dt_value = _dt.datetime.fromisoformat(text)
            except ValueError:
                _LOGGER.warning("Unable to parse datetime value: %s", value)
                return None

    if timezone:
        try:
            tzinfo = ZoneInfo(timezone)
            if dt_value.tzinfo is None:
                dt_value = dt_value.replace(tzinfo=_dt.timezone.utc)
            dt_value = dt_value.astimezone(tzinfo)
        except Exception as exc:  # pragma: no-cover - timezone loading issues
            _LOGGER.warning("Failed to apply timezone %s: %s", timezone, exc)
    else:
        if dt_value.tzinfo is not None:
            dt_value = dt_value.astimezone(_dt.timezone.utc).replace(tzinfo=None)

    return dt_value.strftime(fmt)


def standardise_text(text: str, *, strip_html: bool = True) -> str:
    """Normalise *text* via HTML sanitisation and whitespace collapsing."""

    if not text:
        return ""

    cleaned = clean_html(text) if strip_html else str(text)
    return normalize_whitespace(cleaned)


def standardise_record(
    record: MutableMapping[str, Any] | Mapping[str, Any],
    config: NormalisationConfig,
) -> MutableMapping[str, Any]:
    """Standardise textual and datetime fields inside *record*.

    The function returns a mutable copy of the original mapping to avoid
    unexpected side effects when the caller supplies an immutable mapping.
    Textual fields are normalised via :func:`standardise_text` whilst datetime
    fields are parsed using :func:`format_datetime`.
    """

    data = dict(record)
    for field in config.text_fields:
        if field in data:
            data[field] = standardise_text(data.get(field, ""))
    for field in config.datetime_fields:
        if field in data:
            data[field] = format_datetime(
                data.get(field),
                fmt=config.datetime_format,
                timezone=config.timezone,
            )
    return data


def dumps_record(record: Mapping[str, Any]) -> str:
    """Serialise *record* into a stable JSON string useful for hashing."""

    return json.dumps(record, ensure_ascii=False, sort_keys=True)


def normalise_records(
    records: Iterable[Mapping[str, Any]],
    config: NormalisationConfig,
) -> list[MutableMapping[str, Any]]:
    """Apply :func:`standardise_record` to an iterable of *records*."""

    return [standardise_record(record, config) for record in records]
