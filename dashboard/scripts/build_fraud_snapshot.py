"""Build the aggregated held-out fraud snapshot for the Fraud Intelligence workspace.

Inputs (all existing artifacts; nothing is retrained, re-tuned or re-thresholded):
  * data/processed/powerbi/fraud_test_scored.csv       Phase 9.1 held-out test export
  * data/processed/powerbi/fraud_dataset_metadata.json Phase 9.1 export metadata and KPIs
  * models/fraud_detection_metadata.json                packaged model metadata
  * models/fraud_detection_xgb.joblib                   packaged model (explainability only)
  * notebooks/fraud_model_explainability.ipynb          Phase 6.6 recorded SHAP ranking (reference)

Output: dashboard/public/data/fraud_heldout.json containing aggregates only - no
dataset_row_id values and no individual transactions.

Integrity checks (any failure aborts without writing):
  * threshold is 0.35 in the model metadata, export metadata and every exported row;
  * row and fraud counts match both metadata files; every row is held_out_test;
  * exported predicted_class equals (fraud_probability >= 0.35);
  * exported risk_category follows the established bands (0.10 / 0.35 / 0.75);
  * confusion counts, precision, recall, F1, PR-AUC and ROC-AUC recomputed from the
    export match the Phase 9.1 KPIs;
  * the plotted ROC and precision-recall points reproduce those AUC values;
  * the packaged model reproduces the exported probabilities, and SHAP contributions
    sum to the model margin (additivity).

Run from dashboard/:  python scripts/build_fraud_snapshot.py
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

ROOT = Path(__file__).resolve().parents[2]
SCORED_CSV = ROOT / "data" / "processed" / "powerbi" / "fraud_test_scored.csv"
EXPORT_METADATA = ROOT / "data" / "processed" / "powerbi" / "fraud_dataset_metadata.json"
MODEL_METADATA = ROOT / "models" / "fraud_detection_metadata.json"
ARTIFACT = ROOT / "models" / "fraud_detection_xgb.joblib"
NOTEBOOK = ROOT / "notebooks" / "fraud_model_explainability.ipynb"
OUTPUT = ROOT / "dashboard" / "public" / "data" / "fraud_heldout.json"

EXPECTED_THRESHOLD = 0.35
LOW_UPPER = 0.10          # hard-coded in fraud_inference.predict_fraud
VERY_HIGH_LOWER = 0.75    # hard-coded in fraud_inference.predict_fraud
RAW_FEATURES = ("Time", *(f"V{i}" for i in range(1, 29)), "Amount")
SCORE_BIN_EDGES = (0.0, 0.001, 0.01, 0.05, 0.10, 0.20, 0.35, 0.50, 0.75, 0.90, 1.0)
AMOUNT_BIN_EDGES = (0.0, 1.0, 5.0, 10.0, 25.0, 50.0, 100.0, 250.0, 500.0, 1000.0, 2500.0)  # last bin open-ended
METRIC_TOLERANCE = 1e-9
ROC_PLOT_RESOLUTION = 0.002
TOP_FEATURES = 15
SIGNED_FEATURES = 10


class SnapshotIntegrityError(RuntimeError):
    """The export does not agree with the saved model's threshold, bands or metrics."""


def band_definitions(threshold: float) -> list[dict[str, Any]]:
    return [
        {"key": "low", "label": "Low", "lower_bound": 0.0, "upper_bound": LOW_UPPER, "rule": f"score < {LOW_UPPER:.2f}"},
        {"key": "moderate", "label": "Moderate", "lower_bound": LOW_UPPER, "upper_bound": threshold,
         "rule": f"{LOW_UPPER:.2f} <= score < {threshold:.2f}"},
        {"key": "high", "label": "High", "lower_bound": threshold, "upper_bound": VERY_HIGH_LOWER,
         "rule": f"{threshold:.2f} <= score < {VERY_HIGH_LOWER:.2f}"},
        {"key": "very_high", "label": "Very High", "lower_bound": VERY_HIGH_LOWER, "upper_bound": 1.0,
         "rule": f"score >= {VERY_HIGH_LOWER:.2f}"},
    ]


