"""Phase 9.7: independent reference values for the Power BI Fraud Intelligence Dashboard.

Reads the existing Phase 9.1 fraud export (data/processed/powerbi/fraud_test_scored.csv), its
KPI summary and metadata, and the saved fraud model metadata. It applies the same report bands
as the Power Query files in docs/powerbi/fraud/power_query/ and computes the value every DAX
measure in docs/powerbi/fraud/dax/fraud_measures.dax should return. The output is
aggregate-only JSON, so Power BI cards and tables can be checked against it by hand or with
the DAX validation queries in that file.

The script never re-scores, re-categorises or re-thresholds anything. It verifies that:
  * the export has the documented 37 columns, including exactly 30 raw features
    (Time, V1-V28, Amount), unique generated row IDs and no missing or infinite values;
  * row and fraud counts equal the export metadata and the saved model metadata;
  * every predicted_class = (probability >= 0.35) and every risk_category follows the
    established boundaries (0.10 / 0.35 / 0.75);
  * every row is in the held_out_test partition and carries the 0.35 threshold;
  * the confusion matrix, precision, recall, F1, PR-AUC and ROC-AUC recomputed from the
    scored rows equal fraud_kpi_summary.csv and the metadata's kpi_metrics.
Any failed check aborts without writing output.

Run from the repository root:  python src/build_powerbi_fraud_reference.py
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
EXPORT_DIR = ROOT / "data" / "processed" / "powerbi"
SCORED_CSV = EXPORT_DIR / "fraud_test_scored.csv"
KPI_CSV = EXPORT_DIR / "fraud_kpi_summary.csv"
EXPORT_METADATA = EXPORT_DIR / "fraud_dataset_metadata.json"
MODEL_METADATA = ROOT / "models" / "fraud_detection_metadata.json"
OUTPUT = ROOT / "docs" / "powerbi" / "fraud" / "validation" / "expected_measure_values.json"

EXPECTED_THRESHOLD = 0.35
HELD_OUT = "held_out_test"
KPI_TOLERANCE = 1e-9  # the KPI CSV stores 10 significant digits

RAW_FEATURES = ["Time", *[f"V{i}" for i in range(1, 29)], "Amount"]
EXPORT_COLUMNS = ["dataset_row_id", *RAW_FEATURES, "Class", "fraud_probability", "predicted_class",
                  "risk_category", "decision_threshold", "evaluation_partition"]
KPI_COLUMNS = [
    "test_total_transactions", "test_actual_fraud_transactions", "test_actual_legitimate_transactions",
    "test_fraud_prevalence", "test_true_positives", "test_false_positives", "test_true_negatives",
    "test_false_negatives", "test_precision", "test_recall", "test_f1_score",
    "test_pr_auc_average_precision", "test_roc_auc", "decision_threshold",
]

# Established fraud risk categories (src/fraud_inference.py). Each is [lower, upper).
RISK_CATEGORIES: list[dict[str, Any]] = [
    {"key": "low", "label": "Low", "lower": 0.0, "upper": 0.10, "rule": "probability < 0.10"},
    {"key": "moderate", "label": "Moderate", "lower": 0.10, "upper": 0.35, "rule": "0.10 <= probability < 0.35"},
    {"key": "high", "label": "High", "lower": 0.35, "upper": 0.75, "rule": "0.35 <= probability < 0.75"},
    {"key": "very_high", "label": "Very High", "lower": 0.75, "upper": 1.0, "rule": "probability >= 0.75"},
]
CATEGORY_KEYS = [c["key"] for c in RISK_CATEGORIES]
CATEGORY_LABELS = {c["key"]: c["label"] for c in RISK_CATEGORIES}

# Report bands. A value's band index is the number of edges <= value, so each band is
# [previous edge, next edge). The Power Query file 01_Report_Band_Definitions.pq declares the
# same edges and labels (tests compare them). The edges are the Phase 9.4 fraud workspace bins.
# Probability edges include 0.10, 0.35 and 0.75, so every band lies inside one risk category.
BANDS: dict[str, dict[str, Any]] = {
    "probability_band": {
        "column": "fraud_probability",
        "edges": [0.001, 0.01, 0.05, 0.10, 0.20, 0.35, 0.50, 0.75, 0.90],
        "labels": ["0.000-<0.001", "0.001-<0.01", "0.01-<0.05", "0.05-<0.10", "0.10-<0.20",
                   "0.20-<0.35", "0.35-<0.50", "0.50-<0.75", "0.75-<0.90", "0.90-1.00"],
    },
    "amount_band": {
        "column": "Amount",
        "edges": [1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500],
        "labels": ["Under 1", "1-<5", "5-<10", "10-<25", "25-<50", "50-<100", "100-<250",
                   "250-<500", "500-<1,000", "1,000-<2,500", "2,500+"],
    },
}
OUTCOME_LABELS = {0: "Legitimate", 1: "Fraud"}
PREDICTION_LABELS = {0: "Not flagged", 1: "Flagged as fraud"}


class ReferenceIntegrityError(RuntimeError):
    """The export disagrees with its KPI summary, its metadata or the established model rules."""


# ----------------------------------------------------------------------------- rules
def band_label(value: float, edges: Sequence[float], labels: Sequence[str]) -> str:
    """Band of a recorded value. Missing values are rejected: the fraud export has none."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        raise ReferenceIntegrityError("Band inputs must not be missing.")
    return labels[sum(1 for edge in edges if edge <= value)]


