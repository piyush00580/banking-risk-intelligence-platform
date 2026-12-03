"""Tests for dashboard/scripts/build_fraud_snapshot.py using synthetic fixture rows and the local export."""
from __future__ import annotations

import copy
import importlib.util
import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_fraud_snapshot", ROOT / "dashboard" / "scripts" / "build_fraud_snapshot.py")
builder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(builder)
COMMITTED_SNAPSHOT = ROOT / "dashboard" / "public" / "data" / "fraud_heldout.json"

# (score, observed class) fixture rows - synthetic, for aggregation logic only.
FIXTURE = [(0.0002, 0), (0.0005, 0), (0.004, 0), (0.03, 1), (0.08, 0), (0.12, 0), (0.30, 1),
           (0.35, 1), (0.60, 0), (0.75, 1), (0.95, 1), (1.0, 1), (0.0002, 1), (0.004, 0)]


def fixture_frame(rows=FIXTURE) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    records = []
    for index, (score, observed) in enumerate(rows):
        record = {"dataset_row_id": f"fraud_benchmark_test_row_{index:06d}", "Time": float(index * 10)}
        record.update({f"V{i}": float(rng.normal()) for i in range(1, 29)})
        record.update({"Amount": [0.0, 3.5, 12.0, 80.0, 400.0, 3000.0][index % 6], "Class": observed,
                       "fraud_probability": score, "predicted_class": int(score >= 0.35),
                       "risk_category": str(builder.expected_bands(np.array([score]), 0.35)[0]),
                       "decision_threshold": 0.35, "evaluation_partition": "held_out_test"})
        records.append(record)
    return pd.DataFrame(records)


def metadata_for(frame: pd.DataFrame):
    actual = frame["Class"].to_numpy()
    model = {"model_name": "Fraud Detection XGBoost Champion", "model_version": "1.0.0", "decision_threshold": 0.35,
             "feature_engineering": {"raw_feature_names_in_order": list(builder.RAW_FEATURES)},
             "dataset": {"test_rows": len(frame), "test_fraud_rows": int(actual.sum())}}
    export = {"dataset_name": "fixture", "model": {"decision_threshold": 0.35},
              "export": {"scored_row_count": len(frame),
                         "kpi_metrics": builder.classification_metrics(actual, frame["fraud_probability"].to_numpy(), 0.35)},
              "limitations": ["Fixture limitation."]}
    return export, model


class FraudSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.frame = fixture_frame()
        self.export, self.model = metadata_for(self.frame)

    def build(self, frame=None, export=None, model=None):
        return builder.build_fraud_snapshot(self.frame if frame is None else frame,
                                            self.export if export is None else export,
                                            self.model if model is None else model)

    def test_metrics_are_recomputed_independently(self):
        snapshot = self.build()
        # Hand-counted from FIXTURE at threshold 0.35.
        self.assertEqual(snapshot["confusion_matrix"], {"TP": 4, "FP": 1, "FN": 3, "TN": 6})
        self.assertAlmostEqual(snapshot["metrics"]["precision"], 4 / 5)
        self.assertAlmostEqual(snapshot["metrics"]["recall"], 4 / 7)
        self.assertAlmostEqual(snapshot["metrics"]["fraud_prevalence"], 7 / 14)
        self.assertEqual(snapshot["transactions"], 14)

    def test_bands_histograms_and_privacy(self):
        snapshot = self.build()
        bands = {row["key"]: row for row in snapshot["risk_bands"]}
        self.assertEqual({k: bands[k]["transactions"] for k in bands}, {"low": 7, "moderate": 2, "high": 2, "very_high": 3})
        self.assertEqual(bands["very_high"]["observed_fraud"], 3)
        self.assertEqual([b["label"] for b in snapshot["risk_bands"]], ["Low", "Moderate", "High", "Very High"])
        self.assertEqual(sum(b["transactions"] for b in snapshot["score_distribution"]), 14)
        self.assertEqual(snapshot["score_distribution"][-1]["transactions"], 2, "score 1.0 belongs to the last bin")
        bins = snapshot["amount_analysis"]["bins"]
        self.assertEqual(sum(b["transactions"] for b in bins), 14)
        self.assertIsNone(bins[-1]["upper_bound"], "the largest amount bin is open-ended")
        self.assertEqual(snapshot["amount_analysis"]["by_class"]["fraud"]["count"], 7)
        self.assertEqual(len(snapshot["feature_reference"]), 30)
        text = json.dumps(snapshot, allow_nan=False)
        self.assertNotIn("fraud_benchmark_test_row", text)

    def test_curves_reproduce_auc_with_ties(self):
        snapshot = self.build()
        actual = self.frame["Class"].to_numpy()
        scores = self.frame["fraud_probability"].to_numpy()
        pr, pr_area = builder.precision_recall_points(actual, scores)
        roc, roc_area = builder.roc_points(actual, scores)
        self.assertAlmostEqual(pr_area, average_precision_score(actual, scores), places=12)
        self.assertAlmostEqual(roc_area, roc_auc_score(actual, scores), places=12)
        self.assertEqual(roc[0], {"fpr": 0.0, "tpr": 0.0})
        self.assertEqual(roc[-1], {"fpr": 1.0, "tpr": 1.0})
        self.assertEqual(snapshot["curves"]["operating_point"]["threshold"], 0.35)

    def test_rejects_threshold_changes(self):
        model = copy.deepcopy(self.model); model["decision_threshold"] = 0.5
        with self.assertRaises(builder.SnapshotIntegrityError):
            self.build(model=model)
        export = copy.deepcopy(self.export); export["model"]["decision_threshold"] = 0.3
        with self.assertRaises(builder.SnapshotIntegrityError):
            self.build(export=export)
        frame = self.frame.copy(); frame.loc[0, "decision_threshold"] = 0.5
        with self.assertRaises(builder.SnapshotIntegrityError):
            self.build(frame=frame)

    def test_rejects_inconsistent_rows(self):
        cases = []
        frame = self.frame.copy(); frame.loc[7, "predicted_class"] = 0; cases.append(frame)        # 0.35 must be class 1
        frame = self.frame.copy(); frame.loc[9, "risk_category"] = "high"; cases.append(frame)     # 0.75 is very_high
        frame = self.frame.copy(); frame.loc[0, "evaluation_partition"] = "train"; cases.append(frame)
        frame = self.frame.copy(); frame.loc[0, "Class"] = 2; cases.append(frame)
        frame = self.frame.copy(); frame.loc[0, "V5"] = np.nan; cases.append(frame)
        cases.append(self.frame.drop(columns=["Amount"]))
        for frame in cases:
            with self.assertRaises(builder.SnapshotIntegrityError):
                self.build(frame=frame)

    def test_rejects_metadata_disagreement(self):
        export = copy.deepcopy(self.export); export["export"]["kpi_metrics"]["test_true_positives"] = 5
        with self.assertRaises(builder.SnapshotIntegrityError):
            self.build(export=export)
        export = copy.deepcopy(self.export); export["export"]["kpi_metrics"]["test_roc_auc"] += 0.01
        with self.assertRaises(builder.SnapshotIntegrityError):
            self.build(export=export)
        model = copy.deepcopy(self.model); model["dataset"]["test_rows"] = 56746
        with self.assertRaises(builder.SnapshotIntegrityError):
            self.build(model=model)
        model = copy.deepcopy(self.model); model["dataset"]["test_fraud_rows"] = 95
        with self.assertRaises(builder.SnapshotIntegrityError):
            self.build(model=model)

    @unittest.skipUnless(builder.SCORED_CSV.is_file() and builder.ARTIFACT.is_file(), "local Phase 9.1 fraud export not available")
    def test_real_export_reproduces_phase_9_1_kpis_and_explains_packaged_model(self):
        frame = pd.read_csv(builder.SCORED_CSV)
        export = json.loads(builder.EXPORT_METADATA.read_text(encoding="utf-8"))
        model = json.loads(builder.MODEL_METADATA.read_text(encoding="utf-8"))
        snapshot = builder.build_fraud_snapshot(frame, export, model)
        self.assertEqual((snapshot["transactions"], snapshot["fraud_transactions"]), (56746, 95))
        self.assertEqual(snapshot["confusion_matrix"], {"TP": 71, "FP": 2, "FN": 24, "TN": 56649})
        self.assertEqual(sum(b["transactions"] for b in snapshot["risk_bands"]), 56746)

        import sys
        sys.path.insert(0, str(ROOT / "src"))
        from fraud_inference import load_fraud_model
        notebook = builder.NOTEBOOK.read_text(encoding="utf-8") if builder.NOTEBOOK.is_file() else None
        explained = builder.explainability_summary(frame.head(3000), load_fraud_model(builder.ARTIFACT), notebook)
        self.assertTrue(explained["checks"]["packaged_model_reproduces_export_scores"])
        self.assertLess(explained["checks"]["shap_additivity_max_error"], 1e-3)
        self.assertEqual(explained["features_total"], 35)
        if notebook:
            self.assertEqual(explained["notebook_reference"]["top_features"][:5], ["V4", "V14", "V10", "V12", "V12_V11_interaction"])

    @unittest.skipUnless(builder.SCORED_CSV.is_file(), "local Phase 9.1 fraud export not available")
    def test_packaged_model_must_reproduce_export_scores(self):
        import sys
        sys.path.insert(0, str(ROOT / "src"))
        if not builder.ARTIFACT.is_file():
            self.skipTest("packaged fraud artifact not available")
        from fraud_inference import load_fraud_model
        frame = pd.read_csv(builder.SCORED_CSV, nrows=200)
        frame.loc[0, "fraud_probability"] = min(1.0, frame.loc[0, "fraud_probability"] + 0.01)
        with self.assertRaises(builder.SnapshotIntegrityError):
            builder.explainability_summary(frame, load_fraud_model(builder.ARTIFACT))