def expected_bands(scores: np.ndarray, threshold: float) -> np.ndarray:
    return np.select([scores < LOW_UPPER, scores < threshold, scores < VERY_HIGH_LOWER],
                     ["low", "moderate", "high"], default="very_high")


def _ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


def classification_metrics(actual: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, Any]:
    """Recompute the Phase 9.1 KPI set from labels and exported scores."""
    predicted = (scores >= threshold).astype(np.int64)
    tp = int(((actual == 1) & (predicted == 1)).sum())
    fp = int(((actual == 0) & (predicted == 1)).sum())
    fn = int(((actual == 1) & (predicted == 0)).sum())
    tn = int(((actual == 0) & (predicted == 0)).sum())
    precision = _ratio(tp, tp + fp) or 0.0
    recall = _ratio(tp, tp + fn) or 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "test_total_transactions": int(len(actual)),
        "test_actual_fraud_transactions": int(actual.sum()),
        "test_actual_legitimate_transactions": int(len(actual) - actual.sum()),
        "test_fraud_prevalence": float(actual.mean()),
        "test_true_positives": tp, "test_false_positives": fp,
        "test_true_negatives": tn, "test_false_negatives": fn,
        "test_precision": float(precision), "test_recall": float(recall), "test_f1_score": float(f1),
        "test_pr_auc_average_precision": float(average_precision_score(actual, scores)),
        "test_roc_auc": float(roc_auc_score(actual, scores)),
        "decision_threshold": float(threshold),
    }


def _compare_metrics(recomputed: dict[str, Any], declared: dict[str, Any]) -> None:
    for key, value in recomputed.items():
        if key not in declared:
            raise SnapshotIntegrityError(f"Export KPI metadata is missing '{key}'.")
        expected = declared[key]
        if isinstance(value, int) and not isinstance(value, bool):
            if int(expected) != value:
                raise SnapshotIntegrityError(f"{key}: recomputed {value}, export metadata declares {expected}.")
        elif not math.isclose(float(expected), float(value), rel_tol=0.0, abs_tol=METRIC_TOLERANCE):
            raise SnapshotIntegrityError(f"{key}: recomputed {value!r}, export metadata declares {expected!r}.")


def roc_points(actual: np.ndarray, scores: np.ndarray) -> tuple[list[dict[str, float]], float]:
    """ROC vertices (collinear points dropped by scikit-learn) and their trapezoidal area."""
    fpr, tpr, _ = roc_curve(actual, scores, drop_intermediate=True)
    area = float(np.trapezoid(tpr, fpr))
    # The area is computed on the full curve. The plotted path keeps a vertex only when it moves
    # at least ROC_PLOT_RESOLUTION on either axis (sub-pixel at dashboard size), plus both endpoints.
    kept = [0]
    for i in range(1, len(fpr) - 1):
        j = kept[-1]
        if abs(fpr[i] - fpr[j]) >= ROC_PLOT_RESOLUTION or abs(tpr[i] - tpr[j]) >= ROC_PLOT_RESOLUTION:
            kept.append(i)
    kept.append(len(fpr) - 1)
    return [{"fpr": round(float(fpr[i]), 7), "tpr": round(float(tpr[i]), 7)} for i in kept], area


def precision_recall_points(actual: np.ndarray, scores: np.ndarray) -> tuple[list[dict[str, float]], float]:
    """One point per recall step: the operating points that average precision sums over."""
    precision, recall, _ = precision_recall_curve(actual, scores)
    # Arrays run from the lowest threshold (recall 1) to the end point (recall 0, precision 1).
    points: list[dict[str, float]] = []
    for i in range(len(recall) - 1):
        if recall[i] != recall[i + 1]:
            points.append({"recall": float(recall[i]), "precision": float(precision[i])})
    points.append({"recall": 0.0, "precision": 1.0})
    points.reverse()
    area = float(sum((b["recall"] - a["recall"]) * b["precision"] for a, b in zip(points, points[1:])))
    return points, area


