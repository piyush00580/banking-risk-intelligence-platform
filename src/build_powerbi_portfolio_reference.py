"""Independent reference values for the Phase 9.8 Portfolio Intelligence Power BI report.

Recomputes, from the Phase 9.1 exports and the saved model metadata, every figure the combined report
shows, and reconciles each one four ways:

1. the saved metadata / KPI summary the report reads (models/*_metadata.json, fraud_kpi_summary.csv);
2. the committed Phase 9.6 and Phase 9.7 reference files (docs/powerbi/*/validation/expected_measure_values.json);
3. the Phase 9.6 and Phase 9.7 reference GENERATORS, re-run here on the same exports;
4. the approximate values stated in the Phase 9.8 brief (informational: they are never the source).

The two domains are computed separately and are never combined: there is no summed population and no
composite score. The cross-domain section only places each domain's own figures side by side (plus
the ratio of the two prevalences, a descriptive comparison of two separate rates).

Usage:
    python src/build_powerbi_portfolio_reference.py
Writes docs/powerbi/portfolio/validation/expected_measure_values.json (aggregates only; no row data).
"""

from __future__ import annotations

import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import build_powerbi_credit_reference as credit_ref  # noqa: E402  (Phase 9.6 generator)
import build_powerbi_fraud_reference as fraud_ref  # noqa: E402  (Phase 9.7 generator)

EXPORT_DIR = ROOT / "data" / "processed" / "powerbi"
CREDIT_CSV = EXPORT_DIR / "credit_scored.csv"
CREDIT_EXPORT_METADATA = EXPORT_DIR / "credit_dataset_metadata.json"
CREDIT_MODEL_METADATA = ROOT / "models" / "credit_risk_metadata.json"
FRAUD_CSV = EXPORT_DIR / "fraud_test_scored.csv"
FRAUD_KPI_CSV = EXPORT_DIR / "fraud_kpi_summary.csv"
FRAUD_EXPORT_METADATA = EXPORT_DIR / "fraud_dataset_metadata.json"
FRAUD_MODEL_METADATA = ROOT / "models" / "fraud_detection_metadata.json"
CREDIT_PHASE_REFERENCE = ROOT / "docs" / "powerbi" / "credit_risk" / "validation" / "expected_measure_values.json"
FRAUD_PHASE_REFERENCE = ROOT / "docs" / "powerbi" / "fraud" / "validation" / "expected_measure_values.json"
OUTPUT = ROOT / "docs" / "powerbi" / "portfolio" / "validation" / "expected_measure_values.json"

CREDIT_THRESHOLD = 0.45
FRAUD_THRESHOLD = 0.35
HELD_OUT = "held_out_test"
TOLERANCE = 1e-9          # values stored with 10 significant digits
SAVED_METRIC_TOLERANCE = 0.00005  # credit metadata stores four decimals

# Row order and display format of the cross-domain matrix ('Comparison Metric' in Power Query).
METRICS: list[tuple[str, str, str]] = [
    ("population", "Evaluation population", "#,0"),
    ("positives", "Positive cases observed", "#,0"),
    ("prevalence", "Target prevalence", "0.000%"),
    ("threshold", "Decision threshold", "0.00"),
    ("flagged", "Flagged by the model", "#,0"),
    ("tp", "True positives (caught)", "#,0"),
    ("fp", "False positives (false alarms)", "#,0"),
    ("fn", "False negatives (missed)", "#,0"),
    ("tn", "True negatives", "#,0"),
    ("precision", "Precision", "0.00%"),
    ("recall", "Recall", "0.00%"),
    ("f1", "F1-score", "0.00%"),
    ("roc_auc", "ROC-AUC", "0.00%"),
    ("pr_auc", "PR-AUC (average precision)", "0.00%"),
    ("pr_auc_baseline", "PR-AUC no-skill baseline (= prevalence)", "0.000%"),
]

