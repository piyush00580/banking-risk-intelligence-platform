"""Phase 9.6 tests: Power BI credit dashboard reference values, Power Query/DAX definitions and theme.

Power BI Desktop cannot run in this environment, so these tests check what can be checked in
Python: the reference calculations every DAX measure is compared with, band/tier rules,
held-out population integrity, and the static consistency of the M, DAX, model and theme files.
"""
from __future__ import annotations

import hashlib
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
import build_powerbi_credit_reference as ref  # noqa: E402

PBI = ROOT / "docs" / "powerbi" / "credit_risk"
PQ = PBI / "power_query"
DAX_FILE = PBI / "dax" / "credit_measures.dax"
MODEL = json.loads((PBI / "model" / "semantic_model.json").read_text(encoding="utf-8"))
TOKENS = json.loads((ROOT / "docs" / "design" / "design_tokens.json").read_text(encoding="utf-8"))
THEME = json.loads((PBI / "theme" / "BRI_Ledger_theme.json").read_text(encoding="utf-8"))
M_BAND_KEYS = {"Income": "income_band", "Age": "age_band", "Employment": "employment_band",
               "LoanAmount": "loan_amount_band", "LoanToIncome": "lti_band", "InterestRate": "interest_band",
               "Score": "score_band"}
EXPORT_TO_FACT = {
    "person_age": "Applicant Age", "person_income": "Annual Income", "person_home_ownership": "Home Ownership Code",
    "person_emp_length": "Employment Length (Years)", "loan_intent": "Loan Purpose Code", "loan_grade": "Loan Grade",
    "loan_amnt": "Loan Amount", "loan_int_rate": "Interest Rate (%)", "loan_percent_income": "Loan-to-Income Ratio",
    "cb_person_default_on_file": "Prior Default Code", "cb_person_cred_hist_length": "Credit History (Years)",
    "loan_status": "Loan Status", "predicted_default_probability": "Predicted Default Probability",
    "predicted_class": "Predicted Class", "risk_tier": "Risk Tier", "model_partition": "Model Partition",
}


# ----------------------------------------------------------------------------- fixtures
def fixture_frame() -> pd.DataFrame:
    """Twelve synthetic loans: 8 held-out, 4 training. Values are made up for the tests only."""
    rows = [
        # p,    y, partition,        grade, intent,     home,      income, amount, rate,  emp
        (0.02, 0, "held_out_test", "A", "EDUCATION", "RENT", 20000, 4000, 7.5, 0.0),
        (0.10, 1, "held_out_test", "A", "MEDICAL", "OWN", 60000, 6000, np.nan, 2.0),
        (0.15, 0, "held_out_test", "B", "VENTURE", "MORTGAGE", 90000, 9000, 11.0, np.nan),
        (0.30, 1, "held_out_test", "C", "PERSONAL", "RENT", 45000, 12000, 13.9, 4.0),
        (0.449, 0, "held_out_test", "C", "EDUCATION", "RENT", 30000, 15000, 14.0, 6.0),
        (0.45, 1, "held_out_test", "D", "MEDICAL", "RENT", 25000, 20000, 17.0, 10.0),
        (0.90, 1, "held_out_test", "E", "DEBTCONSOLIDATION", "OTHER", 100000, 25000, 19.5, 12.0),
        (0.99, 0, "held_out_test", "G", "HOMEIMPROVEMENT", "OWN", 50000, 5000, np.nan, 1.0),
        (0.60, 1, "train_in_sample", "D", "MEDICAL", "RENT", 24000, 10000, 15.0, 3.0),
        (0.05, 0, "train_in_sample", "A", "VENTURE", "MORTGAGE", 150000, 8000, 6.0, 9.0),
        (0.20, 0, "train_in_sample", "B", "PERSONAL", "RENT", 70000, 3000, 10.0, 5.0),
        (0.80, 1, "train_in_sample", "F", "EDUCATION", "RENT", 35000, 14000, 21.0, 0.5),
    ]
    frame = pd.DataFrame(rows, columns=["predicted_default_probability", "loan_status", "model_partition", "loan_grade",
                                        "loan_intent", "person_home_ownership", "person_income", "loan_amnt",
                                        "loan_int_rate", "person_emp_length"])
    frame.insert(0, "credit_dataset_row_id", [f"fixture_{i:03d}" for i in range(len(frame))])
    frame["person_age"] = [22, 30, 41, 52, 60, 24, 35, 47, 28, 33, 26, 58]
    frame["loan_percent_income"] = (frame["loan_amnt"] / frame["person_income"]).round(2)
    frame["cb_person_default_on_file"] = ["N", "Y"] * 6
    frame["cb_person_cred_hist_length"] = 4
    frame["predicted_class"] = (frame["predicted_default_probability"] >= 0.45).astype(int)
    frame["risk_tier"] = frame["predicted_default_probability"].map(ref.expected_tier)
    return frame[ref.EXPORT_COLUMNS]


def fixture_metadata(frame: pd.DataFrame) -> tuple[dict, dict]:
    held = frame[frame["model_partition"] == "held_out_test"]
    m = ref.held_out_measures(held)
    saved = {"precision": round(m["HO Precision"], 4), "recall": round(m["HO Recall"], 4),
             "f1_score": round(m["HO F1 Score"], 4), "roc_auc": round(m["Recomputed ROC-AUC"], 4),
             "pr_auc": round(m["Recomputed PR-AUC (Average Precision)"], 4),
             "confusion_matrix": {"TP": m["HO True Positives"], "FP": m["HO False Positives"],
                                  "FN": m["HO False Negatives"], "TN": m["HO True Negatives"]}}
    model = {"model_name": "fixture", "model_version": "0",
             "decision_thresholds": {"selected_optimal_threshold": 0.45},
             "dataset_partitioning": {"total_records": 12, "train_records": 4, "test_records": 8},
             "test_set_metrics": {"selected_threshold_0_45": saved}}
    export = {"model": {"decision_threshold": 0.45}, "export": {"row_count": 12},
              "partitioning": {"held_out_test_rows": 8, "train_rows": 4}}
    return export, model


