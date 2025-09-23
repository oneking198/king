"""Data quality checks for the pipeline."""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

Record = Mapping[str, object]


@dataclass
class QualityReport:
    """Summary of quality checks."""

    deduplication_rate: float
    field_completeness: dict[str, float]
    sentiment_accuracy: float


def calculate_deduplication_rate(records: Sequence[Record], *, id_column: str) -> float:
    """Return the proportion of unique records."""
    total = len(records)
    if total == 0:
        return 1.0
    seen: set[object] = set()
    duplicates = 0
    for record in records:
        identifier = record.get(id_column)
        if identifier in seen:
            duplicates += 1
        else:
            seen.add(identifier)
    return 1 - duplicates / total


def calculate_field_completeness(
    records: Sequence[Record], *, required_fields: Iterable[str]
) -> dict[str, float]:
    """Return completeness for each required field."""
    total = len(records)
    completeness: dict[str, float] = {}
    for field in required_fields:
        if total == 0:
            completeness[field] = 0.0
            continue
        present = sum(
            1
            for record in records
            if field in record and record[field] not in (None, "")
        )
        completeness[field] = present / total
    return completeness


def estimate_sentiment_accuracy(
    records: Sequence[Record],
    *,
    label_column: str,
    prediction_column: str,
    sample_size: int = 50,
    random_state: int | None = 42,
) -> float:
    """Estimate accuracy of sentiment predictions using a sample."""
    labeled = [
        record
        for record in records
        if record.get(label_column) is not None
        and record.get(prediction_column) is not None
    ]
    total = len(labeled)
    if total == 0:
        return 0.0

    if total > sample_size:
        rng = random.Random(random_state)
        labeled = rng.sample(labeled, sample_size)

    matches = sum(
        1
        for record in labeled
        if record.get(label_column) == record.get(prediction_column)
    )
    return matches / len(labeled)


def build_quality_report(
    records: Sequence[Record],
    *,
    id_column: str,
    required_fields: Iterable[str],
    label_column: str,
    prediction_column: str,
    sample_size: int = 50,
) -> QualityReport:
    """Compute all quality metrics and return a report."""
    return QualityReport(
        deduplication_rate=calculate_deduplication_rate(records, id_column=id_column),
        field_completeness=calculate_field_completeness(
            records, required_fields=required_fields
        ),
        sentiment_accuracy=estimate_sentiment_accuracy(
            records,
            label_column=label_column,
            prediction_column=prediction_column,
            sample_size=sample_size,
        ),
    )