# Approximate values quoted in the Phase 9.8 brief. Used ONLY to reconcile against; every reported value
# is computed from the exports. Percentages are in percent, as written in the brief.
BRIEF = {
    "credit": {"population": 6483, "positives": 1418, "prevalence_pct": 21.87, "threshold": 0.45,
               "precision_pct": 95.55, "recall_pct": 72.71, "f1_pct": 82.58, "roc_auc_pct": 94.09, "pr_auc_pct": 89.55},
    "fraud": {"population": 56746, "positives": 95, "prevalence_pct": 0.167, "threshold": 0.35, "tp": 71, "fp": 2,
              "tn": 56649, "fn": 24, "precision_pct": 97.26, "recall_pct": 74.74, "f1_pct": 84.52,
              "roc_auc_pct": 97.25, "pr_auc_pct": 82.97},
}


class ReferenceIntegrityError(RuntimeError):
    """Exports, metadata and earlier references disagree; nothing is written."""


# --------------------------------------------------------------------------------------- helpers
def confusion(actual: pd.Series, predicted: pd.Series) -> dict[str, int]:
    a = actual.to_numpy(dtype=int)
    p = predicted.to_numpy(dtype=int)
    return {"tp": int(((a == 1) & (p == 1)).sum()), "fp": int(((a == 0) & (p == 1)).sum()),
            "fn": int(((a == 1) & (p == 0)).sum()), "tn": int(((a == 0) & (p == 0)).sum())}


def rates(c: dict[str, int]) -> dict[str, float]:
    precision = c["tp"] / (c["tp"] + c["fp"])
    recall = c["tp"] / (c["tp"] + c["fn"])
    return {"precision": precision, "recall": recall, "f1": 2 * precision * recall / (precision + recall),
            "false_positive_rate": c["fp"] / (c["fp"] + c["tn"]),
            "false_negative_rate": c["fn"] / (c["fn"] + c["tp"])}


def dax_format(value: float | int, fmt: str) -> str:
    """Python rendering of the four DAX FORMAT strings the report uses (round half away from zero)."""
    d = Decimal(repr(float(value)))
    if fmt == "#,0":
        return f"{int(d.quantize(Decimal('1'), ROUND_HALF_UP)):,}"
    if fmt == "0.00":
        return str(d.quantize(Decimal("0.01"), ROUND_HALF_UP))
    if fmt in ("0.00%", "0.000%"):
        places = Decimal("0.01") if fmt == "0.00%" else Decimal("0.001")
        return f"{(d * 100).quantize(places, ROUND_HALF_UP)}%"
    raise ValueError(f"unsupported format {fmt}")


def close(a: float, b: float, tol: float = TOLERANCE) -> bool:
    return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ReferenceIntegrityError(message)