# ----------------------------------------------------------------------------- helpers for static files
def m_band_definitions() -> dict[str, dict]:
    text = (PQ / "01_Report_Band_Definitions.pq").read_text(encoding="utf-8")
    pattern = re.compile(r'(\w+) = \[Column = "([^"]+)", Band = "([^"]+)",\s*Edges = \{([^}]*)\},\s*Labels = \{([^}]*)\}\]', re.S)
    found = {}
    for key, column, band, edges, labels in pattern.findall(text):
        found[key] = {"column": column, "band": band,
                      "edges": [float(e) for e in edges.replace("\n", " ").split(",")],
                      "labels": re.findall(r'"([^"]+)"', labels)}
    return found


def dax_measures() -> dict[str, dict]:
    text = DAX_FILE.read_text(encoding="utf-8")
    define = text.split("// VALIDATION QUERIES")[0]
    blocks = re.split(r"\n(?=    /// )", define)
    measures = {}
    for block in blocks:
        head = re.match(r"    /// ([^|]+)\|([^|]+)\|(.*)\n    MEASURE 'Credit Measures'\[([^\]]+)\] =\n(.*)", block, re.S)
        if head:
            folder, fmt, description, name, body = (s.strip() for s in head.groups())
            if name in measures:
                raise AssertionError(f"Duplicate measure {name}")
            measures[name] = {"folder": folder, "format": fmt, "description": description, "body": body}
    return measures


def strip_strings_and_comments(dax: str) -> str:
    dax = re.sub(r'"[^"]*"', '""', dax)
    return re.sub(r"(//|--)[^\n]*", "", dax)


# Held-out measures that count fact rows directly (aggregate) and those that keep a visual axis.
HO_BASE = {"HO Applicants", "HO Observed Defaults", "HO Mean Predicted Default Probability", "HO True Positives",
           "HO False Positives", "HO False Negatives", "HO True Negatives"}
HO_AXIS = {"HO Loans in Score Band", "HO Default Rate in Score Band"}


def connected_tables(model: dict) -> set[str]:
    """The fact table plus every table related to it: all of them can carry report filters into it."""
    tables = set()
    for rel in model["relationships"]:
        tables |= {rel["from"].split("[")[0], rel["to"].split("[")[0]}
    return tables


def classify_held_out(measures: dict) -> tuple[set, set, set]:
    """Base = reads fact rows with held_out_test; axis = base that also re-applies a visual axis; derived = other HO measures."""
    # The fixed held-out population is selected on the FACT column. "(Filtered)" segmentation measures
    # filter the Model Partition dimension instead and are meant to respond to slicers.
    reads_fact = {n for n, m in measures.items() if "'Credit Loans'[Model Partition] = \"held_out_test\"" in m["body"]}
    axis = {n for n in reads_fact if "ISINSCOPE" in measures[n]["body"]}
    derived = {n for n, m in measures.items() if n.startswith("HO ") and m["folder"] == "Model Performance"} - reads_fact
    return reads_fact - axis, axis, derived


def held_out_isolation_gaps(measures: dict, model: dict) -> dict[str, set]:
    """For each base/axis held-out measure, the connected tables it fails to REMOVEFILTERS from."""
    base, axis, _ = classify_held_out(measures)
    gaps = {}
    for name in base | axis:
        cleared = set(re.findall(r"REMOVEFILTERS \( '([^']+)' \)", measures[name]["body"]))
        missing = connected_tables(model) - cleared
        if missing:
            gaps[name] = missing
    return gaps


def page_filter_notice_gaps(body: str, model: dict) -> set:
    return connected_tables(model) - set(re.findall(r"ISFILTERED \( '([^']+)' \)", body))


def m_table_columns(text: str) -> list[str]:
    match = re.search(r"type table \[(.*?)\]", text, re.S)
    return re.findall(r'#"([^"]+)" =', match.group(1)) if match else []


def m_queries(path: Path) -> dict[str, str]:
    parts = re.split(r"// Query: ", path.read_text(encoding="utf-8"))
    return {p.split("  ")[0].split("\n")[0].strip(): p for p in parts[1:]}


