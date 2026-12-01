"""Phase 9.3 credit workspace API tests: read-only endpoints, DB safety and tier consistency."""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import risk_intelligence_engine as engine
from src.api import database
from src.api.app import create_app
from src.api.credit_intelligence import CREDIT_CATEGORY_OPTIONS, risk_tier_definitions, sort_segments
from src.api.validators import CREDIT_FIELDS

MODEL_METADATA = ROOT / "models" / "credit_risk_metadata.json"
CREDIT_ARTIFACT = ROOT / "models" / "credit_risk_xgb.joblib"
APPLICANT = {
    "person_age": 38, "person_income": 110000.0, "person_home_ownership": "OWN",
    "person_emp_length": 12.0, "loan_intent": "HOMEIMPROVEMENT", "loan_grade": "A",
    "loan_amnt": 5000.0, "loan_int_rate": 7.25, "loan_percent_income": 0.05,
    "cb_person_default_on_file": "N", "cb_person_cred_hist_length": 10,
}


class FakeCursor:
    def __init__(self, columns, rows, fail=False):
        self.description = [(name,) for name in columns]
        self.rows, self.fail, self.executed, self.closed = rows, fail, [], False

    def execute(self, query):
        if self.fail:
            raise RuntimeError("relation does not exist")
        self.executed.append(query)

    def fetchall(self):
        return self.rows

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, cursor):
        self._cursor, self.session, self.rolled_back, self.closed = cursor, None, False, False

    def set_session(self, **kwargs):
        self.session = kwargs

    def cursor(self):
        return self._cursor

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


ENV = {"PGPASSWORD": "secret-test-password"}


class CreditModelEndpointTests(unittest.TestCase):
    def setUp(self):
        engine.clear_model_caches()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def client(self, metadata_path):
        return create_app({"TESTING": True, "CREDIT_METADATA_PATH": str(metadata_path)}).test_client()

    def test_model_summary_reports_threshold_045_tiers_and_metrics(self):
        response = self.client(MODEL_METADATA).get("/api/credit-risk/model")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()["data"]
        self.assertEqual(data["decision_threshold"], 0.45)
        self.assertEqual(data["default_threshold"], 0.5)
        self.assertEqual([t["name"] for t in data["risk_tiers"]],
                         ["Tier 1 (Prime)", "Tier 2 (Moderate)", "Tier 3 (High Default Risk)"])
        self.assertEqual([(t["lower_bound"], t["upper_bound"]) for t in data["risk_tiers"]],
                         [(0.0, 0.15), (0.15, 0.45), (0.45, 1.0)])
        self.assertEqual(data["input_schema"]["fields"], list(CREDIT_FIELDS))
        held_out = data["held_out_evaluation"]
        self.assertEqual(held_out["test_records"], 6483)
        self.assertEqual(held_out["metrics_at_selected_threshold"]["confusion_matrix"],
                         {"TN": 5017, "FP": 48, "FN": 387, "TP": 1031})
        self.assertFalse(engine.model_cache_status()["credit_risk"], "GET /model must not load the artifact")

    def test_missing_or_malformed_metadata_is_safe_503(self):
        missing = self.client(Path(self.temp.name) / "absent.json").get("/api/credit-risk/model")
        self.assertEqual(missing.status_code, 503)
        self.assertEqual(missing.get_json()["error"]["code"], "MODEL_NOT_READY")
        bad = Path(self.temp.name) / "bad.json"
        bad.write_text(json.dumps({"model_name": "x"}), encoding="utf-8")
        malformed = self.client(bad).get("/api/credit-risk/model")
        self.assertEqual(malformed.status_code, 503)
        self.assertNotIn(str(bad), malformed.get_data(as_text=True))

    def test_new_endpoints_are_get_only(self):
        client = self.client(MODEL_METADATA)
        for path in ("/api/credit-risk/model", "/api/credit-risk/portfolio/summary", "/api/credit-risk/portfolio/segments"):
            response = client.post(path, json={})
            self.assertEqual(response.status_code, 405, path)
            self.assertEqual(response.get_json()["error"]["code"], "METHOD_NOT_ALLOWED")
        self.assertEqual(client.get("/api/credit-risk/portfolio/loan-details").status_code, 404)