# --------------------------------------------------------------------------------------- credit
def credit_domain(frame: pd.DataFrame, export_meta: dict[str, Any], model_meta: dict[str, Any]) -> dict[str, Any]:
    thresholds = model_meta["decision_thresholds"]
    threshold = float(thresholds["selected_optimal_threshold"])
    require(threshold == CREDIT_THRESHOLD, f"credit threshold is {threshold}, not the established 0.45")
    require(set(frame["model_partition"]) == {HELD_OUT, "train_in_sample"}, "unexpected credit partitions")
    held = frame.loc[frame["model_partition"] == HELD_OUT]
    part = model_meta["dataset_partitioning"]
    require(len(held) == part["test_records"] and len(frame) == part["total_records"],
            "credit partition sizes differ from the model metadata")
    require(((held["predicted_default_probability"] >= threshold).astype(int) == held["predicted_class"]).all(),
            "a held-out credit row's predicted_class disagrees with the 0.45 threshold")
    c = confusion(held["loan_status"], held["predicted_class"])
    r = rates(c)
    saved = model_meta["test_set_metrics"]["selected_threshold_0_45"]
    require({k: saved["confusion_matrix"][k.upper()] for k in c} == c,
            f"credit held-out confusion {c} differs from the saved metadata {saved['confusion_matrix']}")
    for key, saved_key in (("precision", "precision"), ("recall", "recall"), ("f1", "f1_score")):
        require(abs(round(r[key], 4) - saved[saved_key]) <= SAVED_METRIC_TOLERANCE,
                f"credit {key} {r[key]} differs from the saved {saved[saved_key]}")
    roc = float(roc_auc_score(held["loan_status"], held["predicted_default_probability"]))
    pr = float(average_precision_score(held["loan_status"], held["predicted_default_probability"]))
    require(abs(roc - saved["roc_auc"]) <= SAVED_METRIC_TOLERANCE, "credit ROC-AUC differs from the metadata")
    require(abs(pr - saved["pr_auc"]) <= SAVED_METRIC_TOLERANCE, "credit PR-AUC differs from the metadata")
    positives = int(held["loan_status"].sum())
    prevalence = positives / len(held)
    metrics = {
        "population": int(len(held)), "positives": positives, "prevalence": prevalence, "threshold": threshold,
        "flagged": c["tp"] + c["fp"], **c, "precision": r["precision"], "recall": r["recall"], "f1": r["f1"],
        # The report reads ROC-AUC and PR-AUC from the saved metadata (four decimals), as Phase 9.6 does.
        "roc_auc": float(saved["roc_auc"]), "pr_auc": float(saved["pr_auc"]), "pr_auc_baseline": prevalence,
    }
    return {
        "unit": "loan application",
        "target": "observed loan_status = 1 (default)",
        "evaluation_partition": HELD_OUT,
        "metrics": metrics,
        "recomputed_from_rows": {"roc_auc": roc, "pr_auc": pr,
                                 "false_positive_rate": r["false_positive_rate"],
                                 "false_negative_rate": r["false_negative_rate"]},
        "page": credit_page(held, threshold),
    }


def credit_page(held: pd.DataFrame, threshold: float) -> dict[str, Any]:
    """Values the credit page shows under its locked page filter Model Partition = held_out_test."""
    by_grade = []
    for grade in credit_ref.GRADES:
        g = held.loc[held["loan_grade"] == grade]
        by_grade.append({"Loan Grade": grade, "Total Loans": int(len(g)),
                         "Default Rate": float(g["loan_status"].mean()) if len(g) else None})
    by_tier = []
    for tier in credit_ref.TIERS:
        t = held.loc[held["risk_tier"] == tier]
        by_tier.append({"Risk Tier": tier, "Total Loans": int(len(t)), "Share of Loans": len(t) / len(held),
                        "Default Rate": float(t["loan_status"].mean())})
    banded = credit_ref.add_report_bands(held)
    bands = [{"Score Band": label, "HO Loans": int((banded["score_band"] == label).sum())}
             for label in credit_ref.BANDS["score_band"]["labels"]]
    return {
        "page_filter": "Model Partition[Model Partition Key] = held_out_test",
        "Total Loans": int(len(held)),
        "Defaulted Loans": int(held["loan_status"].sum()),
        "Non-defaulted Loans": int((held["loan_status"] == 0).sum()),
        "Default Rate": float(held["loan_status"].mean()),
        "Average Predicted Default Probability": float(held["predicted_default_probability"].mean()),
        "by_outcome": {"Default": int(held["loan_status"].sum()), "Non-default": int((held["loan_status"] == 0).sum())},
        "by_grade": by_grade,
        "by_risk_tier": by_tier,
        "score_bands": bands,
        "tier3_lower_bound_equals_threshold": threshold == CREDIT_THRESHOLD,
    }