# ============================================================================= reference calculations
class BandAndTierRuleTests(unittest.TestCase):
    def test_band_edges_belong_to_the_upper_band_and_missing_is_not_zero(self):
        income = ref.BANDS["income_band"]
        self.assertEqual(ref.band_label(24999.99, income["edges"], income["labels"]), "Under 25k")
        self.assertEqual(ref.band_label(25000, income["edges"], income["labels"]), "25k-<50k")
        self.assertEqual(ref.band_label(100000, income["edges"], income["labels"]), "100k+")
        rate = ref.BANDS["interest_band"]
        self.assertEqual(ref.band_label(float("nan"), rate["edges"], rate["labels"]), ref.NOT_RECORDED)
        self.assertEqual(ref.band_label(None, rate["edges"], rate["labels"]), ref.NOT_RECORDED)
        self.assertEqual(ref.band_label(0, rate["edges"], rate["labels"]), "Under 8%", "a real 0 is a value, not missing")

    def test_tier_rules_are_the_established_ones(self):
        self.assertEqual(ref.expected_tier(0.1499), "Tier 1 (Prime)")
        self.assertEqual(ref.expected_tier(0.15), "Tier 2 (Moderate)")
        self.assertEqual(ref.expected_tier(0.4499), "Tier 2 (Moderate)")
        self.assertEqual(ref.expected_tier(0.45), "Tier 3 (High Default Risk)")
        self.assertEqual(ref.EXPECTED_THRESHOLD, 0.45)

    def test_every_score_band_lies_inside_one_tier(self):
        spec = ref.BANDS["score_band"]
        self.assertEqual(len(spec["labels"]), len(spec["edges"]) + 1)
        self.assertIn(0.15, spec["edges"])
        self.assertIn(0.45, spec["edges"])
        for i, label in enumerate(spec["labels"]):
            lower = 0.0 if i == 0 else spec["edges"][i - 1]
            upper = 1.0 if i == len(spec["edges"]) else spec["edges"][i]
            probe = np.linspace(lower, upper, 50, endpoint=False)
            self.assertEqual({ref.expected_tier(p) for p in probe}, {ref.tier_of_score_band(label)}, label)
            self.assertEqual({ref.band_label(p, spec["edges"], spec["labels"]) for p in probe}, {label})
        self.assertEqual(ref.band_label(1.0, spec["edges"], spec["labels"]), "0.95-1.00")


class ReferenceCalculationTests(unittest.TestCase):
    def setUp(self):
        self.frame = fixture_frame()
        self.export_meta, self.model_meta = fixture_metadata(self.frame)

    def test_portfolio_kpis_use_correct_denominators_and_skip_missing_values(self):
        kpi = ref.portfolio_measures(self.frame)
        self.assertEqual(kpi["Total Loans"], 12)
        self.assertEqual(kpi["Defaulted Loans"] + kpi["Non-defaulted Loans"], 12)
        self.assertEqual(kpi["Defaulted Loans"], 6)
        self.assertAlmostEqual(kpi["Default Rate"], 6 / 12)
        self.assertEqual(kpi["Total Loan Amount"], self.frame["loan_amnt"].sum())
        self.assertAlmostEqual(kpi["Average Loan Amount"], self.frame["loan_amnt"].sum() / 12)
        recorded = self.frame["loan_int_rate"].dropna()
        self.assertEqual(kpi["Loans with Interest Rate"], 10)
        self.assertAlmostEqual(kpi["Average Interest Rate"], recorded.mean() / 100)
        self.assertNotAlmostEqual(kpi["Average Interest Rate"], self.frame["loan_int_rate"].fillna(0).mean() / 100,
                                  msg="missing rates must not be averaged as zero")
        self.assertAlmostEqual(kpi["Interest Rate Coverage"], 10 / 12)

    def test_zero_default_segment_is_zero_percent_and_empty_segment_is_none(self):
        no_defaults = self.frame[self.frame["loan_status"] == 0]
        self.assertEqual(ref.portfolio_measures(no_defaults)["Default Rate"], 0)
        empty = ref.portfolio_measures(self.frame.iloc[0:0])
        self.assertIsNone(empty["Default Rate"])
        self.assertIsNone(empty["Average Interest Rate"])

    def test_breakdowns_cover_every_row_and_shares_sum_to_one(self):
        banded = ref.add_report_bands(self.frame)
        for column, order in (("loan_grade", ref.GRADES), ("employment_band", [*ref.BANDS["employment_band"]["labels"], ref.NOT_RECORDED])):
            rows = ref.breakdown(banded, column, order)
            self.assertEqual(sum(r["Total Loans"] for r in rows), 12)
            self.assertAlmostEqual(sum(r["Share of Loans"] for r in rows), 1.0)
            self.assertAlmostEqual(sum(r["Share of Loan Amount"] for r in rows), 1.0)
        employment = {r["key"]: r for r in ref.breakdown(banded, "employment_band", [*ref.BANDS["employment_band"]["labels"], ref.NOT_RECORDED])}
        self.assertEqual(employment[ref.NOT_RECORDED]["Total Loans"], 1)
        self.assertEqual(employment["Under 1 year"]["Total Loans"], 2)

    def test_held_out_metrics_use_only_held_out_rows(self):
        held = self.frame[self.frame["model_partition"] == "held_out_test"]
        m = ref.held_out_measures(held)
        self.assertEqual(m["HO Applicants"], 8)
        self.assertEqual((m["HO True Positives"], m["HO False Positives"], m["HO False Negatives"], m["HO True Negatives"]), (2, 1, 2, 3))
        self.assertAlmostEqual(m["HO Precision"], 2 / 3)
        self.assertAlmostEqual(m["HO Recall"], 2 / 4)
        self.assertAlmostEqual(m["HO F1 Score"], 2 * (2 / 3) * 0.5 / (2 / 3 + 0.5))
        with self.assertRaises(ref.ReferenceIntegrityError):
            ref.held_out_measures(self.frame)  # training rows must never feed held-out metrics

    def test_reference_separates_populations(self):
        result = ref.build_reference(self.frame, self.export_meta, self.model_meta)
        pops = result["populations"]
        self.assertEqual((pops["portfolio_all_cleaned_rows"], pops["train_in_sample_rows"], pops["held_out_test_rows"]), (12, 4, 8))
        self.assertEqual(result["held_out_model_performance"]["HO Applicants"], 8)
        self.assertEqual(sum(b["HO Loans"] for b in result["held_out_model_performance"]["score_bands_0_05"]), 8)
        by_partition = result["segmentation"]["risk_tier_by_partition"]
        self.assertEqual(sum(r["Total Loans"] for r in by_partition if r["model_partition"] == "held_out_test"), 8)
        self.assertNotIn("fixture_", json.dumps(result), "no row identifiers in the reference output")

    def test_rejects_inconsistent_exports(self):
        cases = {}
        changed = self.frame.copy(); changed.loc[0, "risk_tier"] = "Tier 3 (High Default Risk)"; cases["tier"] = changed
        changed = self.frame.copy(); changed.loc[4, "predicted_class"] = 1; cases["class"] = changed
        changed = self.frame.copy(); changed.loc[0, "model_partition"] = "train_in_sample"; cases["partition count"] = changed
        changed = self.frame.copy(); changed.loc[0, "loan_grade"] = "Z"; cases["unknown grade"] = changed
        changed = self.frame.copy(); changed.loc[0, "loan_amnt"] = np.nan; cases["unexpected null"] = changed
        changed = self.frame.copy(); changed.loc[1, "credit_dataset_row_id"] = "fixture_000"; cases["duplicate id"] = changed
        for name, frame in cases.items():
            with self.subTest(name), self.assertRaises(ref.ReferenceIntegrityError):
                ref.build_reference(frame, self.export_meta, self.model_meta)

    def test_rejects_changed_threshold_and_mismatched_metadata_metrics(self):
        model = json.loads(json.dumps(self.model_meta))
        model["decision_thresholds"]["selected_optimal_threshold"] = 0.5
        with self.assertRaises(ref.ReferenceIntegrityError):
            ref.build_reference(self.frame, self.export_meta, model)
        model = json.loads(json.dumps(self.model_meta))
        model["test_set_metrics"]["selected_threshold_0_45"]["recall"] = 0.9
        with self.assertRaises(ref.ReferenceIntegrityError):
            ref.build_reference(self.frame, self.export_meta, model)
        model = json.loads(json.dumps(self.model_meta))
        model["test_set_metrics"]["selected_threshold_0_45"]["confusion_matrix"]["TP"] = 99
        with self.assertRaises(ref.ReferenceIntegrityError):
            ref.build_reference(self.frame, self.export_meta, model)

    def test_filter_scenarios_change_portfolio_but_never_held_out_figures(self):
        banded = ref.add_report_bands(self.frame)
        held = ref.held_out_measures(banded[banded["model_partition"] == "held_out_test"])
        rows = ref.filter_isolation_scenarios(banded, held)
        self.assertEqual([r["Scenario"] for r in rows], list(ref.FILTER_SCENARIOS))
        self.assertEqual(rows[0]["Portfolio Loans (control, must change)"], 12)
        self.assertTrue(all(r["Portfolio Loans (control, must change)"] < 12 for r in rows[1:]))
        for r in rows:
            for key in ref.HELD_OUT_AGGREGATES:
                self.assertEqual(r[key], held[key], f"{r['Scenario']}: {key}")
        with self.assertRaises(ref.ReferenceIntegrityError):
            no_op = dict(ref.FILTER_SCENARIOS, **{"Loan Grade D": lambda d: pd.Series(True, index=d.index)})
            with unittest.mock.patch.object(ref, "FILTER_SCENARIOS", no_op):
                ref.filter_isolation_scenarios(banded, held)

    def test_load_export_reads_empty_fields_as_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.csv"
            path.write_text("a,loan_int_rate,person_emp_length\n1,,3\n2,11.5,\n", encoding="utf-8")
            frame = ref.load_export(path)
        self.assertTrue(math.isnan(frame.loc[0, "loan_int_rate"]))
        self.assertTrue(math.isnan(frame.loc[1, "person_emp_length"]))
        self.assertEqual(frame["loan_int_rate"].dropna().tolist(), [11.5])