class TierConsistencyTests(unittest.TestCase):
    """The tier legend served to the workspace must match the engine's categorisation."""

    def test_definitions_match_engine_at_boundaries(self):
        engine.clear_model_caches()
        scores = [0.0, 0.1499, 0.15, 0.4499, 0.45, 0.9999]

        class Pipeline:
            feature_names_in_ = np.array(list(CREDIT_FIELDS), dtype=object)

            def predict_proba(self, frame):
                values = np.asarray(scores[:len(frame)], dtype=float)
                return np.column_stack([1 - values, values])

        with tempfile.TemporaryDirectory() as temp, patch.object(engine.joblib, "load", return_value=Pipeline()):
            artifact = Path(temp) / "credit.joblib"
            artifact.write_bytes(b"stub")
            result = engine.score_credit_risk(pd.DataFrame([APPLICANT] * len(scores)), artifact, MODEL_METADATA)
        engine.clear_model_caches()
        tiers = risk_tier_definitions(0.45)
        for score, category, predicted in zip(scores, result.risk_category, result.predicted_class):
            expected = next(t["name"] for t in tiers if t["lower_bound"] <= score < t["upper_bound"] or (t is tiers[-1] and score >= t["lower_bound"]))
            self.assertEqual(category, expected, score)
            self.assertEqual(predicted, int(score >= 0.45))

    def test_saved_metadata_threshold_is_unchanged(self):
        metadata = json.loads(MODEL_METADATA.read_text(encoding="utf-8"))
        self.assertEqual(metadata["decision_thresholds"]["selected_optimal_threshold"], 0.45)
        self.assertEqual(engine.DEFAULT_CREDIT_THRESHOLD, 0.45)

    @unittest.skipUnless(CREDIT_ARTIFACT.is_file(), "local credit artifact not available")
    def test_category_options_match_fitted_encoder(self):
        import joblib
        pipeline = joblib.load(CREDIT_ARTIFACT)
        categorical = pipeline.named_steps["preprocessor"].named_transformers_["cat"]
        encoder = categorical.named_steps["encoder"]
        columns = next(cols for name, _, cols in pipeline.named_steps["preprocessor"].transformers_ if name == "cat")
        learned = {column: tuple(str(v) for v in values) for column, values in zip(columns, encoder.categories_)}
        self.assertEqual(learned, CREDIT_CATEGORY_OPTIONS)


class DatabaseLayerTests(unittest.TestCase):
    def test_decimal_and_null_conversion(self):
        self.assertEqual(database.to_json_value(Decimal("0.21820972")), 0.21820972)
        self.assertIsInstance(database.to_json_value(Decimal("0.25")), float)
        self.assertEqual(database.to_json_value(Decimal("32576")), 32576)
        self.assertIsInstance(database.to_json_value(Decimal("1234.50")), float)
        self.assertIsNone(database.to_json_value(Decimal("NaN")))
        self.assertIsNone(database.to_json_value(None))
        self.assertIsNone(database.to_json_value(float("inf")))
        self.assertEqual(database.to_json_value(7), 7)
        with self.assertRaises(database.DatabaseUnavailableError):
            database.to_json_value(object())

    def test_settings_require_password_and_enforce_read_only_timeout(self):
        with self.assertRaises(database.DatabaseUnavailableError):
            database.connection_settings({})
        settings = database.connection_settings({"PGPASSWORD": "x", "PGHOST": "db", "PGPORT": "6543"})
        self.assertEqual((settings["host"], settings["port"], settings["dbname"], settings["user"]),
                         ("db", 6543, "banking_risk_intelligence", "postgres"))
        self.assertIn("statement_timeout=5000", settings["options"])
        self.assertIn("default_transaction_read_only=on", settings["options"])
        self.assertGreater(settings["connect_timeout"], 0)

    def test_fetch_uses_read_only_session_fixed_query_and_converts_rows(self):
        view = database.CREDIT_VIEWS["by_grade"]
        cursor = FakeCursor(view.columns, [("A", 10, 1, Decimal("0.1"), Decimal("9000.50"), Decimal("7.3")),
                                           (None, 2, 0, None, None, None)])
        connection = FakeConnection(cursor)
        rows = database.fetch_credit_view("by_grade", connect=lambda **_: connection, environ=ENV)
        self.assertEqual(connection.session, {"readonly": True, "autocommit": False})
        self.assertTrue(connection.rolled_back and connection.closed and cursor.closed)
        self.assertEqual(cursor.executed, [
            'SELECT "loan_grade", "total_loans", "defaults", "default_rate", "average_loan_amount", '
            '"average_interest_rate" FROM "vw_credit_risk_by_grade" ORDER BY "loan_grade" ASC NULLS LAST'])
        self.assertEqual(rows[0], {"loan_grade": "A", "total_loans": 10, "defaults": 1, "default_rate": 0.1,
                                   "average_loan_amount": 9000.5, "average_interest_rate": 7.3})
        self.assertIsNone(rows[1]["loan_grade"])
        json.dumps(rows, allow_nan=False)

    def test_failures_become_unavailable_and_close_connection(self):
        def refuse(**_):
            raise OSError("connection refused")
        with self.assertRaises(database.DatabaseUnavailableError):
            database.fetch_credit_view("summary", connect=refuse, environ=ENV)
        for cursor in (FakeCursor(("wrong",), []), FakeCursor(database.CREDIT_VIEWS["summary"].columns, [], fail=True)):
            connection = FakeConnection(cursor)
            with self.assertRaises(database.DatabaseUnavailableError):
                database.fetch_credit_view("summary", connect=lambda **_: connection, environ=ENV)
            self.assertTrue(connection.closed)
        with self.assertRaises(ValueError):
            database.fetch_credit_view("loan_details", connect=refuse, environ=ENV)

    def test_allowlist_is_aggregate_credit_views_matching_sql_definitions(self):
        names = {view.name for view in database.CREDIT_VIEWS.values()}
        self.assertEqual(names, {"vw_credit_portfolio_summary", "vw_credit_risk_by_grade",
                                 "vw_credit_risk_by_intent", "vw_credit_risk_by_customer_segment"})
        self.assertNotIn("vw_credit_loan_details", names)
        sql = (ROOT / "sql" / "powerbi_views.sql").read_text(encoding="utf-8")
        blocks = dict(re.findall(r"CREATE OR REPLACE VIEW (\w+) AS(.*?)(?=CREATE OR REPLACE VIEW|\Z)", sql, re.S))
        for view in database.CREDIT_VIEWS.values():
            self.assertIn(view.name, blocks)
            for column in view.columns:
                self.assertRegex(blocks[view.name], rf"\b{column}\b", f"{view.name}.{column}")
        for view in database.CREDIT_VIEWS.values():
            query = view.query().lower()
            for forbidden in ("fraud", "transactions", "customer_id", "loan_id", "insert", "update", "delete", "drop"):
                self.assertNotRegex(query, rf"\b{forbidden}\b")


class PortfolioEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app({"TESTING": True}).test_client()

    def test_summary_returns_labelled_postgres_source(self):
        row = {"total_loans": 32576, "total_defaults": 7108, "non_default_loans": 25468, "default_rate": 0.2182,
               "total_loan_amount": 1.0, "average_loan_amount": 1.0, "average_interest_rate": 11.0}
        with patch.object(database, "fetch_credit_view", return_value=[row]) as fetch:
            response = self.client.get("/api/credit-risk/portfolio/summary")
        fetch.assert_called_once_with("summary")
        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["data"]["summary"], row)
        self.assertEqual(body["data"]["source"]["population"], "postgresql_credit_loans")
        self.assertEqual(body["data"]["source"]["view"], "vw_credit_portfolio_summary")

    def test_rows_and_null_groups_pass_through(self):
        rows = [{"loan_grade": "A", "total_loans": 1, "defaults": 0, "default_rate": 0.0, "average_loan_amount": 1.0, "average_interest_rate": None},
                {"loan_grade": None, "total_loans": 1, "defaults": 1, "default_rate": None, "average_loan_amount": None, "average_interest_rate": None}]
        with patch.object(database, "fetch_credit_view", return_value=rows):
            body = self.client.get("/api/credit-risk/portfolio/by-grade").get_json()
        self.assertEqual(body["data"]["rows"], rows)

    def test_segments_are_sorted_by_natural_band_order(self):
        def seg(home, age, income):
            return {"home_ownership": home, "age_segment": age, "income_segment": income, "total_loans": 1,
                    "defaults": 0, "default_rate": 0.0, "average_loan_amount": 1.0}
        shuffled = [seg(None, "25-34", "100k+"), seg("RENT", "Unknown", "Under 25k"), seg("RENT", "Under 25", "100k+"),
                    seg("RENT", "Under 25", "Under 25k"), seg("OWN", "55+", "Unknown")]
        with patch.object(database, "fetch_credit_view", return_value=shuffled):
            rows = self.client.get("/api/credit-risk/portfolio/segments").get_json()["data"]["rows"]
        self.assertEqual([(r["home_ownership"], r["age_segment"], r["income_segment"]) for r in rows], [
            ("OWN", "55+", "Unknown"), ("RENT", "Under 25", "Under 25k"), ("RENT", "Under 25", "100k+"),
            ("RENT", "Unknown", "Under 25k"), (None, "25-34", "100k+")])
        self.assertEqual(sort_segments(shuffled), rows)

    def test_database_unavailable_is_non_leaking_503(self):
        error = database.DatabaseUnavailableError("could not connect with password secret-test-password")
        for path in ("summary", "by-grade", "by-intent", "segments"):
            with patch.object(database, "fetch_credit_view", side_effect=error):
                response = self.client.get(f"/api/credit-risk/portfolio/{path}")
            self.assertEqual(response.status_code, 503, path)
            self.assertEqual(response.get_json()["error"]["code"], "DATABASE_UNAVAILABLE")
            self.assertNotIn("secret-test-password", response.get_data(as_text=True))

    def test_unconfigured_database_reports_unavailable(self):
        with patch.dict("os.environ", {}, clear=True):
            response = self.client.get("/api/credit-risk/portfolio/summary")
        self.assertEqual(response.status_code, 503)

    def test_summary_with_unexpected_row_count_is_503(self):
        with patch.object(database, "fetch_credit_view", return_value=[]):
            self.assertEqual(self.client.get("/api/credit-risk/portfolio/summary").status_code, 503)


if __name__ == "__main__":
    unittest.main()