# --------------------------------------------------------------------------------------- fraud
def fraud_domain(frame: pd.DataFrame, kpi: dict[str, float], export_meta: dict[str, Any],
                 model_meta: dict[str, Any]) -> dict[str, Any]:
    threshold = float(model_meta["decision_threshold"])
    require(threshold == FRAUD_THRESHOLD == float(export_meta["model"]["decision_threshold"])
            == float(kpi["decision_threshold"]), "fraud thresholds disagree or are not the established 0.35")
    require(set(frame["evaluation_partition"]) == {HELD_OUT}, "the fraud export contains non-test rows")
    require(len(frame) == export_meta["partitioning"]["test_rows"] == model_meta["dataset"]["test_rows"],
            "fraud test size differs from the metadata")
    require(not export_meta["partitioning"]["test_partition_used_for_fit_or_threshold_selection"],
            "the fraud test partition was used for fitting or threshold selection")
    require(((frame["fraud_probability"] >= threshold).astype(int) == frame["predicted_class"]).all(),
            "a fraud row's predicted_class disagrees with the 0.35 threshold")
    c = confusion(frame["Class"], frame["predicted_class"])
    r = rates(c)
    kpi_counts = {"tp": "test_true_positives", "fp": "test_false_positives", "fn": "test_false_negatives",
                  "tn": "test_true_negatives"}
    for k, col in kpi_counts.items():
        require(int(kpi[col]) == c[k], f"fraud {k} {c[k]} differs from fraud_kpi_summary.csv {kpi[col]}")
    for k, col in (("precision", "test_precision"), ("recall", "test_recall"), ("f1", "test_f1_score")):
        require(close(r[k], kpi[col]), f"fraud {k} {r[k]} differs from fraud_kpi_summary.csv {kpi[col]}")
    roc = float(roc_auc_score(frame["Class"], frame["fraud_probability"]))
    pr = float(average_precision_score(frame["Class"], frame["fraud_probability"]))
    require(close(roc, kpi["test_roc_auc"]) and close(pr, kpi["test_pr_auc_average_precision"]), "fraud ranking metrics differ from the KPI file")
    positives = int(frame["Class"].sum())
    prevalence = positives / len(frame)
    require(close(prevalence, kpi["test_fraud_prevalence"]), "fraud prevalence differs from the KPI file")
    metrics = {
        "population": int(len(frame)), "positives": positives, "prevalence": prevalence, "threshold": threshold,
        "flagged": c["tp"] + c["fp"], **c, "precision": r["precision"], "recall": r["recall"], "f1": r["f1"],
        # The report reads ROC-AUC and PR-AUC from fraud_kpi_summary.csv (10 significant digits), as Phase 9.7 does.
        "roc_auc": float(kpi["test_roc_auc"]), "pr_auc": float(kpi["test_pr_auc_average_precision"]),
        "pr_auc_baseline": prevalence,
    }
    return {
        "unit": "card transaction",
        "target": "observed Class = 1 (fraud)",
        "evaluation_partition": HELD_OUT,
        "metrics": metrics,
        "recomputed_from_rows": {"roc_auc": roc, "pr_auc": pr,
                                 "false_positive_rate": r["false_positive_rate"],
                                 "false_negative_rate": r["false_negative_rate"]},
    }