# ============================================================================= Power Query / model / DAX consistency
class PowerQueryDefinitionTests(unittest.TestCase):
    def test_m_band_definitions_match_python_reference(self):
        m = m_band_definitions()
        self.assertEqual(set(m), set(M_BAND_KEYS))
        fact_columns = MODEL["tables"]["Credit Loans"]["columns"]
        for m_key, py_key in M_BAND_KEYS.items():
            with self.subTest(m_key):
                py = ref.BANDS[py_key]
                self.assertEqual(m[m_key]["edges"], [float(e) for e in py["edges"]])
                self.assertEqual(m[m_key]["labels"], py["labels"])
                self.assertEqual(m[m_key]["column"], EXPORT_TO_FACT[py["column"]])
                self.assertIn(m[m_key]["column"], fact_columns)
                self.assertIn(m[m_key]["band"], fact_columns)
                self.assertIn(m[m_key]["band"], MODEL["tables"], "each band has a dimension table")

    def test_fact_query_reads_every_export_column_and_renames_to_the_model(self):
        text = (PQ / "04_Credit_Loans.pq").read_text(encoding="utf-8")
        expected = re.search(r"ExpectedColumns = \{(.*?)\}", text, re.S).group(1)
        self.assertEqual(re.findall(r'"([^"]+)"', expected), ref.EXPORT_COLUMNS)
        renames = dict(re.findall(r'\{"(\w+)", "([^"]+)"\}', re.search(r"Renamed = Table.RenameColumns\(Typed, \{(.*?)\}\)", text, re.S).group(1)))
        self.assertEqual(renames, EXPORT_TO_FACT)
        band_columns = {d["band"] for d in m_band_definitions().values()}
        self.assertEqual(set(renames.values()) | band_columns, set(MODEL["tables"]["Credit Loans"]["columns"]))
        self.assertIn('Table.RemoveColumns(SchemaChecked, {"credit_dataset_row_id"})', text, "row identifier is not loaded")
        self.assertIn('Table.ReplaceValue(WithoutRowId, "", null', text, "blanks become null before typing")
        self.assertIn('"en-US"', text, "types are culture-invariant")
        for guard in ("ClassViolations", "TierViolations", "Partition mismatch"):
            self.assertIn(guard, text)

    def test_dimension_queries_match_model_columns(self):
        files = {**m_queries(PQ / "09_Dim_Categories.pq"), **m_queries(PQ / "10_Helper_Tables.pq")}
        for name in ("Loan Grade", "Loan Purpose", "Home Ownership", "Prior Default", "Loan Outcome", "Model Partition",
                     "Confusion Matrix Layout", "Credit Measures"):
            with self.subTest(name):
                self.assertEqual(m_table_columns(files[name]), list(MODEL["tables"][name]["columns"]))
        for name, path in (("Risk Tier", "08_Dim_RiskTier.pq"), ("Score Band", "07_Dim_ScoreBand.pq"),
                           ("Credit Model Info", "02_Credit_Model_Info.pq"), ("Credit Model Metrics", "03_Credit_Model_Metrics.pq")):
            with self.subTest(name):
                self.assertEqual(m_table_columns((PQ / path).read_text(encoding="utf-8")), list(MODEL["tables"][name]["columns"]))
        for band in ("Income Band", "Age Band", "Employment Band", "Loan Amount Band", "Loan-to-Income Band", "Interest Rate Band"):
            self.assertEqual(list(MODEL["tables"][band]["columns"]), [band, "Band Order"])

    def test_category_dimensions_cover_reference_codes(self):
        cats = m_queries(PQ / "09_Dim_Categories.pq")
        self.assertEqual(re.findall(r'\{"([A-G])", \d\}', cats["Loan Grade"]), list(ref.GRADES))
        self.assertEqual(set(re.findall(r'\{"([A-Z]+)", "', cats["Loan Purpose"])), set(ref.PURPOSE_LABELS))
        self.assertEqual(set(re.findall(r'\{"([A-Z]+)", "', cats["Home Ownership"])), set(ref.HOME_OWNERSHIP_LABELS))
        self.assertEqual(set(re.findall(r'\{"(\w+)", "', cats["Model Partition"])), {ref.HELD_OUT, ref.IN_SAMPLE})

    def test_risk_tier_dimension_uses_saved_threshold_and_established_rules(self):
        text = (PQ / "08_Dim_RiskTier.pq").read_text(encoding="utf-8")
        self.assertIn('Threshold = #"Credit Model Info"{0}[Decision Threshold]', text)
        self.assertIn("Tier1Upper = 0.15", text)
        self.assertEqual(re.findall(r'\{"(Tier \d \([^)]+\))"', text), list(ref.TIERS))
        info = (PQ / "02_Credit_Model_Info.pq").read_text(encoding="utf-8")
        self.assertIn("if Selected <> 0.45 then", info, "refresh fails if the saved threshold changes")

    def test_relationships_reference_existing_columns_and_point_to_dimensions(self):
        for rel in MODEL["relationships"]:
            for end in ("from", "to"):
                table, column = re.match(r"(.+)\[(.+)\]", rel[end]).groups()
                self.assertIn(column, MODEL["tables"][table]["columns"], rel[end])
            self.assertTrue(rel["from"].startswith("Credit Loans["))
            self.assertEqual(MODEL["tables"][rel["to"].split("[")[0]]["role"], "dimension")
        for table, spec in MODEL["tables"].items():
            if spec["role"] == "disconnected":
                self.assertFalse(any(table in r["from"] or table in r["to"] for r in MODEL["relationships"]))

    def test_no_fraud_source_in_credit_report_assets(self):
        for path in [*PQ.glob("*.pq"), DAX_FILE, PBI / "model" / "semantic_model.json"]:
            code = path.read_text(encoding="utf-8").lower()
            for token in ("fraud_test_scored", "fraud_kpi_summary", "fraud_dataset_metadata", "fraud_detection"):
                self.assertNotIn(token, code, f"{path.name} references fraud data")


class DaxMeasureDefinitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.measures = dax_measures()

    def test_required_measures_exist_once_with_folder_and_format(self):
        required = [
            "Total Loans", "Total Loan Amount", "Average Loan Amount", "Defaulted Loans", "Non-defaulted Loans",
            "Default Rate", "Average Interest Rate", "Average Annual Income", "Average Loan-to-Income Ratio",
            "Tier 1 Share", "Tier 2 Share", "Tier 3 Share", "Tier 1 Default Rate", "Tier 2 Default Rate",
            "Tier 3 Default Rate", "HO Precision", "HO Recall", "HO F1 Score", "HO ROC-AUC", "HO PR-AUC",
        ]
        for name in required:
            self.assertIn(name, self.measures)
        text = DAX_FILE.read_text(encoding="utf-8").split("// VALIDATION QUERIES")[0]
        self.assertEqual(len(re.findall(r"MEASURE 'Credit Measures'\[", text)), len(self.measures),
                         "every MEASURE has a /// folder | format | description line")
        folders = {"Portfolio", "Risk Analysis", "Segmentation", "Model Performance", "Checks & Labels"}
        for name, m in self.measures.items():
            self.assertIn(m["folder"], folders, name)
            self.assertTrue(m["format"] and m["description"], name)

    def test_references_resolve_to_measures_or_model_columns(self):
        for name, m in self.measures.items():
            code = strip_strings_and_comments(m["body"])
            for table, column in re.findall(r"'([^']+)'\[([^\]]+)\]", code):
                with self.subTest(measure=name, ref=f"{table}[{column}]"):
                    self.assertIn(table, MODEL["tables"])
                    self.assertIn(column, MODEL["tables"][table]["columns"])
            bare = re.findall(r"(?<!')\[([^\]]+)\]", re.sub(r"'[^']+'\[[^\]]+\]", "", code))
            for measure in bare:
                self.assertIn(measure, self.measures, f"{name} references unknown measure [{measure}]")
            for table in re.findall(r"(?:REMOVEFILTERS|ALL|ALLSELECTED|ISFILTERED) \( '([^']+)' \)", code):
                self.assertIn(table, MODEL["tables"], name)

    def test_ratios_use_divide_and_no_raw_division_operator(self):
        for name, m in self.measures.items():
            code = strip_strings_and_comments(m["body"])
            self.assertNotIn("/", code, f"{name} uses '/', use DIVIDE")

    def test_connected_tables_are_the_fact_and_its_fourteen_dimensions(self):
        self.assertEqual(connected_tables(MODEL), {
            "Credit Loans", "Loan Grade", "Loan Purpose", "Home Ownership", "Prior Default", "Loan Outcome",
            "Model Partition", "Risk Tier", "Income Band", "Age Band", "Employment Band", "Loan Amount Band",
            "Loan-to-Income Band", "Interest Rate Band", "Score Band"})

    def test_held_out_measures_are_classified_and_use_test_rows_only(self):
        base, axis, derived = classify_held_out(self.measures)
        self.assertEqual(base, HO_BASE)
        self.assertEqual(axis, HO_AXIS)
        for name in base | axis:
            body = self.measures[name]["body"]
            self.assertEqual(self.measures[name]["folder"], "Model Performance", name)
            self.assertIn("'Credit Loans'[Model Partition] = \"held_out_test\"", body, name)
        for name, m in self.measures.items():
            if name.startswith("HO "):
                expected_folder = "Checks & Labels" if name.endswith(" Check") else "Model Performance"
                self.assertEqual(m["folder"], expected_folder, name)
                self.assertNotIn("train_in_sample", m["body"], name)
        for name in ("HO ROC-AUC", "HO PR-AUC"):
            self.assertIn('"selected_threshold_0_45"', self.measures[name]["body"])
        portfolio = [n for n, m in self.measures.items() if m["folder"] in {"Portfolio", "Risk Analysis"}]
        for name in portfolio:
            self.assertNotIn("REMOVEFILTERS", self.measures[name]["body"], f"{name} must respond to filters")

    def test_every_held_out_base_and_axis_measure_clears_every_connected_table(self):
        self.assertEqual(held_out_isolation_gaps(self.measures, MODEL), {})

    def test_regression_new_dimension_missing_from_held_out_isolation_is_detected(self):
        extended = json.loads(json.dumps(MODEL))
        extended["tables"]["Branch Region"] = {"role": "dimension", "columns": {"Branch Region": "Text"}}
        extended["tables"]["Credit Loans"]["columns"]["Branch Region"] = "Text"
        extended["relationships"].append({"from": "Credit Loans[Branch Region]", "to": "Branch Region[Branch Region]"})
        gaps = held_out_isolation_gaps(self.measures, extended)
        self.assertEqual(set(gaps), HO_BASE | HO_AXIS)
        self.assertTrue(all(missing == {"Branch Region"} for missing in gaps.values()))
        self.assertEqual(page_filter_notice_gaps(self.measures["Page Filter Notice"]["body"], extended), {"Branch Region"})

    def test_derived_held_out_measures_only_combine_isolated_measures(self):
        _base, _axis, derived = classify_held_out(self.measures)
        isolated = HO_BASE | HO_AXIS | derived | {"Decision Threshold", "Saved Metric Value"}
        for name in derived:
            code = strip_strings_and_comments(self.measures[name]["body"])
            for table in re.findall(r"'([^']+)'", code):
                self.assertNotIn(table, connected_tables(MODEL), f"{name} reads connected table {table}")
            for ref_name in re.findall(r"(?<!')\[([^\]]+)\]", re.sub(r"'[^']+'\[[^\]]+\]", "", code)):
                self.assertIn(ref_name, isolated, f"{name} depends on non-isolated measure [{ref_name}]")

    def test_axis_measures_preserve_only_their_own_visual_axis(self):
        allowed_axis = {"Score Band", "Risk Tier", "Loan Status"}
        for name in HO_AXIS:
            code = strip_strings_and_comments(self.measures[name]["body"])
            self.assertNotRegex(code, r"VALUES \(", f"{name} must not capture slicer context with VALUES")
            self.assertNotIn("KEEPFILTERS", code, name)
            reapplied = set(re.findall(r"FILTER \( ALL \( 'Credit Loans'\[([^\]]+)\] \)", code))
            self.assertEqual(reapplied, allowed_axis, name)
            for scope in ("ISINSCOPE ( 'Score Band'[Score Band] )", "ISINSCOPE ( 'Risk Tier'[Risk Tier] )",
                          "ISINSCOPE ( 'Risk Tier'[Tier Short Name] )", "ISINSCOPE ( 'Loan Outcome'[Outcome] )",
                          "ISINSCOPE ( 'Loan Outcome'[Loan Status] )"):
                self.assertIn(scope, code, name)
            for column in allowed_axis:
                self.assertRegex(code, rf"NOT \w+InScope \|\| 'Credit Loans'\[{column}\] = Axis\w+",
                                 f"{name}: {column} must only be re-applied when in scope")

    def test_confusion_measures_keep_layout_context_and_use_isolated_counts(self):
        body = self.measures["HO Confusion Count"]["body"]
        self.assertIn("SELECTEDVALUE ( 'Confusion Matrix Layout'[Cell] )", body)
        self.assertNotIn("REMOVEFILTERS ( 'Confusion Matrix Layout' )", DAX_FILE.read_text(encoding="utf-8"))
        for count in ("HO True Positives", "HO False Positives", "HO False Negatives", "HO True Negatives"):
            self.assertIn(f"[{count}]", body)
            self.assertIn(count, HO_BASE)

    def test_page_filter_notice_covers_every_connected_table(self):
        self.assertEqual(page_filter_notice_gaps(self.measures["Page Filter Notice"]["body"], MODEL), set())

    def test_validation_query_simulates_required_filters(self):
        text = DAX_FILE.read_text(encoding="utf-8").split("// VALIDATION QUERIES")[1]
        q3 = text[text.index("// 3. Held-out filter isolation"):text.index("// 4. Built-in checks")]
        self.assertEqual(re.findall(r'"Scenario", "([^"]+)"', q3), list(ref.FILTER_SCENARIOS))
        for table, column in re.findall(r"TREATAS \( \{[^}]*\}, '([^']+)'\[([^\]]+)\] \)", text):
            self.assertIn(column, MODEL["tables"][table]["columns"])
        for required in ("'Loan Grade'[Loan Grade]", "'Home Ownership'[Home Ownership Code]", "'Income Band'[Income Band]",
                         "'Risk Tier'[Tier Short Name]", "'Model Partition'[Model Partition Key]",
                         "'Score Band'[Score Band]", "'Loan Outcome'[Loan Status]"):
            self.assertIn(required, q3)
        for column in ("HO Applicants", "HO TP", "HO FP", "HO FN", "HO TN", "HO Precision", "HO Recall", "HO F1"):
            self.assertEqual(q3.count(f'"{column}",'), len(ref.FILTER_SCENARIOS), column)
        q5 = text[text.index("// 5. Held-out score distribution"):]
        self.assertEqual(q5.count("ROLLUPADDISSUBTOTAL"), 3)
        self.assertIn("TREATAS ( { \"Tier 3\" }, 'Risk Tier'[Tier Short Name] )", q5)

    def test_default_rate_denominator_is_labelled_loans(self):
        self.assertIn("DIVIDE ( COALESCE ( [Defaulted Loans], 0 ), [Labelled Loans] )", self.measures["Default Rate"]["body"])
        self.assertIn("COUNT ( 'Credit Loans'[Loan Status] )", self.measures["Labelled Loans"]["body"])
        self.assertIn("AVERAGE ( 'Credit Loans'[Interest Rate (%)] )", self.measures["Average Interest Rate"]["body"])

    def test_no_composite_or_fraud_logic(self):
        for name, m in self.measures.items():
            code = strip_strings_and_comments(m["body"]).lower()
            self.assertNotIn("fraud", code, name)
            self.assertNotIn("composite", name.lower())

    def test_measures_documented(self):
        doc = (PBI / "DAX_MEASURES.md").read_text(encoding="utf-8")
        for name, m in self.measures.items():
            self.assertIn(f"`{name}`", doc, f"{name} missing from DAX_MEASURES.md")

    def test_tier_colours_match_design_tokens(self):
        tiers = TOKENS["color"]["data"]["riskTier"]
        body = self.measures["Score Band Colour"]["body"]
        self.assertEqual(re.findall(r"#[0-9A-F]{6}", body), [tiers["tier1"], tiers["tier2"], tiers["tier3"]])
        m_text = (PQ / "08_Dim_RiskTier.pq").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'"(#[0-9A-F]{6})"', m_text), [tiers["tier1"], tiers["tier2"], tiers["tier3"]])