def expected_risk_category(probability: float, threshold: float = EXPECTED_THRESHOLD) -> str:
    if probability < 0.10:
        return "low"
    if probability < threshold:
        return "moderate"
    return "high" if probability < 0.75 else "very_high"


def band_bounds(name: str) -> list[tuple[str, float, float | None]]:
    spec = BANDS[name]
    edges, labels = spec["edges"], spec["labels"]
    top = 1.0 if name == "probability_band" else None  # amount bands are open-ended
    return [(label, 0.0 if i == 0 else float(edges[i - 1]), float(edges[i]) if i < len(edges) else top)
            for i, label in enumerate(labels)]


def risk_category_of_band(label: str) -> str:
    """The single risk category a probability band belongs to (band edges include 0.10/0.35/0.75)."""
    lower = dict((b[0], b[1]) for b in band_bounds("probability_band"))[label]
    return expected_risk_category(lower)


def add_report_bands(frame: pd.DataFrame) -> pd.DataFrame:
    banded = frame.copy()
    for name, spec in BANDS.items():
        banded[name] = [band_label(v, spec["edges"], spec["labels"]) for v in banded[spec["column"]]]
    return banded


# ----------------------------------------------------------------------------- metrics
def _ratio(numerator: float, denominator: float) -> float | None:
    """DIVIDE semantics: None (blank) when the denominator is zero."""
    return None if denominator == 0 else numerator / denominator


def confusion_counts(actual: pd.Series, predicted: pd.Series) -> dict[str, int]:
    return {
        "TP": int(((actual == 1) & (predicted == 1)).sum()),
        "FP": int(((actual == 0) & (predicted == 1)).sum()),
        "TN": int(((actual == 0) & (predicted == 0)).sum()),
        "FN": int(((actual == 1) & (predicted == 0)).sum()),
    }


def classification_metrics(actual: pd.Series, predicted: pd.Series) -> dict[str, Any]:
    """Threshold metrics with explicit denominators; an undefined ratio is None, never 0."""
    c = confusion_counts(actual, predicted)
    precision = _ratio(c["TP"], c["TP"] + c["FP"])
    recall = _ratio(c["TP"], c["TP"] + c["FN"])
    f1 = None if precision is None or recall is None else _ratio(2 * precision * recall, precision + recall)
    return {
        "True Positives": c["TP"], "False Positives": c["FP"],
        "True Negatives": c["TN"], "False Negatives": c["FN"],
        "Precision": precision,                                    # TP / (TP + FP)
        "Recall": recall,                                          # TP / (TP + FN)
        "F1 Score": f1,                                            # 2PR / (P + R)
        "False Positive Rate": _ratio(c["FP"], c["FP"] + c["TN"]),  # FP / actual legitimate
        "False Negative Rate": _ratio(c["FN"], c["FN"] + c["TP"]),  # FN / actual fraud
        "Specificity": _ratio(c["TN"], c["TN"] + c["FP"]),          # TN / actual legitimate
    }


def ranking_metrics(actual: pd.Series, probability: pd.Series) -> dict[str, float | None]:
    """PR-AUC (average precision) and ROC-AUC; None when either class is absent."""
    if len(actual) == 0 or actual.nunique() < 2:
        return {"PR-AUC (Average Precision)": None, "ROC-AUC": None}
    return {"PR-AUC (Average Precision)": float(average_precision_score(actual, probability)),
            "ROC-AUC": float(roc_auc_score(actual, probability))}