def _summary(values: np.ndarray) -> dict[str, Any]:
    if len(values) == 0:
        return {"count": 0, "zero_amount": 0, "mean": None, "median": None, "p25": None, "p75": None,
                "p90": None, "p99": None, "min": None, "max": None}
    q = np.quantile(values, [0.25, 0.5, 0.75, 0.9, 0.99])
    return {
        "count": int(len(values)), "zero_amount": int((values == 0).sum()),
        "mean": float(values.mean()), "median": float(q[1]), "p25": float(q[0]), "p75": float(q[2]),
        "p90": float(q[3]), "p99": float(q[4]), "min": float(values.min()), "max": float(values.max()),
    }


def _class_bins(values: np.ndarray, actual: np.ndarray, edges: tuple[float, ...], open_ended: bool) -> list[dict[str, Any]]:
    fraud_total = int(actual.sum())
    legit_total = int(len(actual) - fraud_total)
    rows = []
    last = len(edges) - 1 if not open_ended else len(edges)
    for i in range(last):
        low = edges[i]
        high = edges[i + 1] if i + 1 < len(edges) else None
        if high is None:
            mask = values >= low
        elif not open_ended and i == last - 1:
            mask = (values >= low) & (values <= high)
        else:
            mask = (values >= low) & (values < high)
        fraud = int((mask & (actual == 1)).sum())
        legit = int((mask & (actual == 0)).sum())
        rows.append({
            "lower_bound": low, "upper_bound": high, "transactions": fraud + legit,
            "fraud": fraud, "legitimate": legit,
            "fraud_share_of_class": _ratio(fraud, fraud_total), "legitimate_share_of_class": _ratio(legit, legit_total),
        })
    if sum(row["transactions"] for row in rows) != len(values):
        raise SnapshotIntegrityError("Histogram bins do not cover every held-out transaction.")
    return rows


def validate_export(frame: pd.DataFrame, export_metadata: dict[str, Any], model_metadata: dict[str, Any]) -> float:
    threshold = float(model_metadata["decision_threshold"])
    if threshold != EXPECTED_THRESHOLD:
        raise SnapshotIntegrityError(f"Model threshold is {threshold}, expected {EXPECTED_THRESHOLD}.")
    export_threshold = float(export_metadata["model"]["decision_threshold"])
    if export_threshold != threshold:
        raise SnapshotIntegrityError(f"Export threshold {export_threshold} differs from model threshold {threshold}.")
    declared_raw = model_metadata["feature_engineering"]["raw_feature_names_in_order"]
    if tuple(declared_raw) != RAW_FEATURES:
        raise SnapshotIntegrityError("Model raw feature order differs from Time, V1-V28, Amount.")
    required = {*RAW_FEATURES, "Class", "fraud_probability", "predicted_class", "risk_category",
                "decision_threshold", "evaluation_partition"}
    missing = required - set(frame.columns)
    if missing:
        raise SnapshotIntegrityError(f"Export is missing columns: {sorted(missing)}")
    if frame[[*RAW_FEATURES, "fraud_probability"]].isna().any().any():
        raise SnapshotIntegrityError("Export contains missing feature or score values.")

    rows = len(frame)
    declared_rows = int(export_metadata["export"]["scored_row_count"])
    test_rows = int(model_metadata["dataset"]["test_rows"])
    if not rows == declared_rows == test_rows:
        raise SnapshotIntegrityError(f"Export has {rows} rows; export metadata {declared_rows}; model metadata {test_rows}.")
    partitions = set(frame["evaluation_partition"].unique())
    if partitions != {"held_out_test"}:
        raise SnapshotIntegrityError(f"Unexpected evaluation_partition values: {sorted(partitions)}")
    if not np.all(frame["decision_threshold"].to_numpy(dtype=float) == threshold):
        raise SnapshotIntegrityError("A row's decision_threshold differs from 0.35.")

    actual = frame["Class"].to_numpy()
    if not np.isin(actual, [0, 1]).all():
        raise SnapshotIntegrityError("Class must be 0 or 1.")
    if int(actual.sum()) != int(model_metadata["dataset"]["test_fraud_rows"]):
        raise SnapshotIntegrityError("Held-out fraud count differs from model metadata.")
    scores = frame["fraud_probability"].to_numpy(dtype=float)
    if not np.isfinite(scores).all() or ((scores < 0) | (scores > 1)).any():
        raise SnapshotIntegrityError("A fraud_probability is outside [0, 1].")
    if not np.array_equal(frame["predicted_class"].to_numpy(dtype=np.int64), (scores >= threshold).astype(np.int64)):
        raise SnapshotIntegrityError("An exported predicted_class disagrees with the 0.35 threshold.")
    if not np.array_equal(frame["risk_category"].astype(str).to_numpy(), expected_bands(scores, threshold)):
        raise SnapshotIntegrityError("An exported risk_category disagrees with the established bands.")
    return threshold


