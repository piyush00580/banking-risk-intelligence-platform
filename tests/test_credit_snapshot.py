"""Tests for dashboard/scripts/build_credit_snapshot.py using small synthetic fixture CSVs."""
from __future__ import annotations

import copy
import csv
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_credit_snapshot", ROOT / "dashboard" / "scripts" / "build_credit_snapshot.py")
builder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(builder)

COLUMNS = ["credit_dataset_row_id", "loan_grade", "loan_status", "predicted_default_probability",
           "predicted_class", "risk_tier", "model_partition"]
# (probability, observed, partition) - fixture rows only.
FIXTURE = [(0.05, 0, "held_out_test"), (0.10, 1, "held_out_test"), (0.30, 0, "held_out_test"),
           (0.44, 1, "held_out_test"), (0.45, 1, "held_out_test"), (0.95, 0, "held_out_test"),
           (1.0, 1, "held_out_test"), (0.50, 1, "train_in_sample"), (0.02, 0, "train_in_sample")]
TIER = lambda p: "Tier 1 (Prime)" if p < 0.15 else "Tier 2 (Moderate)" if p < 0.45 else "Tier 3 (High Default Risk)"


def model_metadata(confusion=None):
    return {"model_name": "Credit Risk XGBoost Classifier", "model_version": "1.0.0",
            "decision_thresholds": {"selected_optimal_threshold": 0.45},
            "test_set_metrics": {"selected_threshold_0_45": {"confusion_matrix": confusion or {"TP": 2, "FP": 1, "FN": 2, "TN": 2}}}}


def export_metadata(rows=9, held_out=7):
    return {"model": {"decision_threshold": 0.45}, "export": {"row_count": rows}, "partitioning": {"held_out_test_rows": held_out}}


class CreditSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.csv = Path(self.temp.name) / "credit_scored.csv"
        self.write(FIXTURE)

    def write(self, fixture, tier=TIER, predicted=lambda p: int(p >= 0.45)):
        with self.csv.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(COLUMNS)
            for index, (p, y, part) in enumerate(fixture):
                writer.writerow([f"credit_benchmark_row_{index:06d}", "A", y, p, predicted(p), tier(p), part])

    def test_held_out_aggregates_exclude_in_sample_rows(self):
        snapshot = builder.build_credit_snapshot(self.csv, export_metadata(), model_metadata())
        self.assertEqual(snapshot["population"], "held_out_test")
        self.assertEqual((snapshot["applications"], snapshot["export_rows"], snapshot["in_sample_rows_excluded"]), (7, 9, 2))
        self.assertEqual(snapshot["observed_defaults"], 4)
        tiers = {row["tier"]: row for row in snapshot["tier_distribution"]}
        self.assertEqual(tiers["Tier 1 (Prime)"]["applications"], 2)
        self.assertEqual(tiers["Tier 2 (Moderate)"]["applications"], 2)
        self.assertEqual(tiers["Tier 3 (High Default Risk)"]["observed_defaults"], 2)
        self.assertEqual(snapshot["confusion_matrix"], {"TP": 2, "FP": 1, "FN": 2, "TN": 2})
        self.assertEqual(sum(b["applications"] for b in snapshot["score_bands"]), 7)
        self.assertEqual(snapshot["score_bands"][-1]["applications"], 2, "probability 1.0 belongs to the last band")
        self.assertIsNone(snapshot["score_bands"][6]["observed_default_rate"], "empty bands report null, not zero")
        text = json.dumps(snapshot, allow_nan=False)
        self.assertNotIn("credit_benchmark_row", text)

    def test_rejects_changed_threshold(self):
        metadata = model_metadata()
        metadata["decision_thresholds"]["selected_optimal_threshold"] = 0.5
        with self.assertRaises(builder.SnapshotIntegrityError):
            builder.build_credit_snapshot(self.csv, export_metadata(), metadata)
        changed_export = copy.deepcopy(export_metadata())
        changed_export["model"]["decision_threshold"] = 0.4
        with self.assertRaises(builder.SnapshotIntegrityError):
            builder.build_credit_snapshot(self.csv, changed_export, model_metadata())

    def test_rejects_inconsistent_tiers_classes_and_metrics(self):
        self.write(FIXTURE, tier=lambda p: "Tier 1 (Prime)")
        with self.assertRaises(builder.SnapshotIntegrityError):
            builder.build_credit_snapshot(self.csv, export_metadata(), model_metadata())
        self.write(FIXTURE, predicted=lambda p: int(p >= 0.5))
        with self.assertRaises(builder.SnapshotIntegrityError):
            builder.build_credit_snapshot(self.csv, export_metadata(), model_metadata())
        self.write(FIXTURE)
        with self.assertRaises(builder.SnapshotIntegrityError):
            builder.build_credit_snapshot(self.csv, export_metadata(), model_metadata({"TP": 9, "FP": 0, "FN": 0, "TN": 0}))
        with self.assertRaises(builder.SnapshotIntegrityError):
            builder.build_credit_snapshot(self.csv, export_metadata(held_out=6483), model_metadata())

    @unittest.skipUnless(builder.SCORED_CSV.is_file(), "local Phase 9.1 credit export not available")
    def test_real_export_reproduces_model_metadata(self):
        snapshot = builder.build_credit_snapshot(
            builder.SCORED_CSV,
            json.loads(builder.EXPORT_METADATA.read_text(encoding="utf-8")),
            json.loads(builder.MODEL_METADATA.read_text(encoding="utf-8")),
        )
        self.assertEqual(snapshot["applications"], 6483)
        self.assertEqual(snapshot["export_rows"], 32411)
        self.assertEqual(snapshot["observed_defaults"], 1418)
        self.assertEqual(snapshot["confusion_matrix"], {"TP": 1031, "FP": 48, "FN": 387, "TN": 5017})


if __name__ == "__main__":
    unittest.main()
