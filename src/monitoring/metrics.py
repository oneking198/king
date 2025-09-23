"""Prometheus metrics for orchestration tasks."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter

from prometheus_client import CollectorRegistry, Counter, Histogram, push_to_gateway

REGISTRY = CollectorRegistry()
TASK_RUN_COUNTER = Counter(
    "pipeline_task_runs_total",
    "Number of task runs",
    ["task", "status"],
    registry=REGISTRY,
)
TASK_DURATION = Histogram(
    "pipeline_task_duration_seconds",
    "Duration of task runs",
    ["task"],
    registry=REGISTRY,
)


@contextmanager
def track_task_metrics(task_name: str) -> Iterator[None]:
    """Context manager to capture metrics for a task."""
    start = perf_counter()
    try:
        yield
    except Exception:
        TASK_RUN_COUNTER.labels(task=task_name, status="failed").inc()
        push_metrics()
        raise
    else:
        TASK_RUN_COUNTER.labels(task=task_name, status="succeeded").inc()
        TASK_DURATION.labels(task=task_name).observe(perf_counter() - start)
        push_metrics()


def push_metrics(gateway: str | None = None) -> None:
    """Push metrics to a Prometheus push gateway if configured."""
    if gateway is None:
        from os import getenv

        gateway = getenv("PROMETHEUS_PUSHGATEWAY", "pushgateway:9091")
    try:
        push_to_gateway(gateway, job="news_pipeline", registry=REGISTRY)
    except Exception:
        # Metrics push failures should not interrupt the flow.
        pass