class ThemeAndDesignTokenTests(unittest.TestCase):
    def test_theme_colours_come_from_design_tokens(self):
        def hexes(node):
            return {h.upper() for h in re.findall(r"#[0-9A-Fa-f]{6}", json.dumps(node))}
        token_colours = hexes(TOKENS["color"])
        self.assertTrue(hexes(THEME) <= token_colours, hexes(THEME) - token_colours)
        self.assertEqual(THEME["dataColors"], TOKENS["color"]["data"]["categorical"])
        self.assertEqual(THEME["background"], TOKENS["color"]["surface"]["paper"])
        self.assertEqual(THEME["foreground"], TOKENS["color"]["text"]["ink"])
        self.assertEqual(THEME["bad"], TOKENS["color"]["accent"]["riskRed"])

    def test_theme_has_required_structure_and_no_decorative_effects(self):
        for key in ("name", "dataColors", "background", "foreground", "tableAccent", "textClasses", "visualStyles"):
            self.assertIn(key, THEME)
        common = THEME["visualStyles"]["*"]["*"]
        self.assertEqual(common["dropShadow"], [{"show": False}])
        self.assertEqual(common["border"], [{"show": False}])
        self.assertEqual(THEME["textClasses"]["callout"]["fontFace"], TOKENS["typography"]["powerBi"]["display"])

    def test_text_tokens_meet_contrast_on_paper(self):
        def luminance(hex_colour):
            channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
            return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
        def contrast(a, b):
            hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
            return (hi + 0.05) / (lo + 0.05)
        paper = TOKENS["color"]["surface"]["paper"]
        for name, colour in TOKENS["color"]["text"].items():
            if name != "inkOnDark":
                self.assertGreaterEqual(contrast(colour, paper), 4.5, name)
        for name, colour in TOKENS["color"]["accent"].items():
            self.assertGreaterEqual(contrast(colour, paper), 4.5, name)


