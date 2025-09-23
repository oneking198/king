"""Prefect flow definition for the news analytics pipeline."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from prefect import flow, task
from prefect.task_runners import SequentialTaskRunner

from src.alerts.notifier import notify
from src.config.logging import get_logger
from src.monitoring.metrics import track_task_metrics
from src.quality.checks import QualityReport, build_quality_report

LOGGER = get_logger("pipeline")
QUALITY_THRESHOLDS = {
    "deduplication_rate": 0.9,
    "field_completeness": 0.95,
    "sentiment_accuracy": 0.85,
}


@task(name="collect_raw_news", retries=3, retry_delay_seconds=300)
def collect_raw_news() -> list[dict[str, Any]]:
    """Simulate news collection from external sources."""
    with track_task_metrics("collect_raw_news"):
        LOGGER.info("Collecting raw news data")
        records = [
            {
                "id": "1",
                "title": "Tech stocks rally",
                "content": "Markets surged as tech led gains.",
                "sentiment_label": "positive",
                "sentiment_prediction": "positive",
            },
            {
                "id": "2",
                "title": "Global markets dip",
                "content": "Concerns over inflation caused declines.",
                "sentiment_label": "negative",
                "sentiment_prediction": "negative",
            },
            {
                "id": "2",
                "title": "Global markets dip",
                "content": "Concerns over inflation caused declines.",
                "sentiment_label": "negative",
                "sentiment_prediction": "neutral",
            },
        ]
        LOGGER.info("Collected items", count=len(records))
        return records


@task(name="run_etl", retries=2, retry_delay_seconds=120)
def run_etl(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Basic ETL transformations."""
    with track_task_metrics("run_etl"):
        LOGGER.info("Running ETL transformations")
        seen: set[str] = set()
        transformed: list[dict[str, Any]] = []
        for record in records:
            identifier = str(record.get("id"))
            if identifier in seen:
                continue
            seen.add(identifier)
            cleaned = {
                **record,
                "title_length": len(record.get("title", "")),
                "content_length": len(record.get("content", "")),
            }
            transformed.append(cleaned)
        LOGGER.info("ETL completed", rows=len(transformed))
        return transformed


@task(name="generate_report", retries=1, retry_delay_seconds=60)
def generate_report(records: list[dict[str, Any]]) -> Path:
    """Persist an aggregated report to disk."""
    with track_task_metrics("generate_report"):
        LOGGER.info("Generating analytics report")
        counter = Counter(
            record.get("sentiment_prediction", "unknown") for record in records
        )
        report = {"sentiment_summary": dict(counter)}
        report_dir = Path("reports")
        report_dir.mkdir(exist_ok=True)
        report_path = report_dir / "daily_sentiment_report.json"
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False))
        LOGGER.info("Report written", path=str(report_path))
        return report_path


@task(name="quality_checks")
def run_quality_checks(records: list[dict[str, Any]]) -> QualityReport:
    """Execute data quality checks on the processed data."""
    with track_task_metrics("quality_checks"):
        LOGGER.info("Running data quality checks")
        report = build_quality_report(
            records,
            id_column="id",
            required_fields=[
                "title",
                "content",
                "sentiment_label",
                "sentiment_prediction",
            ],
            label_column="sentiment_label",
            prediction_column="sentiment_prediction",
            sample_size=10,
        )
        LOGGER.info(
            "Quality report",
            deduplication_rate=report.deduplication_rate,
            field_completeness=report.field_completeness,
            sentiment_accuracy=report.sentiment_accuracy,
        )
        _enforce_thresholds(report)
        return report


def _enforce_thresholds(report: QualityReport) -> None:
    """Raise alerts when thresholds are not met."""
    failures: dict[str, Any] = {}
    if report.deduplication_rate < QUALITY_THRESHOLDS["deduplication_rate"]:
        failures["deduplication_rate"] = report.deduplication_rate

    for field, completeness in report.field_completeness.items():
        if completeness < QUALITY_THRESHOLDS["field_completeness"]:
            failures.setdefault("field_completeness", {})[field] = completeness

    if report.sentiment_accuracy < QUALITY_THRESHOLDS["sentiment_accuracy"]:
        failures["sentiment_accuracy"] = report.sentiment_accuracy

    if failures:
        notify("Data quality thresholds breached", metadata={"metrics": failures})


@flow(name="news_analytics_pipeline", task_runner=SequentialTaskRunner())
def news_pipeline() -> None:
    """Execute the entire pipeline end-to-end."""
    try:
        raw = collect_raw_news.submit()
        transformed = run_etl.submit(raw)
        report_path_future = generate_report.submit(transformed)
        quality_future = run_quality_checks.submit(transformed)
        report_path = report_path_future.result()
        quality_report = quality_future.result()
        LOGGER.info(
            "Pipeline completed successfully",
            report=str(report_path),
            quality=quality_report.__dict__,
        )
    except Exception as exc:
        notify("Pipeline execution failed", metadata={"error": str(exc)})
        raise


if __name__ == "__main__":
    news_pipeline.serve(name="daily-news-pipeline", cron="0 6 * * *")
