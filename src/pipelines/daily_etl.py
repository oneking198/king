"""Daily ETL pipeline orchestrating extraction, cleaning and analytics."""
from __future__ import annotations

import json
import logging
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Sequence

try:
    import pandas as pd
except ImportError as exc:  # pragma: no-cover - pandas is required by design
    raise RuntimeError("pandas is required for the daily_etl pipeline") from exc

from ..nlp.classifier import HybridClassifier, default_classifier
from ..nlp.sentiment import SentimentAnalyzer, get_sentiment_analyzer
from ..utils.text import NormalisationConfig, normalise_records, standardise_text

_LOGGER = logging.getLogger(__name__)


@dataclass
class DailyETLConfig:
    """Configuration required to run the daily ETL pipeline."""

    source: Any | None = None
    text_fields: Sequence[str] = ("title", "content")
    datetime_fields: Sequence[str] = ("published_at",)
    timestamp_field: str = "published_at"
    dedupe_on: Sequence[str] = ("source_id", "title", "content")
    timezone: str | None = "Asia/Shanghai"
    datetime_format: str = "%Y-%m-%d %H:%M:%S"
    warehouse_path: Path = Path("data/warehouse/daily_announcements.parquet")
    summary_path: Path = Path("data/metrics/daily_summary.parquet")
    classifier_factory: Optional[Callable[[], HybridClassifier]] = None
    sentiment_backend: str = "snownlp"
    sentiment_model: Optional[str] = None
    sentiment_device: Optional[str] = None
    top_k_keywords: int = 20


def run_daily_etl(config: DailyETLConfig) -> pd.DataFrame:
    """Execute the entire ETL workflow returning the enriched dataframe."""

    df = extract_data(config.source)
    if df.empty:
        _LOGGER.warning("No records found in source; pipeline completed with empty dataset")
        return df
    df = clean_dataframe(
        df,
        text_fields=config.text_fields,
        datetime_fields=config.datetime_fields,
        datetime_format=config.datetime_format,
        timezone=config.timezone,
    )
    df = deduplicate_dataframe(df, subset=config.dedupe_on)
    classifier = (
        config.classifier_factory()
        if config.classifier_factory is not None
        else default_classifier()
    )
    sentiment = get_sentiment_analyzer(
        backend=config.sentiment_backend,
        model_name=config.sentiment_model,
        device=config.sentiment_device,
    )
    df = enrich_with_nlp(df, classifier, sentiment, text_fields=config.text_fields)
    save_dataframe(df, config.warehouse_path)
    summary = build_daily_summary(
        df,
        timestamp_field=config.timestamp_field,
        text_fields=config.text_fields,
        label_field="classification_label",
        sentiment_field="sentiment_label",
        top_k=config.top_k_keywords,
    )
    if not summary.empty:
        save_dataframe(summary, config.summary_path)
    else:
        _LOGGER.warning("Summary dataset is empty; skipping export")
    return df


def extract_data(source: Any | None) -> pd.DataFrame:
    """Load raw records from *source* into a dataframe."""

    if source is None:
        raise ValueError("A data source must be provided for the ETL pipeline")
    if isinstance(source, pd.DataFrame):
        return source.copy()
    if callable(source):
        return extract_data(source())
    if isinstance(source, (list, tuple)):
        return pd.DataFrame(list(source))
    if isinstance(source, Iterable) and not isinstance(source, (str, bytes, Path)):
        return pd.DataFrame(list(source))
    path = Path(source)
    if not path.exists():
        raise FileNotFoundError(f"Source path {path} does not exist")
    if path.suffix.lower() in {".csv", ".txt"}:
        return pd.read_csv(path)
    if path.suffix.lower() in {".json", ".jsonl"}:
        if path.suffix.lower() == ".jsonl":
            return pd.read_json(path, lines=True)
        return pd.read_json(path)
    if path.suffix.lower() in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    raise ValueError(f"Unsupported source format for {path}")


def clean_dataframe(
    df: pd.DataFrame,
    *,
    text_fields: Sequence[str],
    datetime_fields: Sequence[str],
    datetime_format: str,
    timezone: str | None,
) -> pd.DataFrame:
    """Apply textual and datetime normalisation to the dataframe."""

    for field in text_fields:
        if field not in df.columns:
            df[field] = ""
    config = NormalisationConfig(
        text_fields=text_fields,
        datetime_fields=datetime_fields,
        datetime_format=datetime_format,
        timezone=timezone,
    )
    records = normalise_records(df.to_dict(orient="records"), config)
    cleaned_df = pd.DataFrame(records)
    cleaned_df = cleaned_df.reindex(columns=list(df.columns) + [col for col in cleaned_df.columns if col not in df.columns])
    combined_text = combine_text_columns(cleaned_df, text_fields)
    cleaned_df["combined_text"] = combined_text
    return cleaned_df


