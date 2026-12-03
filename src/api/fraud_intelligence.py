"""Read-only fraud workspace helpers: model metadata summary for the Fraud Intelligence page.

Nothing here scores transactions or changes model semantics. The summary is read
from models/fraud_detection_metadata.json without loading the model artifact. Band
boundaries restate the rules hard-coded in fraud_inference.predict_fraud
(low < 0.10 <= moderate < threshold <= high < 0.75 <= very_high); a regression test
checks them against that function at every boundary.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from .validators import FRAUD_FIELDS

# Fixed band edges in fraud_inference.predict_fraud; the middle edge is the decision threshold.
FRAUD_LOW_UPPER_BOUND = 0.10
FRAUD_VERY_HIGH_LOWER_BOUND = 0.75

FIELD_GUIDANCE = {
    "Time": "Seconds elapsed since the first transaction in the source recording (not a clock time). Must be >= 0.",
    "Amount": "Transaction amount in the benchmark's source units (documented as EUR). Must be >= 0.",
    "V1-V28": "Anonymized PCA components supplied by the dataset publisher. They have no documented business meaning.",
}


class FraudMetadataError(ValueError):
    """The fraud metadata file is missing required fields or disagrees with the API contract."""


def fraud_band_definitions(threshold: float) -> list[dict[str, Any]]:
    """Score bands matching fraud_inference.predict_fraud for a given threshold."""
    low, high = FRAUD_LOW_UPPER_BOUND, FRAUD_VERY_HIGH_LOWER_BOUND
    return [
        {"key": "low", "label": "Low", "lower_bound": 0.0, "upper_bound": low, "rule": f"score < {low:.2f}"},
        {"key": "moderate", "label": "Moderate", "lower_bound": low, "upper_bound": threshold,
         "rule": f"{low:.2f} <= score < {threshold:.2f}"},
        {"key": "high", "label": "High", "lower_bound": threshold, "upper_bound": high,
         "rule": f"{threshold:.2f} <= score < {high:.2f}"},
        {"key": "very_high", "label": "Very High", "lower_bound": high, "upper_bound": 1.0,
         "rule": f"score >= {high:.2f}"},
    ]


def fraud_model_summary(metadata_path: str | Path) -> dict[str, Any]:
    """Summarise the packaged fraud model metadata without loading the artifact."""
    path = Path(metadata_path)
    if not path.is_file():
        raise FileNotFoundError(f"Fraud model metadata not found at {path}.")
    try:
        metadata = json.loads(path.read_text(encoding="utf-8"))
        threshold = float(metadata["decision_threshold"])
        model_name = str(metadata["model_name"])
        raw_features = list(metadata["feature_engineering"]["raw_feature_names_in_order"])
        engineered = list(metadata["feature_engineering"].get("features_added", []))
        dataset = metadata.get("dataset") or {}
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise FraudMetadataError("Fraud model metadata is malformed or incomplete.") from exc
    if not math.isfinite(threshold) or not FRAUD_LOW_UPPER_BOUND < threshold < FRAUD_VERY_HIGH_LOWER_BOUND:
        raise FraudMetadataError("Fraud metadata threshold is outside the band structure.")
    if tuple(raw_features) != FRAUD_FIELDS:
        raise FraudMetadataError("Fraud metadata raw feature order differs from the scoring API contract.")
    categories = metadata.get("risk_categories") or {}
    return {
        "model_name": model_name,
        "model_version": metadata.get("model_version"),
        "algorithm": metadata.get("algorithm"),
        "decision_threshold": threshold,
        "risk_bands": fraud_band_definitions(threshold),
        "risk_band_note": categories.get("note"),
        "input_schema": {
            "fields": list(FRAUD_FIELDS),
            "engineered_features": engineered,
            "guidance": FIELD_GUIDANCE,
        },
        "dataset": {
            "population": "fraud_benchmark",
            "test_rows": dataset.get("test_rows"),
            "test_fraud_rows": dataset.get("test_fraud_rows"),
            "partitioning": dataset.get("partitioning"),
        },
        "limitations": list(metadata.get("limitations") or []),
    }
