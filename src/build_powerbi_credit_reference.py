"""Phase 9.6: independent reference values for the Power BI Credit Risk Dashboard.

Reads the existing Phase 9.1 export (data/processed/powerbi/credit_scored.csv) and the
saved model metadata, applies the same report bands as the Power Query files in
docs/powerbi/credit_risk/power_query/, and computes the value every DAX measure in
docs/powerbi/credit_risk/dax/credit_measures.dax should return. The output is
aggregate-only JSON, so Power BI cards and tables can be checked against it by hand
or with the DAX query in that file.

The script never re-scores, re-tiers or re-thresholds anything. It verifies that:
  * the export's partition counts match both metadata files;
  * every risk_tier and predicted_class agrees with the saved rules (0.15 / 0.45);
  * held-out confusion counts, precision, recall, F1, ROC-AUC and PR-AUC recomputed
    from held_out_test rows only equal models/credit_risk_metadata.json.
Any failed check aborts without writing output.

Run from the repository root:  python src/build_powerbi_credit_reference.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
SCORED_CSV = ROOT / "data" / "processed" / "powerbi" / "credit_scored.csv"
EXPORT_METADATA = ROOT / "data" / "processed" / "powerbi" / "credit_dataset_metadata.json"
MODEL_METADATA = ROOT / "models" / "credit_risk_metadata.json"
OUTPUT = ROOT / "docs" / "powerbi" / "credit_risk" / "validation" / "expected_measure_values.json"

EXPECTED_THRESHOLD = 0.45
TIER_1_UPPER = 0.15
TIERS = ("Tier 1 (Prime)", "Tier 2 (Moderate)", "Tier 3 (High Default Risk)")
HELD_OUT, IN_SAMPLE = "held_out_test", "train_in_sample"
NOT_RECORDED = "Not recorded"
METRIC_TOLERANCE = 0.00005  # metadata stores four decimals

EXPORT_COLUMNS = [
    "credit_dataset_row_id", "person_age", "person_income", "person_home_ownership",
    "person_emp_length", "loan_intent", "loan_grade", "loan_amnt", "loan_int_rate",
    "loan_percent_income", "cb_person_default_on_file", "cb_person_cred_hist_length",
    "loan_status", "predicted_default_probability", "predicted_class", "risk_tier",
    "model_partition",
]
# Columns where the cleaned export legitimately contains missing values. They must stay
# missing (excluded from averages), never become zero.
NULLABLE_COLUMNS = ("person_emp_length", "loan_int_rate")

# Report bands. Each band is [edge_(i-1), edge_i); a value's band index is the number of
# edges <= value. The Power Query files declare the same edge lists (tests compare them).
BANDS: dict[str, dict[str, Any]] = {
    "income_band": {"column": "person_income", "edges": [25000, 50000, 100000],
                    "labels": ["Under 25k", "25k-<50k", "50k-<100k", "100k+"]},
    "age_band": {"column": "person_age", "edges": [25, 35, 45, 55],
                 "labels": ["Under 25", "25-34", "35-44", "45-54", "55+"]},
    "employment_band": {"column": "person_emp_length", "edges": [1, 3, 6, 10],
                        "labels": ["Under 1 year", "1-2 years", "3-5 years", "6-9 years", "10+ years"]},
    "loan_amount_band": {"column": "loan_amnt", "edges": [5000, 10000, 15000, 20000],
                         "labels": ["Under 5k", "5k-<10k", "10k-<15k", "15k-<20k", "20k+"]},
    "lti_band": {"column": "loan_percent_income", "edges": [0.10, 0.20, 0.30, 0.40],
                 "labels": ["Under 10%", "10%-<20%", "20%-<30%", "30%-<40%", "40%+"]},
    "interest_band": {"column": "loan_int_rate", "edges": [8, 11, 14, 17],
                      "labels": ["Under 8%", "8%-<11%", "11%-<14%", "14%-<17%", "17%+"]},
    # 0.05-wide score bands; 0.15 and 0.45 are edges, so each band lies inside exactly one tier.
    "score_band": {"column": "predicted_default_probability",
                   "edges": [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50,
                             0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95],
                   "labels": [f"{i * 5 / 100:.2f}-{(i + 1) * 5 / 100:.2f}" for i in range(20)]},
}

PURPOSE_LABELS = {
    "DEBTCONSOLIDATION": "Debt consolidation", "EDUCATION": "Education", "HOMEIMPROVEMENT": "Home improvement",
    "MEDICAL": "Medical", "PERSONAL": "Personal", "VENTURE": "Venture",
}
HOME_OWNERSHIP_LABELS = {"MORTGAGE": "Mortgage", "OTHER": "Other", "OWN": "Own", "RENT": "Rent"}
GRADES = ("A", "B", "C", "D", "E", "F", "G")


class ReferenceIntegrityError(RuntimeError):
    """The export disagrees with the saved model's partitions, rules or held-out metrics."""