class CommittedFraudSnapshotTests(unittest.TestCase):
    """The committed aggregate must stay internally consistent and free of row-level data."""

    @classmethod
    def setUpClass(cls):
        if not COMMITTED_SNAPSHOT.is_file():
            raise unittest.SkipTest("fraud_heldout.json has not been generated")
        cls.text = COMMITTED_SNAPSHOT.read_text(encoding="utf-8")
        cls.snapshot = json.loads(cls.text)

    def test_consistency(self):
        s = self.snapshot
        self.assertEqual(s["population"], "held_out_test")
        self.assertEqual(s["model"]["decision_threshold"], 0.35)
        cm = s["confusion_matrix"]
        self.assertEqual(sum(cm.values()), s["transactions"])
        self.assertEqual(cm["TP"] + cm["FN"], s["fraud_transactions"])
        self.assertAlmostEqual(s["metrics"]["precision"], cm["TP"] / (cm["TP"] + cm["FP"]))
        self.assertAlmostEqual(s["metrics"]["recall"], cm["TP"] / (cm["TP"] + cm["FN"]))
        self.assertEqual(sum(b["transactions"] for b in s["risk_bands"]), s["transactions"])
        high = sum(b["transactions"] for b in s["risk_bands"] if b["key"] in ("high", "very_high"))
        self.assertEqual(high, cm["TP"] + cm["FP"], "high + very high bands are exactly the flagged transactions")
        self.assertEqual(sum(b["transactions"] for b in s["score_distribution"]), s["transactions"])
        self.assertEqual(sum(b["transactions"] for b in s["amount_analysis"]["bins"]), s["transactions"])
        self.assertNotIn("fraud_benchmark_test_row", self.text)
        self.assertNotIn("dataset_row_id", self.text)

    def test_matches_model_metadata(self):
        model = json.loads(builder.MODEL_METADATA.read_text(encoding="utf-8"))
        self.assertEqual(self.snapshot["transactions"], model["dataset"]["test_rows"])
        self.assertEqual(self.snapshot["fraud_transactions"], model["dataset"]["test_fraud_rows"])
        self.assertEqual(self.snapshot["model"]["name"], model["model_name"])


if __name__ == "__main__":
    unittest.main()