def benchmark_overview(frame: pd.DataFrame) -> dict[str, Any]:
    total = int(len(frame))
    fraud = int((frame["Class"] == 1).sum())
    amounts = frame["Amount"]
    return {
        "Total Test Transactions": total,
        "Actual Fraud Transactions": fraud,
        "Legitimate Transactions": int((frame["Class"] == 0).sum()),
        "Fraud Prevalence": _ratio(fraud, total),                  # actual fraud / all test transactions
        "Predicted Fraud Transactions": int((frame["predicted_class"] == 1).sum()),
        "Predicted Legitimate Transactions": int((frame["predicted_class"] == 0).sum()),
        "Average Fraud Probability": None if total == 0 else float(frame["fraud_probability"].mean()),
        "Average Transaction Amount": None if total == 0 else float(amounts.mean()),
        "Median Transaction Amount": None if total == 0 else float(amounts.median()),
    }


# ----------------------------------------------------------------------------- validation
def read_kpi_summary(path: Path = KPI_CSV) -> dict[str, float]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 1:
        raise ReferenceIntegrityError(f"{path.name} must have exactly one row; found {len(rows)}.")
    if list(rows[0]) != KPI_COLUMNS:
        raise ReferenceIntegrityError(f"{path.name} columns changed: {list(rows[0])}")
    return {k: float(v) for k, v in rows[0].items()}


def validate_export(frame: pd.DataFrame, export_metadata: dict[str, Any], model_metadata: dict[str, Any],
                    kpi: dict[str, float]) -> float:
    """Schema, count, rule and threshold checks. Returns the verified threshold."""
    if list(frame.columns) != EXPORT_COLUMNS or list(export_metadata["export"]["columns"]) != EXPORT_COLUMNS:
        raise ReferenceIntegrityError("Export columns differ from the documented 37-column schema.")
    if model_metadata["feature_engineering"]["raw_feature_names_in_order"] != RAW_FEATURES:
        raise ReferenceIntegrityError("Model raw features differ from Time, V1-V28, Amount.")
    if frame.empty:
        raise ReferenceIntegrityError("The scored export is empty.")
    thresholds = {
        "model metadata": float(model_metadata["decision_threshold"]),
        "export metadata": float(export_metadata["model"]["decision_threshold"]),
        "KPI summary": float(kpi["decision_threshold"]),
    }
    if any(value != EXPECTED_THRESHOLD for value in thresholds.values()) or not (frame["decision_threshold"] == EXPECTED_THRESHOLD).all():
        raise ReferenceIntegrityError(f"Threshold is not the established {EXPECTED_THRESHOLD}: {thresholds}.")
    if frame.isna().any().any():
        raise ReferenceIntegrityError(f"Missing values in: {frame.columns[frame.isna().any()].tolist()}")
    if frame["dataset_row_id"].duplicated().any():
        raise ReferenceIntegrityError("dataset_row_id values are not unique.")
    numeric = frame[[*RAW_FEATURES, "fraud_probability"]].to_numpy(dtype=np.float64)
    if not np.isfinite(numeric).all():
        raise ReferenceIntegrityError("Raw features or fraud probabilities contain infinite values.")
    probability = frame["fraud_probability"]
    if ((probability < 0) | (probability > 1)).any():
        raise ReferenceIntegrityError("Fraud probabilities must lie within [0, 1].")
    for column in ("Class", "predicted_class"):
        if not set(frame[column].unique()) <= {0, 1}:
            raise ReferenceIntegrityError(f"{column} must be binary 0/1.")
    if ((probability >= EXPECTED_THRESHOLD).astype(int) != frame["predicted_class"]).any():
        raise ReferenceIntegrityError("predicted_class disagrees with the 0.35 threshold.")
    if (frame["risk_category"] != probability.map(expected_risk_category)).any():
        raise ReferenceIntegrityError("risk_category disagrees with the established category boundaries.")
    if set(frame["evaluation_partition"].unique()) != {HELD_OUT}:
        raise ReferenceIntegrityError("Every exported row must be in the held_out_test partition.")
    fraud = int(frame["Class"].sum())
    declared = {
        "rows": (len(frame), export_metadata["export"]["scored_row_count"], export_metadata["partitioning"]["test_rows"],
                 model_metadata["dataset"]["test_rows"], kpi["test_total_transactions"]),
        "fraud rows": (fraud, export_metadata["partitioning"]["test_fraud_rows"], model_metadata["dataset"]["test_fraud_rows"],
                       kpi["test_actual_fraud_transactions"]),
    }
    for name, values in declared.items():
        if len({int(v) for v in values}) != 1:
            raise ReferenceIntegrityError(f"Held-out {name} disagree across export, metadata and KPI summary: {values}.")
    if export_metadata["partitioning"]["test_partition_used_for_fit_or_threshold_selection"] is not False:
        raise ReferenceIntegrityError("Export metadata says the test partition was used for fitting or threshold selection.")
    return EXPECTED_THRESHOLD