# ============================================================================= real export (skipped when local data is absent)
EXPORT_PRESENT = ref.SCORED_CSV.is_file() and ref.EXPORT_METADATA.is_file() and ref.MODEL_METADATA.is_file()


@unittest.skipUnless(EXPORT_PRESENT, "Phase 9.1 credit export not present locally")
class RealExportReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = ref._clean(ref.build_reference(
            ref.load_export(),
            json.loads(ref.EXPORT_METADATA.read_text(encoding="utf-8")),
            json.loads(ref.MODEL_METADATA.read_text(encoding="utf-8")),
        ))

    def test_committed_expected_values_are_reproducible(self):
        committed = json.loads(ref.OUTPUT.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(self.reference)), committed)

    def test_held_out_figures_match_saved_metadata_and_dashboard_snapshot(self):
        ho = self.reference["held_out_model_performance"]
        self.assertEqual((ho["HO Applicants"], ho["HO Observed Defaults"]), (6483, 1418))
        self.assertEqual((ho["HO True Positives"], ho["HO False Positives"], ho["HO False Negatives"], ho["HO True Negatives"]),
                         (1031, 48, 387, 5017))
        self.assertEqual(round(ho["HO Precision"], 4), 0.9555)
        self.assertEqual(round(ho["HO Recall"], 4), 0.7271)
        self.assertEqual(round(ho["HO F1 Score"], 4), 0.8258)
        self.assertEqual(round(ho["Recomputed ROC-AUC"], 4), 0.9409)
        self.assertEqual(round(ho["Recomputed PR-AUC (Average Precision)"], 4), 0.8955)
        snapshot_path = ROOT / "dashboard" / "public" / "data" / "credit_heldout.json"
        if snapshot_path.is_file():
            snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
            ho_tiers = {r["risk_tier"]: r["Total Loans"] for r in self.reference["segmentation"]["risk_tier_by_partition"]
                        if r["model_partition"] == "held_out_test"}
            self.assertEqual(ho_tiers, {t["tier"]: t["applications"] for t in snapshot["tier_distribution"]})
            self.assertEqual(snapshot["confusion_matrix"], {"TP": 1031, "FP": 48, "FN": 387, "TN": 5017})

    def test_filter_isolation_scenarios_expect_fixed_held_out_figures(self):
        rows = {r["Scenario"]: r for r in self.reference["held_out_filter_isolation"]}
        controls = {name: r["Portfolio Loans (control, must change)"] for name, r in rows.items()}
        self.assertEqual(controls, {"No filters": 32411, "Loan Grade D": 3620, "Rent home ownership": 16375,
                                    "Income band under 25k": 2225, "Tier 3": 5397, "Training partition": 25928,
                                    "Score band 0.95-1.00 + Default outcome": 3441,
                                    "Grade D + Rent + Tier 3 + annual income < 25,000": 179})
        for r in rows.values():
            self.assertEqual((r["HO Applicants"], r["HO True Positives"], r["HO False Positives"],
                              r["HO False Negatives"], r["HO True Negatives"]), (6483, 1031, 48, 387, 5017))
            self.assertEqual((round(r["HO Precision"], 4), round(r["HO Recall"], 4), round(r["HO F1 Score"], 4)),
                             (0.9555, 0.7271, 0.8258))
        bands = self.reference["held_out_model_performance"]["score_bands_0_05"]
        self.assertEqual(sum(b["HO Loans"] for b in bands), 6483)

    def test_populations_are_disjoint_and_portfolio_kpis_are_whole_export(self):
        pops = self.reference["populations"]
        self.assertEqual(pops["train_in_sample_rows"] + pops["held_out_test_rows"], pops["portfolio_all_cleaned_rows"])
        kpi = self.reference["portfolio_unfiltered"]
        self.assertEqual(kpi["Total Loans"], 32411)
        self.assertEqual(kpi["Defaulted Loans"] + kpi["Non-defaulted Loans"], 32411)
        self.assertEqual(self.reference["missing_values"], {"person_emp_length": 889, "loan_int_rate": 3094})
        self.assertEqual(kpi["Loans with Interest Rate"], 32411 - 3094)

    def test_reference_output_has_no_record_level_data(self):
        text = ref.OUTPUT.read_text(encoding="utf-8")
        self.assertNotIn("credit_benchmark_row", text)
        self.assertLess(len(text), 200_000)


REPRO_INPUTS = all(p.is_file() for p in (ROOT / "data" / "raw" / "credit_risk_dataset.csv",
                                          ROOT / "models" / "credit_risk_xgb.joblib", ref.MODEL_METADATA, ref.SCORED_CSV))


@unittest.skipUnless(REPRO_INPUTS, "raw credit dataset, model artifact or export not present locally")
class ExportReproducibilityTests(unittest.TestCase):
    def test_rerunning_the_phase_9_1_export_reproduces_the_dashboard_source_byte_for_byte(self):
        import contextlib
        import io
        from export_powerbi_credit_data import export_credit_data
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            export_credit_data(output_dir=tmp)
            fresh = hashlib.sha256((Path(tmp) / "credit_scored.csv").read_bytes()).hexdigest()
        existing = hashlib.sha256(ref.SCORED_CSV.read_bytes()).hexdigest()
        self.assertEqual(fresh, existing)


if __name__ == "__main__":
    unittest.main()