def explainability_summary(frame: pd.DataFrame, bundle: dict[str, Any], notebook_text: str | None = None) -> dict[str, Any]:
    """Global TreeSHAP summary of the packaged model over every held-out row (XGBoost pred_contribs)."""
    import xgboost

    raw = frame.loc[:, list(RAW_FEATURES)].astype(float)
    engineered = bundle["feature_engineer"].transform(raw)
    names = list(bundle["feature_names"])
    if list(engineered.columns) != names:
        raise SnapshotIntegrityError("Engineered features do not match the packaged model schema.")
    model = bundle["model"]
    probabilities = np.asarray(model.predict_proba(engineered), dtype=np.float64)[:, 1]
    exported = frame["fraud_probability"].to_numpy(dtype=float)
    max_score_difference = float(np.max(np.abs(probabilities - exported)))
    if not np.allclose(probabilities, exported, rtol=1e-8, atol=1e-12):
        raise SnapshotIntegrityError(f"Packaged model does not reproduce exported scores (max diff {max_score_difference}).")

    matrix = xgboost.DMatrix(engineered, feature_names=names)
    booster = model.get_booster()
    contributions = np.asarray(booster.predict(matrix, pred_contribs=True), dtype=np.float64)
    margin = np.asarray(booster.predict(matrix, output_margin=True), dtype=np.float64)
    if contributions.shape != (len(frame), len(names) + 1):
        raise SnapshotIntegrityError(f"Unexpected SHAP contribution shape {contributions.shape}.")
    additivity_error = float(np.max(np.abs(contributions.sum(axis=1) - margin)))
    if additivity_error > 1e-3:
        raise SnapshotIntegrityError(f"SHAP contributions do not sum to the model margin (max error {additivity_error}).")
    if not np.allclose(1.0 / (1.0 + np.exp(-margin)), probabilities, atol=1e-6):
        raise SnapshotIntegrityError("Model margin does not reproduce predict_proba.")

    shap_values = contributions[:, :-1]
    actual = frame["Class"].to_numpy()
    mean_abs = np.abs(shap_values).mean(axis=0)
    fraud_mean = shap_values[actual == 1].mean(axis=0)
    legit_mean = shap_values[actual == 0].mean(axis=0)
    gain = np.asarray(model.feature_importances_, dtype=np.float64)
    order = np.argsort(-mean_abs, kind="stable")
    gain_rank = {names[i]: rank + 1 for rank, i in enumerate(np.argsort(-gain, kind="stable"))}
    features = [{
        "feature": names[i], "rank": rank + 1, "engineered": names[i] not in RAW_FEATURES,
        "mean_abs_shap": float(mean_abs[i]),
        "mean_shap_fraud": float(fraud_mean[i]), "mean_shap_legitimate": float(legit_mean[i]),
        "xgboost_importance": float(gain[i]), "xgboost_importance_rank": gain_rank[names[i]],
    } for rank, i in enumerate(order)]

    reference = None
    if notebook_text:
        match = re.search(r"Top 10 features by mean absolute SHAP: ([A-Za-z0-9_, ]+)", notebook_text)
        if match:
            reference = [item.strip() for item in match.group(1).split(",") if item.strip()]
    top_five = [row["feature"] for row in features[:5]]
    return {
        "method": "XGBoost native TreeSHAP (Booster.predict(pred_contribs=True)) on the packaged model",
        "population": "held_out_test",
        "transactions": int(len(frame)),
        "fraud_transactions": int(actual.sum()),
        "output_scale": "model margin (log-odds); not percentage points of fraud probability",
        "base_value_margin": float(contributions[0, -1]),
        "features_total": len(names),
        "features": features[:TOP_FEATURES],
        "signed_features": [row["feature"] for row in features[:SIGNED_FEATURES]],
        "notebook_reference": {
            "source": "notebooks/fraud_model_explainability.ipynb (Phase 6.6)",
            "method": "shap.TreeExplainer on a fixed-seed sample of 1,000 held-out test rows",
            "top_features": reference,
        } if reference else None,
        "checks": {
            "packaged_model_reproduces_export_scores": True,
            "max_abs_score_difference": max_score_difference,
            "shap_additivity_max_error": additivity_error,
            # Informational: the notebook ranked a 1,000-row sample, so small rank shifts are expected.
            "top_5_matches_notebook": (top_five == reference[:5]) if reference else None,
        },
    }