def reconcile_kpis(frame: pd.DataFrame, kpi: dict[str, float], export_metadata: dict[str, Any]) -> dict[str, Any]:
    """Recompute every saved KPI from the scored rows and require agreement with both saved copies."""
    overview = benchmark_overview(frame)
    metrics = {**classification_metrics(frame["Class"], frame["predicted_class"]),
               **ranking_metrics(frame["Class"], frame["fraud_probability"])}
    pairs = {
        "test_total_transactions": overview["Total Test Transactions"],
        "test_actual_fraud_transactions": overview["Actual Fraud Transactions"],
        "test_actual_legitimate_transactions": overview["Legitimate Transactions"],
        "test_fraud_prevalence": overview["Fraud Prevalence"],
        "test_true_positives": metrics["True Positives"], "test_false_positives": metrics["False Positives"],
        "test_true_negatives": metrics["True Negatives"], "test_false_negatives": metrics["False Negatives"],
        "test_precision": metrics["Precision"], "test_recall": metrics["Recall"], "test_f1_score": metrics["F1 Score"],
        "test_pr_auc_average_precision": metrics["PR-AUC (Average Precision)"], "test_roc_auc": metrics["ROC-AUC"],
    }
    saved_json = export_metadata["export"]["kpi_metrics"]
    for key, value in pairs.items():
        for source, saved in (("fraud_kpi_summary.csv", kpi[key]), ("fraud_dataset_metadata.json", saved_json[key])):
            if value is None or abs(float(value) - float(saved)) > KPI_TOLERANCE:
                raise ReferenceIntegrityError(f"{key}: recomputed {value} differs from {source} {saved}.")
    return {"kpi_summary_matches_scored_rows": True, "metadata_kpis_match_scored_rows": True,
            "tolerance": KPI_TOLERANCE, "checked_kpis": list(pairs)}


# ----------------------------------------------------------------------------- breakdowns
def _group(frame: pd.DataFrame, column: str, keys: Sequence[Any]) -> list[tuple[Any, pd.DataFrame]]:
    return [(key, frame.loc[frame[column] == key]) for key in keys]


def risk_category_rows(frame: pd.DataFrame) -> list[dict[str, Any]]:
    total, fraud_total = len(frame), int(frame["Class"].sum())
    rows = []
    for key, part in _group(frame, "risk_category", CATEGORY_KEYS):
        spec = next(c for c in RISK_CATEGORIES if c["key"] == key)
        n, fraud = int(len(part)), int(part["Class"].sum())
        rows.append({
            "key": key, "Risk Category": spec["label"], "rule": spec["rule"],
            "Transactions by Risk Category": n,
            "Share of Transactions by Risk Category": _ratio(n, total),
            "Actual Fraud by Risk Category": fraud,
            "Actual Fraud Rate by Risk Category": _ratio(fraud, n),
            "Share of Actual Fraud by Risk Category": _ratio(fraud, fraud_total),
            "Average Fraud Score by Risk Category": None if n == 0 else float(part["fraud_probability"].mean()),
            "Predicted Fraud": int(part["predicted_class"].sum()),
        })
    if sum(r["Transactions by Risk Category"] for r in rows) != total:
        raise ReferenceIntegrityError("Risk categories do not cover every transaction.")
    return rows