# --------------------------------------------------------------------------------------- cross-domain
def cross_domain(credit: dict[str, Any], fraud: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for order, (key, label, fmt) in enumerate(METRICS, start=1):
        rows.append({"Metric Order": order, "Metric Key": key, "Metric": label, "Display Format": fmt,
                     "credit": {"value": credit["metrics"][key], "display": dax_format(credit["metrics"][key], fmt)},
                     "fraud": {"value": fraud["metrics"][key], "display": dax_format(fraud["metrics"][key], fmt)}})
    cm, fm = credit["metrics"], fraud["metrics"]
    ratio = cm["prevalence"] / fm["prevalence"]
    return {
        "rule": "Each value is ONE domain's own figure. Totals across domains are BLANK: no summed population, "
                "no averaged metric, no composite score.",
        "matrix": rows,
        "prevalence_ratio_credit_to_fraud": ratio,
        "texts": {
            "Credit Population Note": f"{dax_format(cm['population'], '#,0')} held-out loan applications · "
                                      f"{dax_format(cm['positives'], '#,0')} observed defaults · threshold "
                                      f"{dax_format(cm['threshold'], '0.00')}",
            "Fraud Population Note": f"{dax_format(fm['population'], '#,0')} held-out card transactions · "
                                     f"{dax_format(fm['positives'], '#,0')} observed frauds · threshold "
                                     f"{dax_format(fm['threshold'], '0.00')}",
            "Portfolio Scope Statement": f"Two separate held-out evaluations: {dax_format(cm['population'], '#,0')} "
                                         f"loan applications and {dax_format(fm['population'], '#,0')} card "
                                         "transactions. They differ in unit, target and threshold, so their "
                                         "populations are never added and no combined score exists.",
            "Prevalence Context Note": f"Defaults are {dax_format(cm['prevalence'], '0.00%')} of held-out credit "
                                       f"applications; frauds are {dax_format(fm['prevalence'], '0.000%')} of held-out "
                                       f"card transactions, about {dax_format(ratio, '#,0')} times rarer. Precision, "
                                       "recall and PR-AUC depend on that balance, so equal-looking values do not mean "
                                       "equal difficulty.",
        },
        "interpretation": {
            "units_differ": "credit counts loan applications; fraud counts card transactions",
            "thresholds_chosen_separately": {"credit": "F1-maximising 5-fold CV on the training partition",
                                             "fraud": "separate 16% validation partition"},
            "pr_auc_needs_its_own_baseline": "a no-skill model's PR-AUC equals prevalence, which differs by "
                                             f"about {dax_format(ratio, '#,0')}x between the domains",
        },
    }


# --------------------------------------------------------------------------------------- reconciliation
def reconcile_phase_references(credit: dict[str, Any], fraud: dict[str, Any], credit_phase: dict[str, Any],
                               fraud_phase: dict[str, Any]) -> list[dict[str, Any]]:
    ho = credit_phase["held_out_model_performance"]
    cl = fraud_phase["classification_performance"]
    ov = fraud_phase["benchmark_overview"]
    cm, fm = credit["metrics"], fraud["metrics"]
    pairs = [
        ("credit", "population", cm["population"], ho["HO Applicants"]),
        ("credit", "positives", cm["positives"], ho["HO Observed Defaults"]),
        ("credit", "prevalence", cm["prevalence"], ho["HO Observed Default Rate"]),
        ("credit", "tp", cm["tp"], ho["HO True Positives"]), ("credit", "fp", cm["fp"], ho["HO False Positives"]),
        ("credit", "fn", cm["fn"], ho["HO False Negatives"]), ("credit", "tn", cm["tn"], ho["HO True Negatives"]),
        ("credit", "precision", cm["precision"], ho["HO Precision"]), ("credit", "recall", cm["recall"], ho["HO Recall"]),
        ("credit", "f1", cm["f1"], ho["HO F1 Score"]),
        ("credit", "roc_auc", cm["roc_auc"], ho["verification"]["metadata_values"]["roc_auc"]),
        ("credit", "pr_auc", cm["pr_auc"], ho["verification"]["metadata_values"]["pr_auc"]),
        ("credit", "recomputed roc_auc", credit["recomputed_from_rows"]["roc_auc"], ho["Recomputed ROC-AUC"]),
        ("credit", "recomputed pr_auc", credit["recomputed_from_rows"]["pr_auc"], ho["Recomputed PR-AUC (Average Precision)"]),
        ("fraud", "population", fm["population"], ov["Total Test Transactions"]),
        ("fraud", "positives", fm["positives"], ov["Actual Fraud Transactions"]),
        ("fraud", "prevalence", fm["prevalence"], ov["Fraud Prevalence"]),
        ("fraud", "flagged", fm["flagged"], ov["Predicted Fraud Transactions"]),
        ("fraud", "tp", fm["tp"], cl["True Positives"]), ("fraud", "fp", fm["fp"], cl["False Positives"]),
        ("fraud", "fn", fm["fn"], cl["False Negatives"]), ("fraud", "tn", fm["tn"], cl["True Negatives"]),
        ("fraud", "precision", fm["precision"], cl["Precision"]), ("fraud", "recall", fm["recall"], cl["Recall"]),
        ("fraud", "f1", fm["f1"], cl["F1 Score"]), ("fraud", "roc_auc", fm["roc_auc"], cl["ROC-AUC"]),
        ("fraud", "pr_auc", fm["pr_auc"], cl["PR-AUC (Average Precision)"]),
        ("fraud", "threshold", fm["threshold"], cl["Decision Threshold"]),
        ("credit", "threshold", cm["threshold"], credit_phase["source"]["decision_threshold"]),
    ]
    out = []
    for domain, key, ours, theirs in pairs:
        ok = close(ours, theirs)
        require(ok, f"{domain} {key}: {ours} here but {theirs} in the Phase 9.6/9.7 reference file")
        out.append({"domain": domain, "metric": key, "phase_9_8": ours, "phase_reference_file": theirs, "match": ok})
    return out


def reconcile_phase_generators(credit: dict[str, Any], fraud: dict[str, Any], credit_frame: pd.DataFrame,
                               credit_export: dict[str, Any], credit_model: dict[str, Any], fraud_frame: pd.DataFrame,
                               fraud_export: dict[str, Any], fraud_model: dict[str, Any],
                               kpi: dict[str, float]) -> dict[str, Any]:
    """Re-run the Phase 9.6 and 9.7 generators on the same exports and compare their key outputs."""
    c = credit_ref.build_reference(credit_frame, credit_export, credit_model)["held_out_model_performance"]
    f = fraud_ref.build_reference(fraud_frame, fraud_export, fraud_model, kpi)["classification_performance"]
    cm, fm = credit["metrics"], fraud["metrics"]
    checks = {
        "credit": all([c["HO Applicants"] == cm["population"], c["HO True Positives"] == cm["tp"],
                       c["HO False Positives"] == cm["fp"], c["HO False Negatives"] == cm["fn"],
                       c["HO True Negatives"] == cm["tn"], close(c["HO Precision"], cm["precision"]),
                       close(c["HO Recall"], cm["recall"]), close(c["HO F1 Score"], cm["f1"])]),
        "fraud": all([f["True Positives"] == fm["tp"], f["False Positives"] == fm["fp"],
                      f["False Negatives"] == fm["fn"], f["True Negatives"] == fm["tn"],
                      close(f["Precision"], fm["precision"]), close(f["Recall"], fm["recall"]),
                      close(f["F1 Score"], fm["f1"]), close(f["ROC-AUC"], fm["roc_auc"]),
                      close(f["PR-AUC (Average Precision)"], fm["pr_auc"])]),
    }
    require(all(checks.values()), f"Phase 9.6/9.7 generators disagree with Phase 9.8: {checks}")
    return {"credit_generator_agrees": checks["credit"], "fraud_generator_agrees": checks["fraud"],
            "generators": ["src/build_powerbi_credit_reference.py", "src/build_powerbi_fraud_reference.py"]}


def reconcile_brief(credit: dict[str, Any], fraud: dict[str, Any]) -> list[dict[str, Any]]:
    """Compare with the brief's rounded figures: exact for counts and thresholds, to the brief's precision otherwise."""
    out = []
    for domain, data in (("credit", credit), ("fraud", fraud)):
        m = data["metrics"]
        for key, stated in BRIEF[domain].items():
            if key.endswith("_pct"):
                actual = m[key[:-4]] * 100
                places = len(str(stated).split(".")[1])
                ok = abs(actual - stated) <= 0.5 * 10 ** -places + 1e-12
            else:
                actual = m[key]
                ok = actual == stated
            out.append({"domain": domain, "item": key, "brief": stated, "computed": actual, "match": bool(ok)})
    return out


# --------------------------------------------------------------------------------------- build
def build_reference(credit_frame: pd.DataFrame, credit_export: dict[str, Any], credit_model: dict[str, Any],
                    fraud_frame: pd.DataFrame, fraud_kpi: dict[str, float], fraud_export: dict[str, Any],
                    fraud_model: dict[str, Any], credit_phase: dict[str, Any],
                    fraud_phase: dict[str, Any]) -> dict[str, Any]:
    credit = credit_domain(credit_frame, credit_export, credit_model)
    fraud = fraud_domain(fraud_frame, fraud_kpi, fraud_export, fraud_model)
    cross = cross_domain(credit, fraud)
    phase_files = reconcile_phase_references(credit, fraud, credit_phase, fraud_phase)
    generators = reconcile_phase_generators(credit, fraud, credit_frame, credit_export, credit_model, fraud_frame,
                                            fraud_export, fraud_model, fraud_kpi)
    brief = reconcile_brief(credit, fraud)
    return {
        "_about": ("Expected values for the Phase 9.8 Portfolio Intelligence report (docs/powerbi/portfolio/). "
                   "Computed independently from the Phase 9.1 exports and saved model metadata by "
                   "src/build_powerbi_portfolio_reference.py. Aggregates only; no row identifiers or records. The two "
                   "domains are computed and stored separately; nothing here adds them together."),
        "source": {
            "credit": {"export": "data/processed/powerbi/credit_scored.csv", "model_metadata": "models/credit_risk_metadata.json",
                       "model_name": credit_model["model_name"], "model_version": credit_model.get("model_version")},
            "fraud": {"export": "data/processed/powerbi/fraud_test_scored.csv",
                      "kpi_summary": "data/processed/powerbi/fraud_kpi_summary.csv",
                      "export_metadata": "data/processed/powerbi/fraud_dataset_metadata.json",
                      "model_metadata": "models/fraud_detection_metadata.json",
                      "model_name": fraud_model["model_name"], "model_version": fraud_model.get("model_version")},
        },
        "domain_separation": {
            "credit_rows_in_model": int(len(credit_frame)),
            "credit_evaluation_rows": credit["metrics"]["population"],
            "fraud_rows_in_model": int(len(fraud_frame)),
            "fraud_evaluation_rows": fraud["metrics"]["population"],
            "different_units": [credit["unit"], fraud["unit"]],
            "combined_population_reported": False,
            "composite_score": False,
        },
        "credit": credit,
        "fraud": fraud,
        "cross_domain": cross,
        "reconciliation": {
            "metadata_and_kpi_files": "verified while computing (the generator stops on any mismatch)",
            "phase_reference_files": phase_files,
            "phase_generators": generators,
            "brief_values": brief,
        },
    }


def clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(f"{float(value):.10g}")
    return value


def load_inputs() -> dict[str, Any]:
    return {
        "credit_frame": credit_ref.load_export(CREDIT_CSV),
        "credit_export": json.loads(CREDIT_EXPORT_METADATA.read_text(encoding="utf-8")),
        "credit_model": json.loads(CREDIT_MODEL_METADATA.read_text(encoding="utf-8")),
        "fraud_frame": fraud_ref.load_export(FRAUD_CSV),
        "fraud_kpi": fraud_ref.read_kpi_summary(FRAUD_KPI_CSV),
        "fraud_export": json.loads(FRAUD_EXPORT_METADATA.read_text(encoding="utf-8")),
        "fraud_model": json.loads(FRAUD_MODEL_METADATA.read_text(encoding="utf-8")),
        "credit_phase": json.loads(CREDIT_PHASE_REFERENCE.read_text(encoding="utf-8")),
        "fraud_phase": json.loads(FRAUD_PHASE_REFERENCE.read_text(encoding="utf-8")),
    }


def main() -> int:
    for path in (CREDIT_CSV, CREDIT_EXPORT_METADATA, CREDIT_MODEL_METADATA, FRAUD_CSV, FRAUD_KPI_CSV,
                 FRAUD_EXPORT_METADATA, FRAUD_MODEL_METADATA, CREDIT_PHASE_REFERENCE, FRAUD_PHASE_REFERENCE):
        if not path.is_file():
            print(f"Missing input: {path.relative_to(ROOT)}", file=sys.stderr)
            return 1
    try:
        reference = build_reference(**load_inputs())
    except ReferenceIntegrityError as exc:
        print(f"Reference not written: {exc}", file=sys.stderr)
        return 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(clean(reference), indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                      encoding="utf-8")
    brief = reference["reconciliation"]["brief_values"]
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
    print(f"Credit held-out {reference['credit']['metrics']['population']:,} applications; fraud held-out "
          f"{reference['fraud']['metrics']['population']:,} transactions; "
          f"{len(reference['reconciliation']['phase_reference_files'])} values match the Phase 9.6/9.7 references; "
          f"brief: {sum(b['match'] for b in brief)}/{len(brief)} figures agree")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