def build_fraud_snapshot(
    frame: pd.DataFrame,
    export_metadata: dict[str, Any],
    model_metadata: dict[str, Any],
    explainability: dict[str, Any] | None = None,
) -> dict[str, Any]:
    threshold = validate_export(frame, export_metadata, model_metadata)
    actual = frame["Class"].to_numpy(dtype=np.int64)
    scores = frame["fraud_probability"].to_numpy(dtype=float)
    metrics = classification_metrics(actual, scores, threshold)
    _compare_metrics(metrics, export_metadata["export"]["kpi_metrics"])

    roc, roc_area = roc_points(actual, scores)
    pr, pr_area = precision_recall_points(actual, scores)
    if not math.isclose(roc_area, metrics["test_roc_auc"], abs_tol=1e-9):
        raise SnapshotIntegrityError(f"ROC points integrate to {roc_area}, not {metrics['test_roc_auc']}.")
    if not math.isclose(pr_area, metrics["test_pr_auc_average_precision"], abs_tol=1e-9):
        raise SnapshotIntegrityError(f"PR points sum to {pr_area}, not {metrics['test_pr_auc_average_precision']}.")

    categories = frame["risk_category"].astype(str).to_numpy()
    band_rows = []
    for band in band_definitions(threshold):
        mask = categories == band["key"]
        count = int(mask.sum())
        fraud = int(actual[mask].sum())
        band_rows.append({
            **band, "transactions": count, "share_of_transactions": count / len(frame),
            "observed_fraud": fraud, "observed_legitimate": count - fraud,
            "observed_fraud_rate": _ratio(fraud, count),
            "mean_score": float(scores[mask].mean()) if count else None,
        })
    if sum(row["transactions"] for row in band_rows) != len(frame):
        raise SnapshotIntegrityError("Risk bands do not cover every held-out transaction.")

    amounts = frame["Amount"].to_numpy(dtype=float)
    feature_reference = []
    for name in RAW_FEATURES:
        values = frame[name].to_numpy(dtype=float)
        p01, median, p99 = np.quantile(values, [0.01, 0.5, 0.99])
        feature_reference.append({"feature": name, "p01": float(p01), "median": float(median), "p99": float(p99)})

    dataset = model_metadata["dataset"]
    return {
        "source": "Phase 9.1 fraud_test_scored.csv export (held-out test partition)",
        "population": "held_out_test",
        "dataset": {
            "name": export_metadata.get("dataset_name"),
            "raw_rows": dataset.get("raw_rows"), "cleaned_rows": dataset.get("cleaned_rows"),
            "duplicate_rows_removed": dataset.get("duplicate_rows_removed"),
            "train_rows": dataset.get("train_rows"), "validation_rows": dataset.get("validation_rows"),
            "test_rows": dataset.get("test_rows"), "partitioning": dataset.get("partitioning"),
            "test_partition_used_for_fitting_or_threshold_selection": dataset.get("test_partition_used_for_fitting_or_threshold_selection"),
        },
        "model": {
            "name": model_metadata["model_name"], "version": model_metadata.get("model_version"),
            "algorithm": model_metadata.get("algorithm"), "decision_threshold": threshold,
            "threshold_selection": "Selected on the validation partition (F1 sweep); the test partition was not used.",
        },
        "transactions": int(len(frame)),
        "fraud_transactions": int(actual.sum()),
        "legitimate_transactions": int(len(frame) - actual.sum()),
        "metrics": {
            "precision": metrics["test_precision"], "recall": metrics["test_recall"], "f1_score": metrics["test_f1_score"],
            "pr_auc": metrics["test_pr_auc_average_precision"], "roc_auc": metrics["test_roc_auc"],
            "fraud_prevalence": metrics["test_fraud_prevalence"],
        },
        "confusion_matrix": {"TP": metrics["test_true_positives"], "FP": metrics["test_false_positives"],
                             "FN": metrics["test_false_negatives"], "TN": metrics["test_true_negatives"]},
        "curves": {
            "roc": roc, "precision_recall": pr,
            "roc_plot_resolution": ROC_PLOT_RESOLUTION,
            "operating_point": {
                "threshold": threshold,
                "fpr": metrics["test_false_positives"] / metrics["test_actual_legitimate_transactions"],
                "tpr": metrics["test_recall"], "precision": metrics["test_precision"], "recall": metrics["test_recall"],
            },
        },
        "risk_bands": band_rows,
        "score_distribution": _class_bins(scores, actual, SCORE_BIN_EDGES, open_ended=False),
        "amount_analysis": {
            "unit": "EUR (as documented for the source benchmark)",
            "by_class": {"fraud": _summary(amounts[actual == 1]), "legitimate": _summary(amounts[actual == 0]),
                         "all": _summary(amounts)},
            "bins": _class_bins(amounts, actual, AMOUNT_BIN_EDGES, open_ended=True),
        },
        "feature_reference": feature_reference,
        "explainability": explainability,
        "limitations": export_metadata.get("limitations", []),
        "checks": {
            "threshold_matches_metadata": True, "predicted_class_matches_threshold": True,
            "risk_category_matches_bands": True, "metrics_match_export_kpis": True,
            "curves_reproduce_auc": True,
            "explainability_reproduces_export_scores": bool(explainability),
        },
    }