def probability_band_rows(frame: pd.DataFrame) -> list[dict[str, Any]]:
    fraud_total, legit_total = int(frame["Class"].sum()), int((frame["Class"] == 0).sum())
    rows = []
    for label, lower, upper in band_bounds("probability_band"):
        part = frame.loc[frame["probability_band"] == label]
        categories = set(part["risk_category"])
        if categories and categories != {risk_category_of_band(label)}:
            raise ReferenceIntegrityError(f"Probability band {label} spans risk categories {sorted(categories)}.")
        n, fraud = int(len(part)), int(part["Class"].sum())
        rows.append({
            "key": label, "lower_bound": lower, "upper_bound": upper,
            "risk_category": CATEGORY_LABELS[risk_category_of_band(label)],
            "Transactions by Probability Band": n,
            "Actual Fraud Transactions by Probability Band": fraud,
            "Predicted Fraud Transactions by Probability Band": int(part["predicted_class"].sum()),
            "Actual Fraud Rate by Probability Band": _ratio(fraud, n),
            "Legitimate Transactions": n - fraud,
            "Share of Actual Class (Fraud)": _ratio(fraud, fraud_total),
            "Share of Actual Class (Legitimate)": _ratio(n - fraud, legit_total),
        })
    if sum(r["Transactions by Probability Band"] for r in rows) != len(frame):
        raise ReferenceIntegrityError("Probability bands do not cover every transaction.")
    return rows


def actual_vs_predicted(frame: pd.DataFrame) -> list[dict[str, Any]]:
    rows = []
    for actual in (0, 1):
        actual_part = frame.loc[frame["Class"] == actual]
        for predicted in (0, 1):
            n = int((actual_part["predicted_class"] == predicted).sum())
            rows.append({"Actual Outcome": OUTCOME_LABELS[actual], "Predicted Outcome": PREDICTION_LABELS[predicted],
                         "Transactions by Actual Outcome": n,
                         "Share of Actual Outcome": _ratio(n, len(actual_part))})
    return rows


def amount_analysis(frame: pd.DataFrame) -> dict[str, Any]:
    def summary(part: pd.DataFrame) -> dict[str, Any]:
        amount = part["Amount"]
        empty = part.empty
        return {"Transactions": int(len(part)),
                "Average Transaction Amount": None if empty else float(amount.mean()),
                "Median Transaction Amount": None if empty else float(amount.median()),
                "Total Transaction Amount": float(amount.sum()),
                "Minimum": None if empty else float(amount.min()),
                "Maximum": None if empty else float(amount.max()),
                "Zero-amount transactions": int((amount == 0).sum())}
    bands = []
    for label, lower, upper in band_bounds("amount_band"):
        part = frame.loc[frame["amount_band"] == label]
        n, fraud = int(len(part)), int(part["Class"].sum())
        bands.append({"key": label, "lower_bound": lower, "upper_bound": upper,
                      "Transactions by Amount Band": n, "Actual Fraud by Amount Band": fraud,
                      "Actual Fraud Rate by Amount Band": _ratio(fraud, n)})
    if sum(b["Transactions by Amount Band"] for b in bands) != len(frame):
        raise ReferenceIntegrityError("Amount bands do not cover every transaction.")
    return {"unit": "source amount units (the export has no currency field)",
            "all_transactions": summary(frame),
            "by_actual_outcome": {OUTCOME_LABELS[k]: summary(frame.loc[frame["Class"] == k]) for k in (0, 1)},
            "amount_bands": bands}


# Simulated report filters for DAX validation query 3. Each is a mask over the banded export. The
# control count (rows under the filter) must change, while every fixed benchmark measure must stay
# equal to its unfiltered value. Names match the "Scenario" strings in fraud_measures.dax.
FILTER_SCENARIOS: dict[str, Callable[[pd.DataFrame], pd.Series]] = {
    "No filters": lambda d: pd.Series(True, index=d.index),
    "Actual outcome Fraud": lambda d: d["Class"] == 1,
    "Predicted outcome Flagged as fraud": lambda d: d["predicted_class"] == 1,
    "Risk category Very High": lambda d: d["risk_category"] == "very_high",
    "Probability band 0.000-<0.001": lambda d: d["probability_band"] == "0.000-<0.001",
    "Amount band 2,500+": lambda d: d["amount_band"] == "2,500+",
    "Transaction amount under 1 (fact column)": lambda d: d["Amount"] < 1,
    "Fraud + Not flagged + Low + amount band 1-<5": lambda d: (d["Class"] == 1) & (d["predicted_class"] == 0)
        & (d["risk_category"] == "low") & (d["amount_band"] == "1-<5"),
}
FIXED_COLUMNS = ("Total Test Transactions", "Actual Fraud Transactions", "Low Risk Transactions",
                 "True Positives", "False Positives", "True Negatives", "False Negatives",
                 "Precision", "Recall", "F1 Score", "Specificity", "Average Transaction Amount")


