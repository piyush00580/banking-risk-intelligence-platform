"""Read-only credit workspace helpers: model metadata summary and portfolio shaping.

Nothing here scores applicants or changes model semantics. The model summary is
read from the existing metadata JSON; tier boundaries restate the Phase 7 engine
rules (Tier 1 < 0.15 <= Tier 2 < threshold <= Tier 3), which a regression test
checks against ``score_credit_risk``.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

try:
    from ..risk_intelligence_engine import CREDIT_CATEGORICAL_FEATURES, CREDIT_NUMERIC_FEATURES
except ImportError:
    from risk_intelligence_engine import CREDIT_CATEGORICAL_FEATURES, CREDIT_NUMERIC_FEATURES

from .validators import CREDIT_FIELDS

# Upper bound of Tier 1, as hard-coded in risk_intelligence_engine.score_credit_risk.
CREDIT_TIER_1_UPPER_BOUND = 0.15

# Categories learned by the fitted OneHotEncoder in models/credit_risk_xgb.joblib.
# The encoder ignores unknown values, so the workspace offers only these exact values.
CREDIT_CATEGORY_OPTIONS: dict[str, tuple[str, ...]] = {
    "person_home_ownership": ("MORTGAGE", "OTHER", "OWN", "RENT"),
    "loan_intent": ("DEBTCONSOLIDATION", "EDUCATION", "HOMEIMPROVEMENT", "MEDICAL", "PERSONAL", "VENTURE"),
    "loan_grade": ("A", "B", "C", "D", "E", "F", "G"),
    "cb_person_default_on_file": ("N", "Y"),
}

POSTGRES_SOURCE = {
    "population": "postgresql_credit_loans",
    "label": "PostgreSQL credit portfolio",
    "description": (
        "Aggregated from the PostgreSQL customers and loans tables via Phase 9.1 views. "
        "Observed loan outcomes only; contains no model predictions and no customer-level records."
    ),
}

AGE_SEGMENT_ORDER = ("Under 25", "25-34", "35-44", "45-54", "55+", "Unknown")
INCOME_SEGMENT_ORDER = ("Under 25k", "25k-<50k", "50k-<100k", "100k+", "Unknown")


class ModelMetadataError(ValueError):
    """The credit metadata file is missing required fields."""


def risk_tier_definitions(threshold: float) -> list[dict[str, Any]]:
    """Tier boundaries matching the engine's categorisation for a given threshold."""
    low = CREDIT_TIER_1_UPPER_BOUND
    return [
        {"name": "Tier 1 (Prime)", "lower_bound": 0.0, "upper_bound": low,
         "rule": f"risk_score < {low:g}"},
        {"name": "Tier 2 (Moderate)", "lower_bound": low, "upper_bound": threshold,
         "rule": f"{low:g} <= risk_score < {threshold:g}"},
        {"name": "Tier 3 (High Default Risk)", "lower_bound": threshold, "upper_bound": 1.0,
         "rule": f"risk_score >= {threshold:g}"},
    ]


def _metrics_key(threshold: float) -> str:
    return "selected_threshold_" + f"{threshold:.2f}".replace(".", "_")


def credit_model_summary(metadata_path: str | Path) -> dict[str, Any]:
    """Summarise the existing credit metadata without loading the model artifact."""
    path = Path(metadata_path)
    if not path.is_file():
        raise FileNotFoundError(f"Credit-risk metadata not found at {path}.")
    try:
        metadata = json.loads(path.read_text(encoding="utf-8"))
        thresholds = metadata["decision_thresholds"]
        threshold = float(thresholds["selected_optimal_threshold"])
        schema = metadata["feature_schema"]
        model_name = str(metadata["model_name"])
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise ModelMetadataError("Credit-risk metadata is malformed or incomplete.") from exc
    if not math.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
        raise ModelMetadataError("Credit-risk metadata threshold is outside [0, 1].")
    metrics = metadata.get("test_set_metrics", {})
    selected_metrics = metrics.get(_metrics_key(threshold)) if isinstance(metrics, dict) else None
    partitioning = metadata.get("dataset_partitioning") or {}
    return {
        "model_name": model_name,
        "model_version": metadata.get("model_version"),
        "decision_threshold": threshold,
        "default_threshold": thresholds.get("default_threshold"),
        "threshold_selection": thresholds.get("selection_criterion"),
        "risk_tiers": risk_tier_definitions(threshold),
        "input_schema": {
            "fields": list(CREDIT_FIELDS),
            "numerical_features": list(schema.get("numerical_features", CREDIT_NUMERIC_FEATURES)),
            "categorical_features": list(schema.get("categorical_features", CREDIT_CATEGORICAL_FEATURES)),
            "categorical_options": {name: list(values) for name, values in CREDIT_CATEGORY_OPTIONS.items()},
        },
        "held_out_evaluation": {
            "population": "held_out_test",
            "label": "Original held-out test partition (model metadata)",
            "test_records": partitioning.get("test_records"),
            "train_records": partitioning.get("train_records"),
            "total_records": partitioning.get("total_records"),
            "metrics_at_selected_threshold": selected_metrics,
        },
    }


def _ordered(value: Any, order: tuple[str, ...]) -> tuple[int, str]:
    if value is None:
        return (len(order) + 1, "")
    return (order.index(value), value) if value in order else (len(order), str(value))


def sort_segments(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order segment rows by home ownership, then the view's natural age/income bands."""
    return sorted(rows, key=lambda row: (
        (row["home_ownership"] is None, row["home_ownership"] or ""),
        _ordered(row["age_segment"], AGE_SEGMENT_ORDER),
        _ordered(row["income_segment"], INCOME_SEGMENT_ORDER),
    ))