def main() -> int:
    for path in (SCORED_CSV, EXPORT_METADATA, MODEL_METADATA, ARTIFACT):
        if not path.is_file():
            print(f"Missing input: {path}. Run the Phase 9.1 fraud export / model packaging first.", file=sys.stderr)
            return 1
    sys.path.insert(0, str(ROOT / "src"))
    from fraud_inference import load_fraud_model

    frame = pd.read_csv(SCORED_CSV)
    export_metadata = json.loads(EXPORT_METADATA.read_text(encoding="utf-8"))
    model_metadata = json.loads(MODEL_METADATA.read_text(encoding="utf-8"))
    notebook_text = NOTEBOOK.read_text(encoding="utf-8") if NOTEBOOK.is_file() else None
    try:
        validate_export(frame, export_metadata, model_metadata)
        explainability = explainability_summary(frame, load_fraud_model(ARTIFACT), notebook_text)
        snapshot = build_fraud_snapshot(frame, export_metadata, model_metadata, explainability)
    except SnapshotIntegrityError as exc:
        print(f"Snapshot not written: {exc}", file=sys.stderr)
        return 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(snapshot, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)} ({snapshot['transactions']:,} held-out transactions; "
          f"{snapshot['fraud_transactions']} fraud; ROC points {len(snapshot['curves']['roc'])}, "
          f"PR points {len(snapshot['curves']['precision_recall'])})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