def filter_isolation_scenarios(banded: pd.DataFrame, fixed: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for name, mask in FILTER_SCENARIOS.items():
        selected = banded.loc[mask(banded)]
        if name != "No filters" and len(selected) == len(banded):
            raise ReferenceIntegrityError(f"Scenario '{name}' does not filter anything.")
        rows.append({"Scenario": name, "Rows under filter (control, must change)": int(len(selected)),
                     **{key: fixed[key] for key in FIXED_COLUMNS}})
    return rows


# ----------------------------------------------------------------------------- assembly
def build_reference(frame: pd.DataFrame, export_metadata: dict[str, Any], model_metadata: dict[str, Any],
                    kpi: dict[str, float]) -> dict[str, Any]:
    threshold = validate_export(frame, export_metadata, model_metadata, kpi)
    verification = reconcile_kpis(frame, kpi, export_metadata)
    data = add_report_bands(frame)
    overview = benchmark_overview(data)
    classification = {**classification_metrics(data["Class"], data["predicted_class"]),
                      **ranking_metrics(data["Class"], data["fraud_probability"]),
                      "Decision Threshold": threshold}
    categories = risk_category_rows(data)
    category_counts = {f"{c['Risk Category']} Risk Transactions": c["Transactions by Risk Category"] for c in categories}
    fixed = {**overview, **classification, **category_counts}
    partitioning = export_metadata["partitioning"]
    return {
        "_about": ("Expected values for docs/powerbi/fraud/dax/fraud_measures.dax, computed independently from the "
                   "Phase 9.1 fraud export. Aggregates only; no row identifiers or transaction records."),
        "source": {
            "export": "data/processed/powerbi/fraud_test_scored.csv",
            "kpi_summary": "data/processed/powerbi/fraud_kpi_summary.csv",
            "export_metadata": "data/processed/powerbi/fraud_dataset_metadata.json",
            "model_metadata": "models/fraud_detection_metadata.json",
            "model_name": model_metadata["model_name"], "model_version": model_metadata["model_version"],
            "decision_threshold": threshold,
            "risk_category_rules": {c["label"]: c["rule"] for c in RISK_CATEGORIES},
        },
        "population": {
            "evaluation_partition": HELD_OUT,
            "test_rows": overview["Total Test Transactions"],
            "train_rows_not_in_report": int(partitioning["train_rows"]),
            "validation_rows_not_in_report": int(partitioning["validation_rows"]),
            "split": "stratified 64/16/20, random_state 42",
            "test_partition_used_for_fit_or_threshold_selection": False,
            "raw_feature_columns": len(RAW_FEATURES),
            "missing_values": 0,
        },
        "benchmark_overview": overview,
        "classification_performance": classification,
        "risk_segmentation": {"fixed_category_counts": category_counts, "by_risk_category": categories},
        "score_distribution": {"probability_bands": probability_band_rows(data)},
        "actual_vs_predicted": actual_vs_predicted(data),
        "amount_analysis": amount_analysis(data),
        "filter_isolation": filter_isolation_scenarios(data, fixed),
        "verification": verification,
    }


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(f"{float(value):.10g}")
    return value


def load_export(path: Path = SCORED_CSV) -> pd.DataFrame:
    # Empty fields are read as NaN (missing), never as zero; validate_export then rejects them.
    return pd.read_csv(path, keep_default_na=False, na_values=[""])


def main() -> int:
    for path in (SCORED_CSV, KPI_CSV, EXPORT_METADATA, MODEL_METADATA):
        if not path.is_file():
            print(f"Missing input: {path}. Run python src/export_powerbi_fraud_data.py first.", file=sys.stderr)
            return 1
    try:
        reference = build_reference(
            load_export(),
            json.loads(EXPORT_METADATA.read_text(encoding="utf-8")),
            json.loads(MODEL_METADATA.read_text(encoding="utf-8")),
            read_kpi_summary(),
        )
    except ReferenceIntegrityError as exc:
        print(f"Reference not written: {exc}", file=sys.stderr)
        return 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(_clean(reference), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    c = reference["classification_performance"]
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
    print(f"Held-out test transactions: {reference['benchmark_overview']['Total Test Transactions']:,}; "
          f"TP {c['True Positives']} FP {c['False Positives']} TN {c['True Negatives']:,} FN {c['False Negatives']} "
          "(KPI summary and metadata verified against the scored rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
