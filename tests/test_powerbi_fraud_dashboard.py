"""Phase 9.7 tests: Power BI fraud dashboard reference values, Power Query/DAX definitions and design.

Power BI Desktop cannot run in this environment, so these tests check what can be checked in
Python: the reference calculations every DAX measure is compared with, the established threshold
and risk-category rules, KPI reconciliation, benchmark filter isolation, and the static
consistency of the M, DAX, semantic-model, theme and documentation files.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import math
import re
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import build_powerbi_fraud_reference as ref  # noqa: E402
from export_powerbi_fraud_data import compute_fraud_test_metrics  # noqa: E402

PBI = ROOT / "docs" / "powerbi" / "fraud"
PQ = PBI / "power_query"
DAX_FILE = PBI / "dax" / "fraud_measures.dax"
MODEL = json.loads((PBI / "model" / "semantic_model.json").read_text(encoding="utf-8"))
TOKENS = json.loads((ROOT / "docs" / "design" / "design_tokens.json").read_text(encoding="utf-8"))
THEME_PATH = (PBI / MODEL["theme"]).resolve()
FACT = "Fraud Transactions"
PARTITION_CONDITION = "'Fraud Transactions'[Evaluation Partition] = \"held_out_test\""
DOCS = ("README.md", "DATA_MODEL.md", "DAX_MEASURES.md", "REPORT_PAGES.md", "VALIDATION.md")
BENCHMARK_FOLDERS = {"Benchmark Overview", "Classification Performance", "Risk Segmentation",
                     "Score Distribution", "Amount Analysis"}
EXPORT_TO_FACT = {"Amount": "Transaction Amount", "Class": "Actual Class", "fraud_probability": "Fraud Probability",
                  "predicted_class": "Predicted Class", "risk_category": "Risk Category Key",
                  "evaluation_partition": "Evaluation Partition"}

# Fixed benchmark measures that read fact rows directly, and the axis measures with the fact
# columns each one may re-apply from the visual's own grouping.
FIXED_BASE = {
    "Total Test Transactions", "Actual Fraud Transactions", "Legitimate Transactions", "Predicted Fraud Transactions",
    "Predicted Legitimate Transactions", "Average Fraud Probability", "Average Transaction Amount",
    "Median Transaction Amount", "True Positives", "False Positives", "True Negatives", "False Negatives",
    "Low Risk Transactions", "Moderate Risk Transactions", "High Risk Transactions", "Very High Risk Transactions",
}
OUTCOME_AXES = {"Actual Class", "Predicted Class"}
AXIS_MEASURES = {
    "Transactions by Risk Category": {"Risk Category Key", *OUTCOME_AXES},
    "Actual Fraud by Risk Category": {"Risk Category Key", *OUTCOME_AXES},
    "Average Fraud Score by Risk Category": {"Risk Category Key", *OUTCOME_AXES},
    "Transactions by Probability Band": {"Probability Band", *OUTCOME_AXES},
    "Actual Fraud Transactions by Probability Band": {"Probability Band", *OUTCOME_AXES},
    "Predicted Fraud Transactions by Probability Band": {"Probability Band", *OUTCOME_AXES},
    "Transactions by Actual Outcome": set(OUTCOME_AXES),
    "Transactions by Amount Band": {"Amount Band", *OUTCOME_AXES},
    "Actual Fraud by Amount Band": {"Amount Band", *OUTCOME_AXES},
    "Average Transaction Amount by Outcome": set(OUTCOME_AXES),
    "Median Transaction Amount by Outcome": set(OUTCOME_AXES),
}
# Fact column re-applied by an axis measure -> the ISINSCOPE calls that must guard it.
AXIS_SCOPES = {
    "Risk Category Key": ("ISINSCOPE ( 'Risk Category'[Risk Category] )", "ISINSCOPE ( 'Risk Category'[Risk Category Key] )"),
    "Probability Band": ("ISINSCOPE ( 'Probability Band'[Probability Band] )",),
    "Amount Band": ("ISINSCOPE ( 'Amount Band'[Amount Band] )",),
    "Actual Class": ("ISINSCOPE ( 'Actual Outcome'[Actual Outcome] )", "ISINSCOPE ( 'Actual Outcome'[Actual Class] )"),
    "Predicted Class": ("ISINSCOPE ( 'Predicted Outcome'[Predicted Outcome] )", "ISINSCOPE ( 'Predicted Outcome'[Predicted Class] )"),
}


# ----------------------------------------------------------------------------- fixtures
FIXTURE_PROBABILITIES = [0.0005, 0.002, 0.0999, 0.10, 0.2, 0.3499, 0.35, 0.5, 0.7499, 0.75, 0.95, 1.0]
FIXTURE_CLASSES = [0, 0, 1, 0, 1, 0, 0, 1, 0, 1, 1, 0]
FIXTURE_AMOUNTS = [0, 0.99, 1, 4.99, 5, 24, 25, 99, 100, 2499.99, 2500, 30000]


def fixture_frame() -> pd.DataFrame:
    """Twelve synthetic held-out transactions chosen to sit on every boundary. Made up for tests only."""
    rng = np.random.default_rng(7)
    frame = pd.DataFrame({"dataset_row_id": [f"fixture_{i:03d}" for i in range(12)]})
    frame["Time"] = np.arange(12, dtype=float) * 10
    for i in range(1, 29):
        frame[f"V{i}"] = rng.normal(size=12)
    frame["Amount"] = FIXTURE_AMOUNTS
    frame["Class"] = FIXTURE_CLASSES
    frame["fraud_probability"] = FIXTURE_PROBABILITIES
    frame["predicted_class"] = (frame["fraud_probability"] >= 0.35).astype(int)
    frame["risk_category"] = frame["fraud_probability"].map(ref.expected_risk_category)
    frame["decision_threshold"] = 0.35
    frame["evaluation_partition"] = "held_out_test"
    return frame[ref.EXPORT_COLUMNS]


def fixture_metadata(frame: pd.DataFrame) -> tuple[dict, dict, dict]:
    """Metadata and KPI summary for the fixture, produced by the existing Phase 9.1 metric function."""
    kpi = compute_fraud_test_metrics(frame["Class"], frame["fraud_probability"], threshold=0.35)
    export = {"export": {"columns": list(ref.EXPORT_COLUMNS), "scored_row_count": len(frame), "kpi_metrics": dict(kpi)},
              "partitioning": {"test_rows": len(frame), "test_fraud_rows": int(frame["Class"].sum()), "train_rows": 40,
                               "validation_rows": 10, "test_partition_used_for_fit_or_threshold_selection": False},
              "model": {"decision_threshold": 0.35}}
    model = {"model_name": "fixture", "model_version": "0", "decision_threshold": 0.35,
             "feature_engineering": {"raw_feature_names_in_order": list(ref.RAW_FEATURES)},
             "dataset": {"test_rows": len(frame), "test_fraud_rows": int(frame["Class"].sum())}}
    return export, model, {k: float(v) for k, v in kpi.items()}


# ----------------------------------------------------------------------------- helpers for static files
def m_band_definitions() -> dict[str, dict]:
    text = (PQ / "01_Report_Band_Definitions.pq").read_text(encoding="utf-8")
    pattern = re.compile(r'(\w+) = \[Column = "([^"]+)", Band = "([^"]+)", Top = (\w+),\s*'
                         r'Edges = \{([^}]*)\},\s*Labels = \{([^}]*)\}\]', re.S)
    return {key: {"column": column, "band": band, "top": top,
                  "edges": [float(e) for e in edges.replace("\n", " ").split(",")],
                  "labels": re.findall(r'"([^"]+)"', labels)}
            for key, column, band, top, edges, labels in pattern.findall(text)}


def dax_measures(text: str | None = None) -> dict[str, dict]:
    text = text if text is not None else DAX_FILE.read_text(encoding="utf-8")
    define = text.split("// VALIDATION QUERIES")[0]
    measures = {}
    for block in re.split(r"\n(?=    /// )", define):
        head = re.match(r"    /// ([^|]+)\|([^|]+)\|(.*?)\n    MEASURE 'Fraud Measures'\[([^\]]+)\] =\n(.*)", block, re.S)
        if head:
            folder, fmt, description, name, body = (s.strip() for s in head.groups())
            body = body.split("\n\n")[0]  # drop a following section-divider comment
            if name in measures:
                raise AssertionError(f"Duplicate measure {name}")
            measures[name] = {"folder": folder, "format": fmt, "description": description, "body": body}
    return measures


def strip_strings_and_comments(dax: str) -> str:
    dax = re.sub(r'"[^"]*"', '""', dax)
    return re.sub(r"(//|--)[^\n]*", "", dax)


def measure_refs(code: str) -> list[str]:
    return re.findall(r"(?<!')\[([^\]]+)\]", re.sub(r"'[^']+'\[[^\]]+\]", "", code))


def connected_tables(model: dict) -> set[str]:
    """The fact table plus every table related to it: all of them can carry report filters into it."""
    tables = set()
    for rel in model["relationships"]:
        tables |= {rel["from"].split("[")[0], rel["to"].split("[")[0]}
    return tables


def classify(measures: dict) -> dict[str, set]:
    """base / axis read fact rows with full isolation; unisolated read the fact without it; derived are the rest."""
    reads_fact = set()
    for name, m in measures.items():
        code = re.sub(r"ISFILTERED \( '[^']+' \)", "", strip_strings_and_comments(m["body"]))
        if f"'{FACT}'" in code:
            reads_fact.add(name)
    isolated = {n for n in reads_fact if PARTITION_CONDITION in measures[n]["body"]}
    axis = {n for n in isolated if "ISINSCOPE" in measures[n]["body"]}
    derived = {n for n, m in measures.items() if m["folder"] in BENCHMARK_FOLDERS} - reads_fact
    return {"base": isolated - axis, "axis": axis, "derived": derived, "unisolated": reads_fact - isolated}


def isolation_gaps(measures: dict, model: dict) -> dict[str, set]:
    """For each base/axis measure, the connected tables it fails to REMOVEFILTERS from."""
    groups = classify(measures)
    gaps = {}
    for name in groups["base"] | groups["axis"]:
        cleared = set(re.findall(r"REMOVEFILTERS \( '([^']+)' \)", measures[name]["body"]))
        if connected_tables(model) - cleared:
            gaps[name] = connected_tables(model) - cleared
    return gaps


def derived_violations(measures: dict, model: dict) -> dict[str, str]:
    """Derived benchmark measures may only use benchmark measures and disconnected tables."""
    benchmark = {n for n, m in measures.items() if m["folder"] in BENCHMARK_FOLDERS}
    problems = {}
    for name in classify(measures)["derived"]:
        code = strip_strings_and_comments(measures[name]["body"])
        tables = set(re.findall(r"'([^']+)'", code)) & connected_tables(model)
        others = set(measure_refs(code)) - benchmark
        if tables or others:
            problems[name] = f"connected tables {sorted(tables)}, non-benchmark measures {sorted(others)}"
    return problems


def notice_gaps(body: str, model: dict) -> set:
    return connected_tables(model) - set(re.findall(r"ISFILTERED \( '([^']+)' \)", body))


def m_table_columns(text: str) -> list[str]:
    match = re.search(r"type table \[(.*?)\]", text, re.S)
    return re.findall(r'#"([^"]+)" =', match.group(1)) if match else []


def m_queries(path: Path) -> dict[str, str]:
    parts = re.split(r"// Query: ", path.read_text(encoding="utf-8"))
    return {p.split("  ")[0].split("\n")[0].strip(): p for p in parts[1:]}


def m_list(text: str, name: str) -> list[str]:
    return re.findall(r'"([^"]+)"', re.search(rf"{name} = \{{(.*?)\}}", text, re.S).group(1))


def contrast(a: str, b: str) -> float:
    def luminance(hex_colour):
        channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# ============================================================================= rules and edge cases
class ThresholdAndBandRuleTests(unittest.TestCase):
    def test_risk_category_boundaries_are_the_established_ones(self):
        cases = {0.0: "low", 0.0999999: "low", 0.10: "moderate", 0.3499999: "moderate", 0.35: "high",
                 0.7499999: "high", 0.75: "very_high", 1.0: "very_high"}
        for probability, category in cases.items():
            self.assertEqual(ref.expected_risk_category(probability), category, probability)
        self.assertEqual(ref.EXPECTED_THRESHOLD, 0.35)
        self.assertEqual([(c["key"], c["lower"], c["upper"]) for c in ref.RISK_CATEGORIES],
                         [("low", 0.0, 0.10), ("moderate", 0.10, 0.35), ("high", 0.35, 0.75), ("very_high", 0.75, 1.0)])

    def test_risk_category_rules_match_fraud_inference_and_metadata(self):
        inference = (ROOT / "src" / "fraud_inference.py").read_text(encoding="utf-8")
        self.assertIn("[probabilities < 0.10, probabilities < threshold, probabilities < 0.75]", inference)
        metadata = json.loads(ref.MODEL_METADATA.read_text(encoding="utf-8")) if ref.MODEL_METADATA.is_file() else None
        if metadata:
            self.assertEqual(metadata["decision_threshold"], 0.35)
            self.assertEqual({k: v for k, v in metadata["risk_categories"].items() if k != "note"},
                             {c["key"]: c["rule"] for c in ref.RISK_CATEGORIES})

    def test_band_edges_belong_to_the_upper_band(self):
        p = ref.BANDS["probability_band"]
        self.assertEqual(ref.band_label(0.0, p["edges"], p["labels"]), "0.000-<0.001")
        self.assertEqual(ref.band_label(0.000999, p["edges"], p["labels"]), "0.000-<0.001")
        self.assertEqual(ref.band_label(0.35, p["edges"], p["labels"]), "0.35-<0.50")
        self.assertEqual(ref.band_label(1.0, p["edges"], p["labels"]), "0.90-1.00")
        a = ref.BANDS["amount_band"]
        self.assertEqual(ref.band_label(0, a["edges"], a["labels"]), "Under 1", "a real zero amount is a value")
        self.assertEqual(ref.band_label(2499.99, a["edges"], a["labels"]), "1,000-<2,500")
        self.assertEqual(ref.band_label(2500, a["edges"], a["labels"]), "2,500+")
        self.assertEqual(ref.band_label(1e9, a["edges"], a["labels"]), "2,500+")

    def test_missing_band_inputs_are_rejected_not_zeroed(self):
        p = ref.BANDS["probability_band"]
        for missing in (None, float("nan")):
            with self.assertRaises(ref.ReferenceIntegrityError):
                ref.band_label(missing, p["edges"], p["labels"])

    def test_every_probability_band_lies_inside_one_risk_category(self):
        spec = ref.BANDS["probability_band"]
        self.assertEqual(len(spec["labels"]), len(spec["edges"]) + 1)
        for edge in (0.10, 0.35, 0.75):
            self.assertIn(edge, spec["edges"])
        for label, lower, upper in ref.band_bounds("probability_band"):
            probe = np.linspace(lower, upper, 40, endpoint=False)
            self.assertEqual({ref.expected_risk_category(x) for x in probe}, {ref.risk_category_of_band(label)}, label)
            self.assertEqual({ref.band_label(x, spec["edges"], spec["labels"]) for x in probe}, {label})


class MetricEdgeCaseTests(unittest.TestCase):
    def test_fixture_metrics_and_denominators(self):
        frame = fixture_frame()
        m = ref.classification_metrics(frame["Class"], frame["predicted_class"])
        self.assertEqual((m["True Positives"], m["False Positives"], m["True Negatives"], m["False Negatives"]), (3, 3, 4, 2))
        self.assertAlmostEqual(m["Precision"], 3 / 6)
        self.assertAlmostEqual(m["Recall"], 3 / 5)
        self.assertAlmostEqual(m["F1 Score"], 2 * 0.5 * 0.6 / 1.1)
        self.assertAlmostEqual(m["False Positive Rate"], 3 / 7)
        self.assertAlmostEqual(m["False Negative Rate"], 2 / 5)
        self.assertAlmostEqual(m["Specificity"], 4 / 7)
        self.assertAlmostEqual(m["Specificity"] + m["False Positive Rate"], 1)
        self.assertAlmostEqual(m["Recall"] + m["False Negative Rate"], 1)

    def test_agrees_with_the_phase_9_1_export_metric_function(self):
        frame = fixture_frame()
        saved = compute_fraud_test_metrics(frame["Class"], frame["fraud_probability"], 0.35)
        mine = {**ref.classification_metrics(frame["Class"], frame["predicted_class"]),
                **ref.ranking_metrics(frame["Class"], frame["fraud_probability"])}
        for mine_key, saved_key in (("Precision", "test_precision"), ("Recall", "test_recall"), ("F1 Score", "test_f1_score"),
                                    ("PR-AUC (Average Precision)", "test_pr_auc_average_precision"), ("ROC-AUC", "test_roc_auc")):
            self.assertAlmostEqual(mine[mine_key], saved[saved_key], places=12, msg=mine_key)

    def test_zero_denominators_return_none_not_zero(self):
        actual, predicted = pd.Series([0, 1, 0]), pd.Series([0, 0, 0])  # nothing flagged
        m = ref.classification_metrics(actual, predicted)
        self.assertIsNone(m["Precision"])
        self.assertEqual(m["Recall"], 0)
        self.assertIsNone(m["F1 Score"])
        self.assertEqual(m["False Positive Rate"], 0)

    def test_one_class_input(self):
        legit = pd.Series([0, 0, 0])
        m = ref.classification_metrics(legit, pd.Series([0, 1, 0]))
        self.assertIsNone(m["Recall"], "no actual fraud: recall is undefined")
        self.assertIsNone(m["False Negative Rate"])
        self.assertAlmostEqual(m["Specificity"], 2 / 3)
        self.assertEqual(ref.ranking_metrics(legit, pd.Series([0.1, 0.9, 0.2])),
                         {"PR-AUC (Average Precision)": None, "ROC-AUC": None})

    def test_empty_input(self):
        empty = fixture_frame().iloc[0:0]
        m = ref.classification_metrics(empty["Class"], empty["predicted_class"])
        self.assertEqual((m["True Positives"], m["False Positives"], m["True Negatives"], m["False Negatives"]), (0, 0, 0, 0))
        self.assertTrue(all(m[k] is None for k in ("Precision", "Recall", "F1 Score", "Specificity", "False Positive Rate")))
        self.assertEqual(ref.ranking_metrics(empty["Class"], empty["fraud_probability"])["ROC-AUC"], None)
        overview = ref.benchmark_overview(empty)
        self.assertEqual(overview["Total Test Transactions"], 0)
        self.assertIsNone(overview["Fraud Prevalence"])
        self.assertIsNone(overview["Median Transaction Amount"])
        export, model, kpi = fixture_metadata(fixture_frame())
        with self.assertRaises(ref.ReferenceIntegrityError):
            ref.validate_export(empty, export, model, kpi)

    def test_accuracy_is_not_a_reported_metric(self):
        frame = fixture_frame()
        self.assertNotIn("Accuracy", ref.classification_metrics(frame["Class"], frame["predicted_class"]))


# ============================================================================= reference generator
class ReferenceValidationTests(unittest.TestCase):
    def setUp(self):
        self.frame = fixture_frame()
        self.export, self.model, self.kpi = fixture_metadata(self.frame)

    def build(self, frame=None, export=None, model=None, kpi=None):
        return ref.build_reference(self.frame if frame is None else frame, export or self.export,
                                   model or self.model, kpi or self.kpi)

    def test_reference_breakdowns_cover_every_row(self):
        result = self.build()
        self.assertEqual(result["benchmark_overview"]["Total Test Transactions"], 12)
        self.assertEqual(result["benchmark_overview"]["Actual Fraud Transactions"], 5)
        categories = result["risk_segmentation"]["by_risk_category"]
        self.assertEqual([c["Transactions by Risk Category"] for c in categories], [3, 3, 3, 3])
        self.assertAlmostEqual(sum(c["Share of Transactions by Risk Category"] for c in categories), 1)
        self.assertAlmostEqual(sum(c["Share of Actual Fraud by Risk Category"] for c in categories), 1)
        self.assertEqual(result["risk_segmentation"]["fixed_category_counts"],
                         {"Low Risk Transactions": 3, "Moderate Risk Transactions": 3,
                          "High Risk Transactions": 3, "Very High Risk Transactions": 3})
        bands = result["score_distribution"]["probability_bands"]
        self.assertEqual(sum(b["Transactions by Probability Band"] for b in bands), 12)
        self.assertAlmostEqual(sum(b["Share of Actual Class (Fraud)"] for b in bands), 1)
        self.assertAlmostEqual(sum(b["Share of Actual Class (Legitimate)"] for b in bands), 1)
        empty_band = next(b for b in bands if b["key"] == "0.01-<0.05")
        self.assertEqual(empty_band["Transactions by Probability Band"], 0)
        self.assertIsNone(empty_band["Actual Fraud Rate by Probability Band"], "an empty band has no rate, not 0%")
        amount = result["amount_analysis"]
        self.assertEqual(sum(b["Transactions by Amount Band"] for b in amount["amount_bands"]), 12)
        self.assertEqual(amount["all_transactions"]["Zero-amount transactions"], 1)
        avp = {(r["Actual Outcome"], r["Predicted Outcome"]): r["Transactions by Actual Outcome"] for r in result["actual_vs_predicted"]}
        self.assertEqual(avp, {("Fraud", "Flagged as fraud"): 3, ("Fraud", "Not flagged"): 2,
                               ("Legitimate", "Flagged as fraud"): 3, ("Legitimate", "Not flagged"): 4})
        self.assertNotIn("fixture_", json.dumps(ref._clean(result)), "no row identifiers in the reference output")

    def test_rejects_inconsistent_exports(self):
        cases = {}
        def changed(mutator):
            frame = self.frame.copy()
            mutator(frame)
            return frame
        cases["duplicate id"] = changed(lambda f: f.__setitem__("dataset_row_id", ["fixture_000"] * 12))
        cases["missing value"] = changed(lambda f: f.loc.__setitem__((3, "V7"), np.nan))
        cases["infinite feature"] = changed(lambda f: f.loc.__setitem__((3, "V7"), np.inf))
        cases["probability above 1"] = changed(lambda f: f.loc.__setitem__((11, "fraud_probability"), 1.2))
        cases["non-binary class"] = changed(lambda f: f.loc.__setitem__((0, "Class"), 2))
        cases["class disagrees with threshold"] = changed(lambda f: f.loc.__setitem__((5, "predicted_class"), 1))
        cases["category disagrees with rule"] = changed(lambda f: f.loc.__setitem__((3, "risk_category"), "low"))
        cases["non held-out row"] = changed(lambda f: f.loc.__setitem__((0, "evaluation_partition"), "train"))
        cases["row threshold changed"] = changed(lambda f: f.loc.__setitem__((0, "decision_threshold"), 0.5))
        cases["missing raw feature"] = self.frame.drop(columns=["V5"])
        cases["extra column"] = self.frame.assign(customer_id="x")
        for name, frame in cases.items():
            with self.subTest(name), self.assertRaises(ref.ReferenceIntegrityError):
                self.build(frame=frame)

    def test_rejects_threshold_metadata_and_kpi_disagreements(self):
        def variant(source, path, value):
            copy = json.loads(json.dumps(source))
            node = copy
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            return copy
        model_cases = {"model threshold": (("decision_threshold",), 0.5),
                       "raw features": (("feature_engineering", "raw_feature_names_in_order"), ref.RAW_FEATURES[:-1]),
                       "model test rows": (("dataset", "test_rows"), 13)}
        for name, (path, value) in model_cases.items():
            with self.subTest(name), self.assertRaises(ref.ReferenceIntegrityError):
                self.build(model=variant(self.model, path, value))
        export_cases = {"export threshold": (("model", "decision_threshold"), 0.4),
                        "test used for selection": (("partitioning", "test_partition_used_for_fit_or_threshold_selection"), True),
                        "fraud rows": (("partitioning", "test_fraud_rows"), 4),
                        "metadata KPI": (("export", "kpi_metrics", "test_recall"), 0.9)}
        for name, (path, value) in export_cases.items():
            with self.subTest(name), self.assertRaises(ref.ReferenceIntegrityError):
                self.build(export=variant(self.export, path, value))
        for key, value in (("test_true_positives", 4.0), ("test_roc_auc", 0.5), ("decision_threshold", 0.3),
                           ("test_total_transactions", 13.0), ("test_precision", 0.5 + 2e-9)):
            with self.subTest(key), self.assertRaises(ref.ReferenceIntegrityError):
                self.build(kpi=dict(self.kpi, **{key: value}))

    def test_kpi_reconciliation_reports_what_it_checked(self):
        verification = self.build()["verification"]
        self.assertTrue(verification["kpi_summary_matches_scored_rows"])
        self.assertEqual(len(verification["checked_kpis"]), 13)
        self.assertEqual(set(verification["checked_kpis"]) | {"decision_threshold"}, set(ref.KPI_COLUMNS))

    def test_filter_scenarios_change_the_control_but_never_fixed_figures(self):
        result = self.build()
        rows = result["filter_isolation"]
        self.assertEqual([r["Scenario"] for r in rows], list(ref.FILTER_SCENARIOS))
        self.assertEqual(rows[0]["Rows under filter (control, must change)"], 12)
        fixed = {**result["benchmark_overview"], **result["classification_performance"],
                 **result["risk_segmentation"]["fixed_category_counts"]}
        for row in rows:
            for key in ref.FIXED_COLUMNS:
                self.assertEqual(row[key], fixed[key], f"{row['Scenario']}: {key}")
        no_op = dict(ref.FILTER_SCENARIOS, **{"Actual outcome Fraud": lambda d: pd.Series(True, index=d.index)})
        with unittest.mock.patch.object(ref, "FILTER_SCENARIOS", no_op), self.assertRaises(ref.ReferenceIntegrityError):
            self.build()

    def test_kpi_summary_reader_and_empty_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "kpi.csv"
            good.write_text(",".join(ref.KPI_COLUMNS) + "\n" + ",".join(["1"] * 14) + "\n", encoding="utf-8")
            self.assertEqual(ref.read_kpi_summary(good)["decision_threshold"], 1.0)
            two_rows = Path(tmp) / "two.csv"
            two_rows.write_text(good.read_text(encoding="utf-8") + ",".join(["1"] * 14) + "\n", encoding="utf-8")
            renamed = Path(tmp) / "renamed.csv"
            renamed.write_text(good.read_text(encoding="utf-8").replace("test_recall", "recall"), encoding="utf-8")
            for path in (two_rows, renamed):
                with self.assertRaises(ref.ReferenceIntegrityError):
                    ref.read_kpi_summary(path)
            scored = Path(tmp) / "scored.csv"
            frame = self.frame.copy().astype({"Amount": object})
            frame.loc[2, "Amount"] = ""
            frame.to_csv(scored, index=False)
            loaded = ref.load_export(scored)
        self.assertTrue(math.isnan(loaded.loc[2, "Amount"]), "an empty amount is read as missing, never 0")
        with self.assertRaises(ref.ReferenceIntegrityError):
            self.build(frame=loaded)


# ============================================================================= Power Query / model consistency
class PowerQueryAndModelTests(unittest.TestCase):
    def test_m_band_definitions_match_python_reference(self):
        m = m_band_definitions()
        self.assertEqual(set(m), {"Probability", "Amount"})
        fact = MODEL["tables"][FACT]["columns"]
        for m_key, py_key, top in (("Probability", "probability_band", "1"), ("Amount", "amount_band", "null")):
            with self.subTest(m_key):
                py = ref.BANDS[py_key]
                self.assertEqual(m[m_key]["edges"], [float(e) for e in py["edges"]])
                self.assertEqual(m[m_key]["labels"], py["labels"])
                self.assertEqual(m[m_key]["column"], EXPORT_TO_FACT[py["column"]])
                self.assertEqual(m[m_key]["top"], top)
                self.assertIn(m[m_key]["band"], fact)
                self.assertIn(m[m_key]["band"], MODEL["tables"], "each band has a dimension table")

    def test_bands_match_the_phase_9_4_fraud_workspace_bins(self):
        snapshot = (ROOT / "dashboard" / "scripts" / "build_fraud_snapshot.py").read_text(encoding="utf-8")
        score = [float(x) for x in re.search(r"SCORE_BIN_EDGES = \(([^)]*)\)", snapshot).group(1).split(",")]
        amount = [float(x) for x in re.search(r"AMOUNT_BIN_EDGES = \(([^)]*)\)", snapshot).group(1).split(",")]
        self.assertEqual(score[1:-1], ref.BANDS["probability_band"]["edges"])
        self.assertEqual(amount[1:], ref.BANDS["amount_band"]["edges"])

    def test_fact_query_validates_the_full_export_schema(self):
        text = (PQ / "04_Fraud_Transactions.pq").read_text(encoding="utf-8")
        self.assertEqual(m_list(text, "ExpectedColumns"), ref.EXPORT_COLUMNS)
        self.assertEqual(m_list(text, "RawFeatures"), ref.RAW_FEATURES)
        self.assertEqual(len(ref.RAW_FEATURES), 30)
        for guard in ("ErrorRows", "ColumnsWithNulls", "DistinctIds", "NonBinary", "OutOfRange", "ThresholdViolations",
                      "ClassViolations", "CategoryViolations", "PartitionViolations", "KPI mismatch", "Info[Test Fraud Rows]"):
            self.assertIn(guard, text)
        self.assertIn('"en-US"', text)
        code = re.sub(r"//[^\n]*", "", text)
        self.assertNotIn("ReplaceValue", code, "nothing is zero-filled")
        self.assertNotIn("ReplaceErrorValues", code)
        self.assertNotRegex(code, r"Time\b.*DateTime", "Time is never turned into a timestamp")

    def test_fact_query_loads_exactly_the_model_columns(self):
        text = (PQ / "04_Fraud_Transactions.pq").read_text(encoding="utf-8")
        kept = re.findall(r'"([^"]+)"', re.search(r"Kept = Table.SelectColumns\(Checked, \{(.*?)\}\)", text, re.S).group(1))
        self.assertEqual(set(kept), set(EXPORT_TO_FACT))
        renames = dict(re.findall(r'\{"(\w+)", "([^"]+)"\}', re.search(r"Renamed = Table.RenameColumns\(Kept, \{(.*?)\}\)", text, re.S).group(1)))
        self.assertEqual(renames, EXPORT_TO_FACT)
        bands = {d["band"] for d in m_band_definitions().values()}
        self.assertEqual(set(renames.values()) | bands, set(MODEL["tables"][FACT]["columns"]))
        for not_loaded in ("dataset_row_id", "Time", "V1", "V28", "decision_threshold"):
            self.assertNotIn(not_loaded, kept)

    def test_dimension_and_helper_queries_match_model_columns(self):
        files = {**m_queries(PQ / "09_Dim_Outcomes.pq"), **m_queries(PQ / "10_Helper_Tables.pq")}
        for name in ("Actual Outcome", "Predicted Outcome", "Confusion Matrix Layout", "Fraud Measures"):
            with self.subTest(name):
                self.assertEqual(m_table_columns(files[name]), list(MODEL["tables"][name]["columns"]))
        for name, path in (("Risk Category", "08_Dim_RiskCategory.pq"), ("Fraud Model Info", "02_Fraud_Model_Info.pq")):
            with self.subTest(name):
                self.assertEqual(m_table_columns((PQ / path).read_text(encoding="utf-8")), list(MODEL["tables"][name]["columns"]))
        kpi_text = (PQ / "03_Fraud_Benchmark_KPIs.pq").read_text(encoding="utf-8")
        self.assertEqual(m_list(kpi_text, "ExpectedColumns"), ref.KPI_COLUMNS)
        renamed = re.findall(r'\{"\w+", "([^"]+)"\}', re.search(r"Renamed = Table.RenameColumns\(Typed, \{(.*?)\}\)", kpi_text, re.S).group(1))
        self.assertEqual(renamed, list(MODEL["tables"]["Fraud Benchmark KPIs"]["columns"]))
        self.assertEqual(list(MODEL["tables"]["Amount Band"]["columns"]), ["Amount Band", "Band Order", "Lower Bound", "Upper Bound"])
        self.assertEqual(list(MODEL["tables"]["Probability Band"]["columns"]),
                         ["Probability Band", "Band Order", "Lower Bound", "Upper Bound", "Risk Category of Band"])
        self.assertIn('"Risk Category of Band"', (PQ / "06_Dim_ProbabilityBand.pq").read_text(encoding="utf-8"))

    def test_outcome_and_risk_category_dimensions_cover_the_export_codes(self):
        outcomes = m_queries(PQ / "09_Dim_Outcomes.pq")
        self.assertEqual(re.findall(r'\{(\d), "([^"]+)", \d\}', outcomes["Actual Outcome"]),
                         [(str(k), v) for k, v in ref.OUTCOME_LABELS.items()])
        self.assertEqual(re.findall(r'\{(\d), "([^"]+)", \d\}', outcomes["Predicted Outcome"]),
                         [(str(k), v) for k, v in ref.PREDICTION_LABELS.items()])
        text = (PQ / "08_Dim_RiskCategory.pq").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'\{"(\w+)", "([^"]+)",', text), [(c["key"], c["label"]) for c in ref.RISK_CATEGORIES])
        self.assertIn('Threshold = #"Fraud Model Info"{0}[Decision Threshold]', text)
        info = (PQ / "02_Fraud_Model_Info.pq").read_text(encoding="utf-8")
        self.assertIn("if ModelThreshold <> 0.35 or ExportThreshold <> 0.35 then", info, "refresh fails if the threshold changes")
        self.assertIn("test_partition_used_for_fit_or_threshold_selection] <> false", info)

    def test_relationships_are_single_direction_dimension_to_fact(self):
        self.assertEqual(MODEL["relationship_defaults"]["cross_filter_direction"], "single (dimension filters fact)")
        self.assertEqual(MODEL["relationship_defaults"]["cardinality"], "many-to-one")
        for rel in MODEL["relationships"]:
            for end in ("from", "to"):
                table, column = re.match(r"(.+)\[(.+)\]", rel[end]).groups()
                self.assertIn(column, MODEL["tables"][table]["columns"], rel[end])
            self.assertTrue(rel["from"].startswith(f"{FACT}["))
            self.assertEqual(MODEL["tables"][rel["to"].split("[")[0]]["role"], "dimension")
            self.assertEqual(set(rel), {"from", "to"}, "no per-relationship overrides (bi-directional, inactive)")
        dimensions = {t for t, s in MODEL["tables"].items() if s["role"] == "dimension"}
        self.assertEqual(dimensions, {r["to"].split("[")[0] for r in MODEL["relationships"]}, "every dimension is related once")
        self.assertEqual(len(MODEL["relationships"]), len(dimensions))
        for table, spec in MODEL["tables"].items():
            if spec["role"] in {"disconnected", "measures"}:
                self.assertFalse(any(table in r["from"] or table in r["to"] for r in MODEL["relationships"]), table)

    def test_no_credit_tables_sources_or_relationships(self):
        credit_model = json.loads((ROOT / "docs" / "powerbi" / "credit_risk" / "model" / "semantic_model.json").read_text(encoding="utf-8"))
        self.assertFalse(set(MODEL["tables"]) & set(credit_model["tables"]) - {"Confusion Matrix Layout"},
                         "fraud and credit models share no data tables")
        for path in [*PQ.glob("*.pq"), DAX_FILE, PBI / "model" / "semantic_model.json"]:
            code = path.read_text(encoding="utf-8").lower()
            for token in ("credit_scored", "credit_risk_metadata", "credit_dataset_metadata", "credit loans", "loan_status"):
                self.assertNotIn(token, code, f"{path.name} references credit data")
        for path in (ROOT / "docs" / "powerbi" / "credit_risk" / "power_query").glob("*.pq"):
            self.assertNotIn("fraud_test_scored", path.read_text(encoding="utf-8").lower())


# ============================================================================= DAX measures
class DaxMeasureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.measures = dax_measures()
        cls.groups = classify(cls.measures)

    def test_required_measures_exist_once_with_folder_format_and_description(self):
        required = [
            "Total Test Transactions", "Actual Fraud Transactions", "Legitimate Transactions", "Fraud Prevalence",
            "Predicted Fraud Transactions", "Predicted Legitimate Transactions", "Average Fraud Probability",
            "Average Transaction Amount", "Median Transaction Amount",
            "True Positives", "False Positives", "True Negatives", "False Negatives", "Precision", "Recall", "F1 Score",
            "False Positive Rate", "False Negative Rate", "Specificity", "PR-AUC", "ROC-AUC", "Decision Threshold",
            "Low Risk Transactions", "Moderate Risk Transactions", "High Risk Transactions", "Very High Risk Transactions",
            "Share of Transactions by Risk Category", "Actual Fraud Rate by Risk Category", "Average Fraud Score by Risk Category",
            "Transactions by Probability Band", "Actual Fraud Transactions by Probability Band",
            "Predicted Fraud Transactions by Probability Band", "Actual Fraud Rate by Probability Band",
        ]
        for name in required:
            self.assertIn(name, self.measures)
        text = DAX_FILE.read_text(encoding="utf-8").split("// VALIDATION QUERIES")[0]
        self.assertEqual(len(re.findall(r"MEASURE 'Fraud Measures'\[", text)), len(self.measures),
                         "every MEASURE has a /// folder | format | description line")
        for name, m in self.measures.items():
            self.assertIn(m["folder"], BENCHMARK_FOLDERS | {"Checks & Labels"}, name)
            self.assertTrue(m["format"] and m["description"], name)

    def test_duplicate_measure_names_are_rejected(self):
        text = DAX_FILE.read_text(encoding="utf-8")
        block = re.search(r"    /// [^\n]*\n    MEASURE 'Fraud Measures'\[Precision\] =\n[^\n]*\n", text).group(0)
        with self.assertRaises(AssertionError):
            dax_measures(text.replace("DEFINE\n", "DEFINE\n" + block, 1))

    def test_references_resolve_to_measures_or_model_columns(self):
        for name, m in self.measures.items():
            code = strip_strings_and_comments(m["body"])
            for table, column in re.findall(r"'([^']+)'\[([^\]]+)\]", code):
                with self.subTest(measure=name, ref=f"{table}[{column}]"):
                    self.assertIn(table, MODEL["tables"])
                    self.assertIn(column, MODEL["tables"][table]["columns"])
            variables = set(re.findall(r"VAR (\w+)", code))
            for measure in measure_refs(code):
                self.assertIn(measure, self.measures, f"{name} references unknown measure [{measure}]")
            for table in re.findall(r"(?:REMOVEFILTERS|ALL|ISFILTERED) \( '([^']+)' \)", code):
                self.assertIn(table, MODEL["tables"], name)
            self.assertFalse(variables & set(self.measures), f"{name}: a VAR shadows a measure name")

    def test_ratios_use_divide_and_no_division_operator(self):
        for name, m in self.measures.items():
            self.assertNotIn("/", strip_strings_and_comments(m["body"]), f"{name} uses '/', use DIVIDE")
        for name in ("Fraud Prevalence", "Precision", "Recall", "False Positive Rate", "False Negative Rate", "Specificity"):
            self.assertIn("DIVIDE", self.measures[name]["body"], name)

    def test_denominators_are_the_documented_ones(self):
        expected = {
            "Fraud Prevalence": "DIVIDE ( [Actual Fraud Transactions], [Total Test Transactions] )",
            "Precision": "DIVIDE ( [True Positives], [True Positives] + [False Positives] )",
            "Recall": "DIVIDE ( [True Positives], [True Positives] + [False Negatives] )",
            "False Positive Rate": "DIVIDE ( [False Positives], [False Positives] + [True Negatives] )",
            "False Negative Rate": "DIVIDE ( [False Negatives], [False Negatives] + [True Positives] )",
            "Specificity": "DIVIDE ( [True Negatives], [True Negatives] + [False Positives] )",
            "Share of Transactions by Risk Category": "DIVIDE ( [Transactions by Risk Category], [Total Test Transactions] )",
            "Actual Fraud Rate by Risk Category": "DIVIDE ( [Actual Fraud by Risk Category], [Transactions by Risk Category] )",
            "Actual Fraud Rate by Probability Band":
                "DIVIDE ( [Actual Fraud Transactions by Probability Band], [Transactions by Probability Band] )",
            "Share of Actual Class by Probability Band": "DIVIDE ( [Transactions by Probability Band], [Transactions by Actual Outcome] )",
        }
        for name, body in expected.items():
            self.assertEqual(self.measures[name]["body"], body, name)

    def test_connected_tables_are_the_fact_and_its_five_dimensions(self):
        self.assertEqual(connected_tables(MODEL), {FACT, "Actual Outcome", "Predicted Outcome", "Risk Category",
                                                   "Probability Band", "Amount Band"})

    def test_measures_are_classified_and_none_reads_the_fact_unisolated(self):
        self.assertEqual(self.groups["base"], FIXED_BASE)
        self.assertEqual(self.groups["axis"], set(AXIS_MEASURES))
        self.assertEqual(self.groups["unisolated"], set(), "no measure may read the fact table without isolation")
        for name in FIXED_BASE | set(AXIS_MEASURES):
            self.assertIn(self.measures[name]["folder"], BENCHMARK_FOLDERS, name)
        for name, m in self.measures.items():
            if m["folder"] == "Checks & Labels":
                code = re.sub(r"ISFILTERED \( '[^']+' \)", "", strip_strings_and_comments(m["body"]))
                self.assertNotIn(f"'{FACT}'", code, f"{name}: labels never read fact rows")

    def test_every_base_and_axis_measure_clears_every_connected_table(self):
        self.assertEqual(isolation_gaps(self.measures, MODEL), {})
        for name in FIXED_BASE | set(AXIS_MEASURES):
            body = self.measures[name]["body"]
            self.assertLess(body.index("REMOVEFILTERS"), body.index(PARTITION_CONDITION),
                            f"{name}: held_out_test is applied after the filters are cleared")

    def test_regression_new_dimension_missing_from_isolation_is_detected(self):
        extended = json.loads(json.dumps(MODEL))
        extended["tables"]["Merchant Segment"] = {"role": "dimension", "columns": {"Merchant Segment": "Text"}}
        extended["tables"][FACT]["columns"]["Merchant Segment"] = "Text"
        extended["relationships"].append({"from": f"{FACT}[Merchant Segment]", "to": "Merchant Segment[Merchant Segment]"})
        gaps = isolation_gaps(self.measures, extended)
        self.assertEqual(set(gaps), FIXED_BASE | set(AXIS_MEASURES))
        self.assertTrue(all(missing == {"Merchant Segment"} for missing in gaps.values()))
        self.assertEqual(notice_gaps(self.measures["Page Filter Notice"]["body"], extended), {"Merchant Segment"})

    def test_regression_unisolated_or_leaky_measures_are_detected(self):
        leaky = dict(self.measures)
        leaky["Selected Transactions"] = {"folder": "Benchmark Overview", "format": "#,0", "description": "x",
                                          "body": "COUNTROWS ( 'Fraud Transactions' )"}
        leaky["Leaky Rate"] = {"folder": "Score Distribution", "format": "0%", "description": "x",
                               "body": "DIVIDE ( [Benchmark KPI Check], COUNTROWS ( VALUES ( 'Risk Category'[Risk Category] ) ) )"}
        missing_one = dict(self.measures)
        missing_one["Recall Copy"] = {"folder": "Classification Performance", "format": "0%", "description": "x",
                                      "body": self.measures["True Positives"]["body"].replace("REMOVEFILTERS ( 'Amount Band' ),\n", "")}
        self.assertEqual(classify(leaky)["unisolated"], {"Selected Transactions"})
        self.assertEqual(set(derived_violations(leaky, MODEL)), {"Leaky Rate"})
        self.assertEqual(isolation_gaps(missing_one, MODEL), {"Recall Copy": {"Amount Band"}})

    def test_derived_measures_only_combine_benchmark_measures(self):
        self.assertEqual(derived_violations(self.measures, MODEL), {})
        self.assertTrue({"Precision", "Recall", "F1 Score", "Fraud Prevalence", "Specificity",
                         "Share of Actual Class by Probability Band"} <= self.groups["derived"])

    def test_axis_measures_preserve_only_their_own_visual_axes(self):
        for name, allowed in AXIS_MEASURES.items():
            code = strip_strings_and_comments(self.measures[name]["body"])
            with self.subTest(name):
                self.assertNotRegex(code, r"VALUES \(", "must not capture slicer context with VALUES")
                self.assertNotIn("KEEPFILTERS", code)
                self.assertNotIn("ALLSELECTED", code)
                reapplied = set(re.findall(rf"FILTER \( ALL \( '{FACT}'\[([^\]]+)\] \)", code))
                self.assertEqual(reapplied, allowed)
                for column in allowed:
                    for scope in AXIS_SCOPES[column]:
                        self.assertIn(scope, code)
                    self.assertRegex(code, rf"NOT \w+InScope \|\| '{FACT}'\[{column}\] = Axis\w+",
                                     f"{column} must only be re-applied when in scope")

    def test_confusion_measures_keep_layout_context_and_use_isolated_counts(self):
        body = self.measures["Confusion Count"]["body"]
        self.assertIn("SELECTEDVALUE ( 'Confusion Matrix Layout'[Cell] )", body)
        self.assertNotIn("REMOVEFILTERS ( 'Confusion Matrix Layout' )", DAX_FILE.read_text(encoding="utf-8"))
        for count in ("True Positives", "False Positives", "False Negatives", "True Negatives"):
            self.assertIn(f"[{count}]", body)
            self.assertIn(count, FIXED_BASE)
        cells = re.findall(r'\{"(\w+)", \d, "([^"]+)", \d, "(\w\w)"', (PQ / "10_Helper_Tables.pq").read_text(encoding="utf-8"))
        self.assertEqual(cells, [("Fraud", "Flagged as fraud", "TP"), ("Fraud", "Not flagged", "FN"),
                                 ("Legitimate", "Flagged as fraud", "FP"), ("Legitimate", "Not flagged", "TN")])

    def test_saved_ranking_metrics_come_from_the_disconnected_kpi_table(self):
        self.assertIn("'Fraud Benchmark KPIs'[PR-AUC (Average Precision)]", self.measures["PR-AUC"]["body"])
        self.assertIn("'Fraud Benchmark KPIs'[ROC-AUC]", self.measures["ROC-AUC"]["body"])
        self.assertIn("'Fraud Model Info'[Decision Threshold]", self.measures["Decision Threshold"]["body"])
        check = self.measures["Benchmark KPI Check"]["body"]
        for column in ("True Positives", "False Positives", "True Negatives", "False Negatives", "Precision", "Recall",
                       "F1 Score", "Fraud Prevalence", "Test Transactions"):
            self.assertIn(f"'Fraud Benchmark KPIs'[{column}]", check)

    def test_page_filter_notice_covers_every_connected_table(self):
        self.assertEqual(notice_gaps(self.measures["Page Filter Notice"]["body"], MODEL), set())

    def test_validation_queries_simulate_filters_and_axes(self):
        text = DAX_FILE.read_text(encoding="utf-8").split("// VALIDATION QUERIES")[1]
        q3 = text[text.index("// 3. Benchmark filter isolation"):text.index("// 4. Built-in checks")]
        self.assertEqual(re.findall(r'"Scenario", "([^"]+)"', q3), list(ref.FILTER_SCENARIOS))
        self.assertEqual(q3.count("COUNTROWS ( 'Fraud Transactions' )"), len(ref.FILTER_SCENARIOS))
        for label in ("Total Test Transactions", "TP", "FP", "TN", "FN", "Precision", "Recall", "F1", "Specificity"):
            self.assertEqual(q3.count(f'"{label}", ['), len(ref.FILTER_SCENARIOS), label)
        for table, column in re.findall(r"TREATAS \( \{[^}]*\}, '([^']+)'\[([^\]]+)\] \)", text):
            self.assertIn(column, MODEL["tables"][table]["columns"])
        for dimension in connected_tables(MODEL) - {FACT}:
            self.assertRegex(q3, rf"TREATAS \( \{{[^}}]*\}}, '{dimension}'\[", f"query 3 filters {dimension}")
        self.assertIn("'Fraud Transactions'[Transaction Amount] < 1", q3, "a fact-column filter is simulated too")
        q5 = text[text.index("// 5. Axis measures"):]
        self.assertEqual(q5.count("ROLLUPADDISSUBTOTAL"), 6)
        for measure in AXIS_MEASURES:
            self.assertIn(f"[{measure}]", q5, measure)

    def test_no_accuracy_composite_or_credit_logic(self):
        for name, m in self.measures.items():
            code = strip_strings_and_comments(m["body"]).lower()
            self.assertNotIn("accuracy", name.lower())
            self.assertNotIn("composite", name.lower())
            for token in ("credit", "loan", "default"):
                self.assertNotIn(token, code, f"{name} references {token}")

    def test_measures_documented(self):
        doc = (PBI / "DAX_MEASURES.md").read_text(encoding="utf-8")
        for name in self.measures:
            self.assertIn(f"`{name}`", doc, f"{name} missing from DAX_MEASURES.md")

    def test_risk_category_colours_match_design_tokens(self):
        ladder = TOKENS["color"]["data"]["fraudRiskCategory"]
        expected = [ladder["low"], ladder["moderate"], ladder["high"], ladder["veryHigh"]]
        self.assertEqual(re.findall(r"#[0-9A-F]{6}", self.measures["Probability Band Colour"]["body"]), expected)
        m_text = (PQ / "08_Dim_RiskCategory.pq").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'"(#[0-9A-F]{6})"', m_text), expected)


# ============================================================================= design and documentation
class DesignAndDocumentationTests(unittest.TestCase):
    def test_report_reuses_the_bri_ledger_theme_without_a_copy(self):
        self.assertTrue(THEME_PATH.is_file(), THEME_PATH)
        self.assertEqual(THEME_PATH, (ROOT / "docs" / "powerbi" / "credit_risk" / "theme" / "BRI_Ledger_theme.json").resolve())
        self.assertFalse((PBI / "theme").exists(), "the shared theme is referenced, not duplicated")
        theme = json.loads(THEME_PATH.read_text(encoding="utf-8"))
        self.assertEqual(theme["name"], TOKENS["name"])
        self.assertIn("credit_risk/theme/BRI_Ledger_theme.json", (PBI / "README.md").read_text(encoding="utf-8"))

    def test_fraud_colours_are_tokens_and_the_ladder_darkens_with_risk(self):
        data = TOKENS["color"]["data"]
        ladder = [data["fraudRiskCategory"][k] for k in ("low", "moderate", "high", "veryHigh")]
        paper = TOKENS["color"]["surface"]["paper"]
        ratios = [contrast(c, paper) for c in ladder]
        self.assertEqual(ratios, sorted(ratios), "lightness falls as fraud risk rises")
        self.assertEqual(data["fraudOutcome"], {"legitimate": data["outcome"]["nonDefault"], "fraud": data["outcome"]["default"]})
        token_hexes = set(re.findall(r"#[0-9A-F]{6}", json.dumps(TOKENS["color"])))
        for path in (DAX_FILE, *PQ.glob("*.pq"), PBI / "REPORT_PAGES.md"):
            used = set(re.findall(r"#[0-9A-Fa-f]{6}\b", path.read_text(encoding="utf-8")))
            self.assertTrue({h.upper() for h in used} <= token_hexes, f"{path.name}: {used - token_hexes}")
        identity = (ROOT / "docs" / "design" / "VISUAL_IDENTITY.md").read_text(encoding="utf-8")
        self.assertIn("data.fraudRiskCategory", identity)

    def test_no_live_monitoring_or_calibration_claims(self):
        risky = re.compile(r"\blive\b|real[- ]time|production|calibrated|timestamp|time[- ]series|customer", re.I)
        negation = re.compile(r"\bnot\b|\bno\b|\bnever\b|n't\b|\bwithout\b|\bnor\b|\bonly\b|\binstead\b", re.I)
        texts = {name: (PBI / name).read_text(encoding="utf-8") for name in DOCS}
        texts["fraud_measures.dax strings"] = " . ".join(re.findall(r'"([^"]{20,})"', DAX_FILE.read_text(encoding="utf-8")))
        for name, text in texts.items():
            for sentence in re.split(r"(?<=[.!?])\s+|\n", text):
                if risky.search(sentence):
                    self.assertRegex(sentence, negation, f"{name}: possible live/calibration/time claim: {sentence.strip()}")

    def test_pages_are_labelled_as_held_out_benchmark_evaluation(self):
        pages = (PBI / "REPORT_PAGES.md").read_text(encoding="utf-8")
        sections = re.split(r"\n## Page \d", pages)[1:]
        self.assertEqual(len(sections), 3)
        for section in sections:
            standfirst = re.search(r"\*\*Standfirst:\*\* (.*)", section).group(1)
            self.assertRegex(standfirst.lower(), r"held-out", standfirst)
            self.assertRegex(standfirst.lower(), r"benchmark", standfirst)
        self.assertNotRegex(pages, r"(?i)\|\s*(pie|donut|doughnut|gauge|line and (stacked|clustered) column)",
                            "no pie, donut, gauge or dual-axis visual in any specification table")
        self.assertIn("Time", pages)

    def test_documentation_does_not_claim_power_bi_execution(self):
        validation = (PBI / "VALIDATION.md").read_text(encoding="utf-8")
        readme = (PBI / "README.md").read_text(encoding="utf-8")
        self.assertIn("## B. Not verified", validation)
        self.assertNotIn("- [x]", validation, "no Power BI checklist item may be ticked")
        self.assertIn("- [ ]", validation)
        self.assertRegex(readme, r"not been (executed|tested|opened)")
        self.assertFalse(list(PBI.rglob("*.pbix")) + list(PBI.rglob("*.pbip")) + list(PBI.rglob("*.png")),
                         "no report file or screenshot is claimed")


# ============================================================================= real export (skipped when local data is absent)
EXPORT_PRESENT = all(p.is_file() for p in (ref.SCORED_CSV, ref.KPI_CSV, ref.EXPORT_METADATA, ref.MODEL_METADATA))


@unittest.skipUnless(EXPORT_PRESENT, "Phase 9.1 fraud export not present locally")
class RealExportReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = ref._clean(ref.build_reference(
            ref.load_export(),
            json.loads(ref.EXPORT_METADATA.read_text(encoding="utf-8")),
            json.loads(ref.MODEL_METADATA.read_text(encoding="utf-8")),
            ref.read_kpi_summary(),
        ))

    def test_committed_expected_values_are_reproducible(self):
        committed = json.loads(ref.OUTPUT.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(self.reference)), committed)

    def test_benchmark_figures_match_the_saved_kpis(self):
        overview, c = self.reference["benchmark_overview"], self.reference["classification_performance"]
        self.assertEqual((overview["Total Test Transactions"], overview["Actual Fraud Transactions"],
                          overview["Legitimate Transactions"]), (56746, 95, 56651))
        self.assertEqual((c["True Positives"], c["False Positives"], c["True Negatives"], c["False Negatives"]), (71, 2, 56649, 24))
        self.assertEqual(overview["Predicted Fraud Transactions"], 73)
        self.assertEqual([round(c[k], 4) for k in ("Precision", "Recall", "F1 Score", "PR-AUC (Average Precision)", "ROC-AUC")],
                         [0.9726, 0.7474, 0.8452, 0.8297, 0.9725])
        self.assertEqual(c["Decision Threshold"], 0.35)
        self.assertTrue(self.reference["verification"]["kpi_summary_matches_scored_rows"])
        self.assertEqual(self.reference["population"]["raw_feature_columns"], 30)

    def test_breakdowns_match_the_phase_9_4_snapshot(self):
        snapshot_path = ROOT / "dashboard" / "public" / "data" / "fraud_heldout.json"
        if not snapshot_path.is_file():
            self.skipTest("Phase 9.4 snapshot not present")
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["confusion_matrix"], {"TP": 71, "FP": 2, "FN": 24, "TN": 56649})
        categories = self.reference["risk_segmentation"]["by_risk_category"]
        self.assertEqual([(c["key"], c["Transactions by Risk Category"], c["Actual Fraud by Risk Category"]) for c in categories],
                         [(b["key"], b["transactions"], b["observed_fraud"]) for b in snapshot["risk_bands"]])
        bands = self.reference["score_distribution"]["probability_bands"]
        self.assertEqual([(b["Transactions by Probability Band"], b["Actual Fraud Transactions by Probability Band"]) for b in bands],
                         [(b["transactions"], b["fraud"]) for b in snapshot["score_distribution"]])
        amounts = self.reference["amount_analysis"]["amount_bands"]
        self.assertEqual([(b["Transactions by Amount Band"], b["Actual Fraud by Amount Band"]) for b in amounts],
                         [(b["transactions"], b["fraud"]) for b in snapshot["amount_analysis"]["bins"]])
        by_outcome = self.reference["amount_analysis"]["by_actual_outcome"]
        self.assertAlmostEqual(by_outcome["Fraud"]["Median Transaction Amount"], snapshot["amount_analysis"]["by_class"]["fraud"]["median"])
        self.assertAlmostEqual(by_outcome["Legitimate"]["Average Transaction Amount"],
                               snapshot["amount_analysis"]["by_class"]["legitimate"]["mean"], places=6)

    def test_filter_isolation_scenarios_expect_fixed_figures(self):
        rows = {r["Scenario"]: r for r in self.reference["filter_isolation"]}
        self.assertEqual({k: r["Rows under filter (control, must change)"] for k, r in rows.items()}, {
            "No filters": 56746, "Actual outcome Fraud": 95, "Predicted outcome Flagged as fraud": 73,
            "Risk category Very High": 70, "Probability band 0.000-<0.001": 55816, "Amount band 2,500+": 90,
            "Transaction amount under 1 (fact column)": 3418, "Fraud + Not flagged + Low + amount band 1-<5": 7})
        for r in rows.values():
            self.assertEqual((r["Total Test Transactions"], r["Actual Fraud Transactions"], r["Low Risk Transactions"],
                              r["True Positives"], r["False Positives"], r["True Negatives"], r["False Negatives"]),
                             (56746, 95, 56664, 71, 2, 56649, 24))

    def test_axis_groupings_sum_to_the_test_population(self):
        total = 56746
        self.assertEqual(sum(b["Transactions by Probability Band"] for b in self.reference["score_distribution"]["probability_bands"]), total)
        self.assertEqual(sum(c["Transactions by Risk Category"] for c in self.reference["risk_segmentation"]["by_risk_category"]), total)
        self.assertEqual(sum(b["Transactions by Amount Band"] for b in self.reference["amount_analysis"]["amount_bands"]), total)
        self.assertEqual(sum(r["Transactions by Actual Outcome"] for r in self.reference["actual_vs_predicted"]), total)

    def test_reference_output_has_no_record_level_data(self):
        text = ref.OUTPUT.read_text(encoding="utf-8")
        self.assertNotIn("fraud_benchmark_test_row", text)
        self.assertNotRegex(text, r'"V\d+"')
        self.assertLess(len(text), 100_000)


REPRO_INPUTS = all(p.is_file() for p in (ROOT / "data" / "raw" / "creditcard.csv", ROOT / "models" / "fraud_detection_xgb.joblib",
                                          ref.SCORED_CSV, ref.KPI_CSV))


@unittest.skipUnless(REPRO_INPUTS, "raw fraud dataset, model artifact or export not present locally")
class ExportReproducibilityTests(unittest.TestCase):
    def test_rerunning_the_phase_9_1_export_reproduces_the_report_sources_byte_for_byte(self):
        from export_powerbi_fraud_data import export_fraud_data
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            export_fraud_data(output_dir=tmp)
            fresh = {name: hashlib.sha256((Path(tmp) / name).read_bytes()).hexdigest()
                     for name in ("fraud_test_scored.csv", "fraud_kpi_summary.csv")}
        existing = {name: hashlib.sha256((ref.EXPORT_DIR / name).read_bytes()).hexdigest() for name in fresh}
        self.assertEqual(fresh, existing)


if __name__ == "__main__":
    unittest.main()
