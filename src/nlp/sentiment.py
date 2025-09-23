"""Sentiment analysis helpers with lightweight caching."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional, Sequence

_LOGGER = logging.getLogger(__name__)

try:  # pragma: no-cover - optional dependency
    from snownlp import SnowNLP  # type: ignore
except Exception:  # pragma: no-cover - fallback
    SnowNLP = None  # type: ignore

try:  # pragma: no-cover - optional dependency
    from transformers import pipeline  # type: ignore
except Exception:  # pragma: no-cover
    pipeline = None  # type: ignore

_POSITIVE_LEXICON = {"利好", "上涨", "增长", "创新高", "获批"}
_NEGATIVE_LEXICON = {"下跌", "亏损", "预警", "违规", "处罚"}


@dataclass
class SentimentResult:
    score: float
    label: str


class SentimentAnalyzer:
    """Wrapper around different Chinese sentiment models with caching."""

    def __init__(self, backend: str = "snownlp", model_name: Optional[str] = None, device: Optional[str] = None) -> None:
        self.backend = backend
        self.model_name = model_name or "HFL/chinese-roberta-wwm-ext"
        self.device = device
        self._model = None

    def _load_model(self):
        if self._model is not None:
            return self._model
        if self.backend == "snownlp" and SnowNLP is not None:
            self._model = SnowNLP
        elif self.backend == "transformers" and pipeline is not None:
            try:
                self._model = pipeline("sentiment-analysis", model=self.model_name, device=self.device)
            except Exception as exc:  # pragma: no-cover
                _LOGGER.warning("Failed to load transformers sentiment model %s: %s", self.model_name, exc)
                self._model = None
        if self._model is None:
            _LOGGER.warning("Falling back to lexicon-based sentiment due to missing dependencies")
        return self._model

    def predict(self, texts: Sequence[str]) -> list[SentimentResult]:
        model = self._load_model()
        results: list[SentimentResult] = []
        if model is None:
            for text in texts:
                score = self._lexicon_sentiment(text or "")
                results.append(self._score_to_result(score))
            return results
        if self.backend == "snownlp" and SnowNLP is not None:
            for text in texts:
                instance = SnowNLP(text or "")
                results.append(self._score_to_result(float(instance.sentiments)))
        elif self.backend == "transformers" and pipeline is not None:
            outputs = model(list(texts))
            for output in outputs:
                label = str(output.get("label", "neutral")).lower()
                raw_score = float(output.get("score", 0.5))
                if "neg" in label:
                    score = 1 - raw_score
                else:
                    score = raw_score
                results.append(self._score_to_result(score))
        else:
            for text in texts:
                score = self._lexicon_sentiment(text or "")
                results.append(self._score_to_result(score))
        return results

    @staticmethod
    def _score_to_result(score: float) -> SentimentResult:
        bounded = max(0.0, min(1.0, score))
        if bounded > 0.6:
            label = "positive"
        elif bounded < 0.4:
            label = "negative"
        else:
            label = "neutral"
        return SentimentResult(score=bounded, label=label)

    @staticmethod
    def _lexicon_sentiment(text: str) -> float:
        if not text:
            return 0.5
        positive_hits = sum(text.count(term) for term in _POSITIVE_LEXICON)
        negative_hits = sum(text.count(term) for term in _NEGATIVE_LEXICON)
        if positive_hits == negative_hits == 0:
            return 0.5
        score = (positive_hits + 1) / (positive_hits + negative_hits + 2)
        return score


@lru_cache(maxsize=4)
def get_sentiment_analyzer(backend: str = "snownlp", model_name: Optional[str] = None, device: Optional[str] = None) -> SentimentAnalyzer:
    """Cached factory returning a configured :class:`SentimentAnalyzer`."""

    return SentimentAnalyzer(backend=backend, model_name=model_name, device=device)
