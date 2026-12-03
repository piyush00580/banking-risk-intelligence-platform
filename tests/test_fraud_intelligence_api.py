"""Tests for the Phase 9.4 fraud workspace endpoint and its consistency with the fraud engine."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
from src.api.app import create_app
from src.api.fraud_intelligence import FRAUD_LOW_UPPER_BOUND, FRAUD_VERY_HIGH_LOWER_BOUND, fraud_band_definitions
from src.api.validators import FRAUD_FIELDS
from src.risk_intelligence_engine import RESPONSE_COLUMNS, clear_model_caches
from fraud_inference import predict_fraud

MODEL_METADATA = ROOT / "models" / "fraud_detection_metadata.json"
FRAUD_ARTIFACT = ROOT / "models" / "fraud_detection_xgb.joblib"


def band_for(score: float, bands: list[dict]) -> str:
    for band in bands:
        last = band is bands[-1]
        if band["lower_bound"] <= score < band["upper_bound"] or (last and score == band["upper_bound"]):
            return band["key"]
    raise AssertionError(f"score {score} not covered")


class _FixedScoreModel:
    def __init__(self, scores):
        self.scores = np.asarray(scores, dtype=float)

    def predict_proba(self, frame):
        return np.column_stack([1 - self.scores, self.scores])


class _Identity:
    def transform(self, frame):
        return frame


class FraudModelEndpointTests(unittest.TestCase):
    def setUp(self):
        clear_model_caches()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.metadata_path = Path(self.temp.name) / "fraud.json"

    def client(self, metadata_path=None):
        app = create_app({"TESTING": True, "FRAUD_METADATA_PATH": str(metadata_path or MODEL_METADATA)})
        return app.test_client()

    def test_model_endpoint_reports_saved_threshold_bands_and_schema(self):
        response = self.client().get("/api/fraud-risk/model")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()["data"]
        self.assertEqual(data["decision_threshold"], 0.35)
        self.assertEqual([b["key"] for b in data["risk_bands"]], ["low", "moderate", "high", "very_high"])
        self.assertEqual([b["label"] for b in data["risk_bands"]], ["Low", "Moderate", "High", "Very High"])
        self.assertEqual([(b["lower_bound"], b["upper_bound"]) for b in data["risk_bands"]],
                         [(0.0, 0.10), (0.10, 0.35), (0.35, 0.75), (0.75, 1.0)])
        self.assertEqual(data["input_schema"]["fields"], list(FRAUD_FIELDS))
        self.assertEqual(len(data["input_schema"]["fields"]), 30)
        self.assertIn("V1-V28", data["input_schema"]["guidance"])
        self.assertEqual(data["dataset"]["test_rows"], 56746)
        self.assertEqual(data["dataset"]["test_fraud_rows"], 95)
        self.assertNotIn("credit", json.dumps(data).lower())

    def test_metadata_band_text_matches_band_rules(self):
        metadata = json.loads(MODEL_METADATA.read_text(encoding="utf-8"))
        self.assertEqual(metadata["decision_threshold"], 0.35)
        rules = {b["key"]: b["rule"].replace("score", "probability") for b in fraud_band_definitions(0.35)}
        for key in ("low", "moderate", "high", "very_high"):
            self.assertEqual(metadata["risk_categories"][key], rules[key])

    def test_missing_or_malformed_metadata_returns_safe_503(self):
        response = self.client(Path(self.temp.name) / "absent.json").get("/api/fraud-risk/model")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error"]["code"], "MODEL_NOT_READY")
        self.assertNotIn(self.temp.name, response.get_data(as_text=True))
        valid = json.loads(MODEL_METADATA.read_text(encoding="utf-8"))
        broken_variants = [
            "{not json",
            json.dumps({k: v for k, v in valid.items() if k != "decision_threshold"}),
            json.dumps({**valid, "decision_threshold": 0.9}),
            json.dumps({**valid, "feature_engineering": {**valid["feature_engineering"],
                        "raw_feature_names_in_order": list(reversed(FRAUD_FIELDS))}}),
        ]
        for text in broken_variants:
            self.metadata_path.write_text(text, encoding="utf-8")
            response = self.client(self.metadata_path).get("/api/fraud-risk/model")
            self.assertEqual(response.status_code, 503, text[:40])
            self.assertEqual(response.get_json()["error"]["code"], "MODEL_NOT_READY")

    def test_workspace_routes_are_read_only_and_scoring_stays_post_only(self):
        client = self.client()
        self.assertEqual(client.post("/api/fraud-risk/model", json={}).status_code, 405)
        self.assertEqual(client.get("/api/fraud-risk/score").status_code, 405)
        for route in ("/api/fraud-risk/transactions", "/api/fraud-risk/alerts", "/api/fraud-risk/portfolio/summary"):
            self.assertEqual(client.get(route).status_code, 404, route)

    def test_band_definitions_match_predict_fraud_at_boundaries(self):
        scores = [0.0, 0.0999, 0.10, 0.3499, 0.35, 0.7499, 0.75, 1.0]
        bundle = {"model": _FixedScoreModel(scores), "feature_engineer": _Identity(), "threshold": 0.35,
                  "raw_feature_names": list(FRAUD_FIELDS), "feature_names": list(FRAUD_FIELDS), "metadata": {}}
        frame = pd.DataFrame([{name: 1.0 for name in FRAUD_FIELDS} for _ in scores])
        result = predict_fraud(frame, artifact=bundle)
        bands = fraud_band_definitions(0.35)
        self.assertEqual(result["risk_category"].tolist(), [band_for(s, bands) for s in scores])
        self.assertEqual(result["predicted_class"].tolist(), [int(s >= 0.35) for s in scores])
        self.assertEqual((FRAUD_LOW_UPPER_BOUND, FRAUD_VERY_HIGH_LOWER_BOUND), (0.10, 0.75))


class FraudScoringContractTests(unittest.TestCase):
    """The existing POST /api/fraud-risk/score contract must be unchanged by Phase 9.4."""

    def setUp(self):
        clear_model_caches()
        self.client = create_app({"TESTING": True}).test_client()
        self.payload = {name: 0.0 for name in FRAUD_FIELDS}
        self.payload.update({"Time": 3600.0, "Amount": 25.0})

    def test_validation_errors_are_unchanged(self):
        for payload in ({**self.payload, "V7": None}, {**self.payload, "Amount": -1},
                        {k: v for k, v in self.payload.items() if k != "V28"}, {**self.payload, "Class": 1}):
            response = self.client.post("/api/fraud-risk/score", json=payload)
            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.get_json()["error"]["code"], "VALIDATION_ERROR")

    @unittest.skipUnless(FRAUD_ARTIFACT.is_file(), "packaged fraud artifact not available locally")
    def test_live_scoring_response_contract(self):
        response = self.client.post("/api/fraud-risk/score", json=self.payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()["data"]
        self.assertEqual(list(data), RESPONSE_COLUMNS)
        self.assertEqual(data["risk_type"], "transaction_fraud")
        self.assertEqual(data["decision_threshold"], 0.35)
        self.assertTrue(0.0 <= data["risk_score"] <= 1.0)
        self.assertEqual(data["predicted_class"], int(data["risk_score"] >= 0.35))
        self.assertEqual(data["risk_category"], band_for(data["risk_score"], fraud_band_definitions(0.35)))
        self.assertEqual(set(data["metadata"]["risk_bands"]), {"low", "moderate", "high", "very_high"})

    def test_mocked_engine_output_is_passed_through(self):
        frame = pd.DataFrame([{"risk_type": "transaction_fraud", "model_name": "m", "model_version": "1.0.0",
                               "risk_score": 0.5, "predicted_class": 1, "risk_category": "high",
                               "decision_threshold": 0.35, "score_interpretation": "x", "metadata": {}}],
                             columns=RESPONSE_COLUMNS)
        with patch("src.api.routes.score_transaction_fraud", return_value=frame):
            data = self.client.post("/api/fraud-risk/score", json=self.payload).get_json()["data"]
        self.assertEqual((data["risk_score"], data["risk_category"], data["predicted_class"]), (0.5, "high", 1))


if __name__ == "__main__":
    unittest.main()
