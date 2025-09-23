"""Hybrid classification pipeline combining keyword rules with ML models."""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, MutableMapping, Optional, Sequence

try:  # pragma: no-cover - optional dependency
    import joblib  # type: ignore
except Exception:  # pragma: no-cover - joblib may not be installed
    joblib = None  # type: ignore

_LOGGER = logging.getLogger(__name__)


@dataclass
class ClassificationResult:
    """Container holding the outcome of the hybrid classifier."""

    label: Optional[str]
    rule_label: Optional[str]
    model_label: Optional[str]
    rule_score: float
    model_score: float
    scores: MutableMapping[str, float]

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "rule_label": self.rule_label,
            "model_label": self.model_label,
            "rule_score": self.rule_score,
            "model_score": self.model_score,
            "scores": dict(self.scores),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)


class HybridClassifier:
    """Combine keyword heuristics with a statistical/ML classifier."""

    def __init__(
        self,
        keyword_rules: Mapping[str, Sequence[str]],
        *,
        model_path: str | Path | None = None,
        model_loader: Optional[Callable[[], Any]] = None,
        label_aliases: Optional[Mapping[str, str]] = None,
    ) -> None:
        self.keyword_rules = {
            label: tuple(patterns) for label, patterns in keyword_rules.items()
        }
        self.model_path = Path(model_path) if model_path else None
        self._model_loader = model_loader
        self.label_aliases = {k: v for k, v in (label_aliases or {}).items()}
        self._compiled_rules = self._compile_rules(self.keyword_rules)
        self._model: Any | None = None

    @staticmethod
    def _compile_rules(rules: Mapping[str, Sequence[str]]) -> Mapping[str, Sequence[re.Pattern[str]]]:
        compiled: dict[str, tuple[re.Pattern[str], ...]] = {}
        for label, patterns in rules.items():
            compiled[label] = tuple(
                re.compile(pattern, re.IGNORECASE | re.MULTILINE) for pattern in patterns
            )
        return compiled

    def _load_model(self) -> Any | None:
        if self._model is not None:
            return self._model
        if self._model_loader is not None:
            self._model = self._model_loader()
            return self._model
        if self.model_path and joblib is not None:  # pragma: no-cover - optional
            try:
                self._model = joblib.load(self.model_path)
            except Exception as exc:  # pragma: no-cover
                _LOGGER.warning("Failed to load classifier model from %s: %s", self.model_path, exc)
        elif self.model_path:
            _LOGGER.warning("joblib is required to load model from %s", self.model_path)
        return self._model

    def predict(self, texts: Sequence[str]) -> list[ClassificationResult]:
        """Predict labels for *texts* returning :class:`ClassificationResult`."""

        model = self._load_model()
        model_probabilities: Sequence[Mapping[str, float]] | None = None
        model_labels: Sequence[str | None] | None = None
        if model is not None:
            try:
                if hasattr(model, "predict_proba"):
                    proba = model.predict_proba(texts)  # type: ignore[attr-defined]
                    classes = list(getattr(model, "classes_", []))
                    model_probabilities = [
                        {str(classes[i]): float(row[i]) for i in range(len(classes))}
                        for row in proba
                    ]
                    model_labels = [str(classes[int(row.argmax())]) for row in proba]
                elif hasattr(model, "__call__"):
                    outputs = model(texts)  # transformers pipeline style
                    model_probabilities = []
                    model_labels = []
                    for output in outputs:
                        if isinstance(output, Mapping):
                            label = str(output.get("label")) if output.get("label") is not None else None
                            score = float(output.get("score", 0.0))
                            model_probabilities.append({label or "unknown": score})
                            model_labels.append(label)
                        else:
                            model_probabilities.append({})
                            model_labels.append(None)
                else:
                    preds = model.predict(texts)
                    model_probabilities = [{str(pred): 1.0} for pred in preds]
                    model_labels = [str(pred) for pred in preds]
            except Exception as exc:  # pragma: no-cover
                _LOGGER.warning("Model inference failed: %s", exc)
                model = None
        results: list[ClassificationResult] = []
        for idx, text in enumerate(texts):
            scores: dict[str, float] = {}
            rule_label = None
            rule_score = 0.0
            text_to_match = text or ""
            for label, patterns in self._compiled_rules.items():
                score = 0.0
                for pattern in patterns:
                    matches = list(pattern.finditer(text_to_match))
                    if matches:
                        score += sum(len(m.group(0)) for m in matches)
                if score > 0:
                    scores[label] = score
                    if score > rule_score:
                        rule_label = label
                        rule_score = score
            model_label = None
            model_score = 0.0
            if model is not None and model_probabilities is not None and model_labels is not None:
                probs = model_probabilities[idx]
                scores.update({label: scores.get(label, 0.0) + float(prob) for label, prob in probs.items()})
                model_label = model_labels[idx]
                model_score = max(probs.values(), default=0.0)
            combined_label = self._resolve_label(rule_label, model_label, scores)
            results.append(
                ClassificationResult(
                    label=combined_label,
                    rule_label=rule_label,
                    model_label=model_label,
                    rule_score=rule_score,
                    model_score=model_score,
                    scores=scores,
                )
            )
        return results

    def _resolve_label(
        self,
        rule_label: Optional[str],
        model_label: Optional[str],
        scores: Mapping[str, float],
    ) -> Optional[str]:
        """Resolve the final label based on rule and model evidence."""

        candidate = rule_label or model_label
        if model_label and model_label != rule_label:
            rule_score = scores.get(rule_label or "", 0.0)
            model_score = scores.get(model_label, 0.0)
            if model_score >= rule_score:
                candidate = model_label
        if candidate is None:
            return None
        return self.label_aliases.get(candidate, candidate)


def default_classifier() -> HybridClassifier:
    """Create a :class:`HybridClassifier` with sensible default rules."""

    keyword_rules = {
        "finance": (r"融资", r"增发", r"回购"),
        "governance": (r"股东", r"董事", r"监事"),
        "risk": (r"风险", r"诉讼", r"违规"),
    }
    return HybridClassifier(keyword_rules)