def combine_text_columns(df: pd.DataFrame, fields: Sequence[str]) -> pd.Series:
    """Merge textual *fields* into a single normalised column."""

    def _combine(row: pd.Series) -> str:
        parts = [standardise_text(row.get(field, ""), strip_html=False) for field in fields]
        return " ".join(part for part in parts if part)

    return df.apply(_combine, axis=1)


def deduplicate_dataframe(df: pd.DataFrame, *, subset: Sequence[str]) -> pd.DataFrame:
    """Drop duplicated rows based on *subset* of columns."""

    if not subset:
        return df
    subset = [col for col in subset if col in df.columns]
    if not subset:
        return df
    deduped = df.drop_duplicates(subset=subset, keep="last")
    deduped.reset_index(drop=True, inplace=True)
    return deduped


def enrich_with_nlp(
    df: pd.DataFrame,
    classifier: HybridClassifier,
    sentiment: SentimentAnalyzer,
    *,
    text_fields: Sequence[str],
) -> pd.DataFrame:
    """Apply classification and sentiment analysis to the dataframe."""

    if "combined_text" not in df.columns:
        df = df.copy()
        df["combined_text"] = combine_text_columns(df, text_fields)

    texts = df["combined_text"].fillna("").astype(str).tolist()
    classification_results = classifier.predict(texts)
    df = df.copy()
    df["classification_label"] = [result.label for result in classification_results]
    df["classification_rule_label"] = [result.rule_label for result in classification_results]
    df["classification_model_label"] = [result.model_label for result in classification_results]
    df["classification_scores"] = [json.dumps(result.scores, ensure_ascii=False) for result in classification_results]

    sentiment_results = sentiment.predict(texts)
    df["sentiment_score"] = [result.score for result in sentiment_results]
    df["sentiment_label"] = [result.label for result in sentiment_results]
    return df


_HOTWORD_RE = re.compile(r"[\u4e00-\u9fff]{2,}|[A-Za-z]{2,}")


def build_daily_summary(
    df: pd.DataFrame,
    *,
    timestamp_field: str,
    text_fields: Sequence[str],
    label_field: str,
    sentiment_field: str,
    top_k: int,
) -> pd.DataFrame:
    """Aggregate the enriched dataframe into daily metrics."""

    if df.empty or timestamp_field not in df.columns:
        return pd.DataFrame()
    working_df = df.copy()
    working_df["summary_text"] = combine_text_columns(working_df, text_fields)
    timestamps = pd.to_datetime(working_df[timestamp_field], errors="coerce")
    working_df = working_df.assign(summary_date=timestamps.dt.date)
    working_df = working_df.dropna(subset=["summary_date"])
    if working_df.empty:
        return pd.DataFrame()

    rows: list[dict[str, Any]] = []
    for date_value, group in working_df.groupby("summary_date"):
        total = len(group)
        positive = int((group[sentiment_field] == "positive").sum()) if sentiment_field in group else 0
        negative = int((group[sentiment_field] == "negative").sum()) if sentiment_field in group else 0
        label_distribution = (
            group[label_field].value_counts(dropna=True).to_dict() if label_field in group else {}
        )
        hotwords = extract_hotwords(group["summary_text"].dropna().astype(str).tolist(), top_k=top_k)
        rows.append(
            {
                "date": date_value,
                "announcement_count": total,
                "positive_ratio": positive / total if total else 0.0,
                "negative_ratio": negative / total if total else 0.0,
                "top_keywords": json.dumps(hotwords, ensure_ascii=False),
                "label_distribution": json.dumps(label_distribution, ensure_ascii=False),
            }
        )
    summary_df = pd.DataFrame(rows).sort_values("date")
    return summary_df


def extract_hotwords(texts: Sequence[str], top_k: int = 20) -> list[str]:
    """Identify most frequent keywords in *texts*."""

    counter: Counter[str] = Counter()
    for text in texts:
        for token in _HOTWORD_RE.findall(text):
            counter[token.lower()] += 1
    return [word for word, _ in counter.most_common(top_k)]


def save_dataframe(df: pd.DataFrame, path: Path) -> None:
    """Persist *df* to *path* using parquet with CSV fallback."""

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        df.to_parquet(path, index=False)
    except Exception as exc:  # pragma: no-cover - optional dependency
        fallback = path.with_suffix(path.suffix + ".csv")
        df.to_csv(fallback, index=False)
        _LOGGER.warning("Failed to write parquet to %s (%s). Fallback CSV stored at %s", path, exc, fallback)
