from __future__ import annotations

import pytest

from src.quality.checks import (
    QualityReport,
    build_quality_report,
    calculate_deduplication_rate,
    calculate_field_completeness,
    estimate_sentiment_accuracy,
)


def _sample_records() -> list[dict[str, str]]:
    return [
        {
            "id": "1",
            "title": "a",
            "content": "b",
            "sentiment_label": "pos",
            "sentiment_prediction": "pos",
        },
        {
            "id": "1",
            "title": "a",
            "content": "b",
            "sentiment_label": "pos",
            "sentiment_prediction": "pos",
        },
        {
            "id": "2",
            "title": "c",
            "content": "d",
            "sentiment_label": "neg",
            "sentiment_prediction": "pos",
        },
    ]


def test_deduplication_rate() -> None:
    records = _sample_records()
    assert calculate_deduplication_rate(records, id_column="id") == pytest.approx(2 / 3)


def test_field_completeness() -> None:
    records = _sample_records()
    completeness = calculate_field_completeness(
        records, required_fields=["title", "content", "missing"]
    )
    assert completeness["title"] == 1.0
    assert completeness["content"] == 1.0
    assert completeness["missing"] == 0.0


def test_sentiment_accuracy_sampling() -> None:
    records = _sample_records()
    accuracy = estimate_sentiment_accuracy(
        records,
        label_column="sentiment_label",
        prediction_column="sentiment_prediction",
        sample_size=10,
        random_state=1,
    )
    assert accuracy == pytest.approx(2 / 3)


def test_quality_report() -> None:
    records = _sample_records()
    report = build_quality_report(
        records,
        id_column="id",
        required_fields=["title", "content"],
        label_column="sentiment_label",
        prediction_column="sentiment_prediction",
        sample_size=10,
    )
    assert isinstance(report, QualityReport)
    assert report.field_completeness["title"] == 1.0