def band_label(value: Any, edges: Sequence[float], labels: Sequence[str]) -> str:
    """Return the band label for value; missing values map to 'Not recorded', never to a band."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return NOT_RECORDED
    return labels[sum(1 for edge in edges if edge <= value)]


def expected_tier(probability: float, threshold: float = EXPECTED_THRESHOLD) -> str:
    if probability < TIER_1_UPPER:
        return TIERS[0]
    return TIERS[1] if probability < threshold else TIERS[2]


def tier_of_score_band(label: str) -> str:
    """The single tier a 0.05 score band belongs to (band edges align with tier edges)."""
    lower = float(label.split("-")[0])
    return expected_tier(lower)


def add_report_bands(frame: pd.DataFrame) -> pd.DataFrame:
    banded = frame.copy()
    for name, spec in BANDS.items():
        banded[name] = [band_label(v, spec["edges"], spec["labels"]) for v in banded[spec["column"]]]
    return banded


def _ratio(numerator: float, denominator: float) -> float | None:
    return None if denominator == 0 else numerator / denominator


def _mean(series: pd.Series) -> float | None:
    """Mean over recorded values only (DAX AVERAGE semantics); None when nothing is recorded."""
    recorded = series.dropna()
    return None if recorded.empty else float(recorded.mean())


def portfolio_measures(frame: pd.DataFrame) -> dict[str, Any]:
    """Values of the filter-responsive portfolio measures for the rows given."""
    total = int(len(frame))
    labelled = int(frame["loan_status"].notna().sum())
    defaults = int((frame["loan_status"] == 1).sum())
    recorded_rate = int(frame["loan_int_rate"].notna().sum())
    mean_rate = _mean(frame["loan_int_rate"])
    return {
        "Total Loans": total,
        "Total Loan Amount": float(frame["loan_amnt"].sum()),
        "Average Loan Amount": _mean(frame["loan_amnt"]),
        "Labelled Loans": labelled,
        "Defaulted Loans": defaults,
        "Non-defaulted Loans": int((frame["loan_status"] == 0).sum()),
        "Default Rate": _ratio(defaults, labelled),
        "Defaulted Loan Amount": float(frame.loc[frame["loan_status"] == 1, "loan_amnt"].sum()),
        "Average Interest Rate": None if mean_rate is None else mean_rate / 100,
        "Loans with Interest Rate": recorded_rate,
        "Interest Rate Coverage": _ratio(recorded_rate, total),
        "Average Annual Income": _mean(frame["person_income"]),
        "Median Annual Income": None if frame["person_income"].dropna().empty else float(frame["person_income"].median()),
        "Average Loan-to-Income Ratio": _mean(frame["loan_percent_income"]),
        "Average Predicted Default Probability": _mean(frame["predicted_default_probability"]),
    }


def breakdown(frame: pd.DataFrame, column: str, order: Sequence[str] | None = None) -> list[dict[str, Any]]:
    total = len(frame)
    amount = float(frame["loan_amnt"].sum())
    keys = list(order) if order is not None else sorted(frame[column].dropna().unique())
    rows = []
    for key in keys:
        part = frame.loc[frame[column] == key]
        if part.empty:
            continue
        values = portfolio_measures(part)
        rows.append({
            "key": key,
            "Total Loans": values["Total Loans"],
            "Share of Loans": _ratio(values["Total Loans"], total),
            "Total Loan Amount": values["Total Loan Amount"],
            "Share of Loan Amount": _ratio(values["Total Loan Amount"], amount),
            "Defaulted Loans": values["Defaulted Loans"],
            "Default Rate": values["Default Rate"],
            "Average Interest Rate": values["Average Interest Rate"],
            "Average Loan Amount": values["Average Loan Amount"],
        })
    if sum(r["Total Loans"] for r in rows) != total:
        raise ReferenceIntegrityError(f"Breakdown by {column} does not cover every row.")
    return rows


def _confusion(frame: pd.DataFrame) -> dict[str, int]:
    actual, predicted = frame["loan_status"], frame["predicted_class"]
    return {
        "TP": int(((actual == 1) & (predicted == 1)).sum()),
        "FP": int(((actual == 0) & (predicted == 1)).sum()),
        "FN": int(((actual == 1) & (predicted == 0)).sum()),
        "TN": int(((actual == 0) & (predicted == 0)).sum()),
    }


def held_out_measures(frame: pd.DataFrame) -> dict[str, Any]:
    """Model-performance values from held_out_test rows only. Raises if any other partition is passed."""
    if set(frame["model_partition"].unique()) != {HELD_OUT}:
        raise ReferenceIntegrityError("Held-out measures must be computed from held_out_test rows only.")
    c = _confusion(frame)
    precision = _ratio(c["TP"], c["TP"] + c["FP"])
    recall = _ratio(c["TP"], c["TP"] + c["FN"])
    f1 = None if not precision or not recall else 2 * precision * recall / (precision + recall)
    defaults = int(frame["loan_status"].sum())
    return {
        "HO Applicants": int(len(frame)),
        "HO Observed Defaults": defaults,
        "HO Observed Default Rate": defaults / len(frame),
        "HO Mean Predicted Default Probability": float(frame["predicted_default_probability"].mean()),
        "HO True Positives": c["TP"], "HO False Positives": c["FP"],
        "HO False Negatives": c["FN"], "HO True Negatives": c["TN"],
        "HO Precision": precision, "HO Recall": recall, "HO F1 Score": f1,
        "Recomputed ROC-AUC": float(roc_auc_score(frame["loan_status"], frame["predicted_default_probability"])),
        "Recomputed PR-AUC (Average Precision)": float(average_precision_score(frame["loan_status"], frame["predicted_default_probability"])),
    }


def validate_export(frame: pd.DataFrame, export_metadata: dict[str, Any], model_metadata: dict[str, Any]) -> float:
    """Schema, partition, rule and threshold checks. Returns the verified threshold."""
    missing = [c for c in EXPORT_COLUMNS if c not in frame.columns]
    if missing:
        raise ReferenceIntegrityError(f"Export is missing columns: {missing}")
    threshold = float(model_metadata["decision_thresholds"]["selected_optimal_threshold"])
    if threshold != EXPECTED_THRESHOLD or float(export_metadata["model"]["decision_threshold"]) != threshold:
        raise ReferenceIntegrityError(f"Threshold mismatch: model {threshold}, export {export_metadata['model']['decision_threshold']}.")
    if frame["credit_dataset_row_id"].duplicated().any():
        raise ReferenceIntegrityError("credit_dataset_row_id values are not unique.")
    partitions = set(frame["model_partition"].unique())
    if partitions != {HELD_OUT, IN_SAMPLE}:
        raise ReferenceIntegrityError(f"Unexpected model_partition values: {sorted(partitions)}")
    counts = frame["model_partition"].value_counts()
    declared = {
        "export rows": (len(frame), export_metadata["export"]["row_count"], model_metadata["dataset_partitioning"]["total_records"]),
        "held-out rows": (counts[HELD_OUT], export_metadata["partitioning"]["held_out_test_rows"], model_metadata["dataset_partitioning"]["test_records"]),
        "training rows": (counts[IN_SAMPLE], export_metadata["partitioning"]["train_rows"], model_metadata["dataset_partitioning"]["train_records"]),
    }
    for name, (found, export_declared, model_declared) in declared.items():
        if not int(found) == int(export_declared) == int(model_declared):
            raise ReferenceIntegrityError(f"{name}: export has {found}, export metadata {export_declared}, model metadata {model_declared}.")
    for column in EXPORT_COLUMNS:
        if column not in NULLABLE_COLUMNS and frame[column].isna().any():
            raise ReferenceIntegrityError(f"Unexpected missing values in {column}.")
    probabilities = frame["predicted_default_probability"]
    if not np.isfinite(probabilities).all() or ((probabilities < 0) | (probabilities > 1)).any():
        raise ReferenceIntegrityError("Predicted probabilities must be finite and within [0, 1].")
    if not set(frame["loan_status"].unique()) <= {0, 1} or not set(frame["predicted_class"].unique()) <= {0, 1}:
        raise ReferenceIntegrityError("loan_status and predicted_class must be 0 or 1.")
    if ((probabilities >= threshold).astype(int) != frame["predicted_class"]).any():
        raise ReferenceIntegrityError("predicted_class disagrees with the saved 0.45 threshold.")
    if (frame["risk_tier"] != probabilities.map(expected_tier)).any():
        raise ReferenceIntegrityError("risk_tier disagrees with the established tier rules.")
    unknown = {
        "loan_grade": set(frame["loan_grade"]) - set(GRADES),
        "loan_intent": set(frame["loan_intent"]) - set(PURPOSE_LABELS),
        "person_home_ownership": set(frame["person_home_ownership"]) - set(HOME_OWNERSHIP_LABELS),
    }
    for column, values in unknown.items():
        if values:
            raise ReferenceIntegrityError(f"{column} has values without a dimension row: {sorted(values)}")
    return threshold


# Simulated report filters for validation query 3 in credit_measures.dax. Each is a mask on the
# banded export. Portfolio "Total Loans" must change under each filter, while every held-out
# aggregate must stay equal to the unfiltered held-out values.
FILTER_SCENARIOS: dict[str, Any] = {
    "No filters": lambda d: pd.Series(True, index=d.index),
    "Loan Grade D": lambda d: d["loan_grade"] == "D",
    "Rent home ownership": lambda d: d["person_home_ownership"] == "RENT",
    "Income band under 25k": lambda d: d["income_band"] == "Under 25k",
    "Tier 3": lambda d: d["risk_tier"] == TIERS[2],
    "Training partition": lambda d: d["model_partition"] == IN_SAMPLE,
    "Score band 0.95-1.00 + Default outcome": lambda d: (d["score_band"] == "0.95-1.00") & (d["loan_status"] == 1),
    "Grade D + Rent + Tier 3 + annual income < 25,000": lambda d: (d["loan_grade"] == "D") & (d["person_home_ownership"] == "RENT")
        & (d["risk_tier"] == TIERS[2]) & (d["person_income"] < 25000),
}
HELD_OUT_AGGREGATES = ("HO Applicants", "HO True Positives", "HO False Positives", "HO False Negatives",
                       "HO True Negatives", "HO Precision", "HO Recall", "HO F1 Score")


def filter_isolation_scenarios(banded: pd.DataFrame, held_out: dict[str, Any]) -> list[dict[str, Any]]:
    """Expected rows of DAX validation query 3: the filter changes the portfolio count, never held-out figures."""
    rows = []
    for name, mask in FILTER_SCENARIOS.items():
        selected = banded.loc[mask(banded)]
        if name != "No filters" and len(selected) == len(banded):
            raise ReferenceIntegrityError(f"Scenario '{name}' does not filter anything.")
        rows.append({"Scenario": name, "Portfolio Loans (control, must change)": int(len(selected)),
                     **{key: held_out[key] for key in HELD_OUT_AGGREGATES}})
    return rows


def verify_held_out(measures: dict[str, Any], model_metadata: dict[str, Any]) -> dict[str, Any]:
    saved = model_metadata["test_set_metrics"]["selected_threshold_0_45"]
    expected_confusion = {k: int(v) for k, v in saved["confusion_matrix"].items()}
    found_confusion = {k: measures[f"HO {name}"] for k, name in
                       (("TP", "True Positives"), ("FP", "False Positives"), ("FN", "False Negatives"), ("TN", "True Negatives"))}
    if found_confusion != expected_confusion:
        raise ReferenceIntegrityError(f"Held-out confusion {found_confusion} differs from metadata {expected_confusion}.")
    pairs = {
        "precision": ("HO Precision", saved["precision"]), "recall": ("HO Recall", saved["recall"]),
        "f1_score": ("HO F1 Score", saved["f1_score"]), "roc_auc": ("Recomputed ROC-AUC", saved["roc_auc"]),
        "pr_auc": ("Recomputed PR-AUC (Average Precision)", saved["pr_auc"]),
    }
    for metric, (name, saved_value) in pairs.items():
        if abs(round(measures[name], 4) - float(saved_value)) > METRIC_TOLERANCE:
            raise ReferenceIntegrityError(f"Held-out {metric} {measures[name]:.6f} differs from metadata {saved_value}.")
    return {"confusion_matches_metadata": True, "metrics_match_metadata_to_4dp": True,
            "metadata_values": {k: float(v) for k, v in saved.items() if k != "confusion_matrix"}}


def build_reference(frame: pd.DataFrame, export_metadata: dict[str, Any], model_metadata: dict[str, Any]) -> dict[str, Any]:
    threshold = validate_export(frame, export_metadata, model_metadata)
    data = add_report_bands(frame)
    held_out = data.loc[data["model_partition"] == HELD_OUT]
    in_sample = data.loc[data["model_partition"] == IN_SAMPLE]
    ho = held_out_measures(held_out)
    verification = verify_held_out(ho, model_metadata)

    score_bands = []
    for label in BANDS["score_band"]["labels"]:
        part = held_out.loc[held_out["score_band"] == label]
        tiers = set(part["risk_tier"])
        if tiers and tiers != {tier_of_score_band(label)}:
            raise ReferenceIntegrityError(f"Score band {label} spans tiers {sorted(tiers)}.")
        score_bands.append({"key": label, "risk_tier": tier_of_score_band(label),
                            "HO Loans": int(len(part)), "HO Observed Defaults": int(part["loan_status"].sum())})

    tier_by_partition = []
    for tier in TIERS:
        for partition, part in ((HELD_OUT, held_out), (IN_SAMPLE, in_sample)):
            rows = part.loc[part["risk_tier"] == tier]
            tier_by_partition.append({"risk_tier": tier, "model_partition": partition, "Total Loans": int(len(rows)),
                                      "Default Rate": _ratio(int(rows["loan_status"].sum()), len(rows))})

    grade_by_tier = (data.groupby(["loan_grade", "risk_tier"]).size().unstack(fill_value=0)
                     .reindex(index=list(GRADES), columns=list(TIERS), fill_value=0))
    order = lambda name: [*BANDS[name]["labels"], NOT_RECORDED]
    portfolio = portfolio_measures(data)
    return {
        "_about": ("Expected values for docs/powerbi/credit_risk/dax/credit_measures.dax, computed independently "
                   "from the Phase 9.1 credit export. Aggregates only; no row identifiers or applicant records."),
        "source": {"export": "data/processed/powerbi/credit_scored.csv", "model_metadata": "models/credit_risk_metadata.json",
                   "model_name": model_metadata["model_name"], "model_version": model_metadata.get("model_version"),
                   "decision_threshold": threshold,
                   "risk_tier_rules": {TIERS[0]: "score < 0.15", TIERS[1]: "0.15 <= score < 0.45", TIERS[2]: "score >= 0.45"}},
        "populations": {
            "portfolio_all_cleaned_rows": int(len(data)),
            "train_in_sample_rows": int(len(in_sample)),
            "held_out_test_rows": int(len(held_out)),
            "partitions_disjoint_and_complete": True,
        },
        "missing_values": {c: int(frame[c].isna().sum()) for c in NULLABLE_COLUMNS},
        "portfolio_unfiltered": portfolio,
        "portfolio_breakdowns": {
            "loan_grade": breakdown(data, "loan_grade", GRADES),
            "loan_intent": breakdown(data, "loan_intent", sorted(PURPOSE_LABELS)),
            "person_home_ownership": breakdown(data, "person_home_ownership", sorted(HOME_OWNERSHIP_LABELS)),
            "cb_person_default_on_file": breakdown(data, "cb_person_default_on_file", ["N", "Y"]),
            "risk_tier": breakdown(data, "risk_tier", TIERS),
            **{name: breakdown(data, name, order(name)) for name in
               ("income_band", "age_band", "employment_band", "loan_amount_band", "lti_band", "interest_band")},
        },
        "segmentation": {
            "risk_tier_by_partition": tier_by_partition,
            "loan_grade_by_risk_tier_loans": {grade: {tier: int(grade_by_tier.loc[grade, tier]) for tier in TIERS} for grade in GRADES},
            "tier_rows_note": "Tier assignments on train_in_sample rows are in-sample predictions; compare tiers on held_out_test rows for model assessment.",
        },
        "held_out_model_performance": {
            "population": "held_out_test rows only; ignores every report filter",
            **ho,
            "score_bands_0_05": score_bands,
            "verification": verification,
        },
        "held_out_filter_isolation": filter_isolation_scenarios(data, ho),
    }


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(f"{float(value):.10g}")
    return value


def load_export(path: Path = SCORED_CSV) -> pd.DataFrame:
    # Empty CSV fields are read as NaN (missing), never as zero.
    return pd.read_csv(path, keep_default_na=False, na_values=[""])


def main() -> int:
    for path in (SCORED_CSV, EXPORT_METADATA, MODEL_METADATA):
        if not path.is_file():
            print(f"Missing input: {path}. Run python src/export_powerbi_credit_data.py first.", file=sys.stderr)
            return 1
    try:
        reference = build_reference(
            load_export(),
            json.loads(EXPORT_METADATA.read_text(encoding="utf-8")),
            json.loads(MODEL_METADATA.read_text(encoding="utf-8")),
        )
    except ReferenceIntegrityError as exc:
        print(f"Reference not written: {exc}", file=sys.stderr)
        return 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(_clean(reference), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    ho = reference["held_out_model_performance"]
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
    print(f"Portfolio rows: {reference['populations']['portfolio_all_cleaned_rows']:,}; "
          f"held-out rows: {ho['HO Applicants']:,} (confusion and metrics verified against model metadata)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
