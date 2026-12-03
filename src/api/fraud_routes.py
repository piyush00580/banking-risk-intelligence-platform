"""Read-only GET endpoint for the Phase 9.4 Fraud Intelligence workspace.

Scoring stays on POST /api/fraud-risk/score in routes.py and is unchanged. Held-out
benchmark analytics are served as a static aggregate snapshot built by
dashboard/scripts/build_fraud_snapshot.py; there is no database access here because
the PostgreSQL transactions/fraud_alerts tables do not hold the model's features.
"""
from __future__ import annotations

from flask import Blueprint, current_app

from .fraud_intelligence import FraudMetadataError, fraud_model_summary
from .serializers import error_response

fraud_api = Blueprint("fraud_intelligence", __name__, url_prefix="/api/fraud-risk")


@fraud_api.get("/model")
def fraud_model():
    try:
        summary = fraud_model_summary(current_app.config["FRAUD_METADATA_PATH"])
    except FileNotFoundError:
        return error_response(503, "MODEL_NOT_READY", "Fraud model metadata is unavailable.")
    except FraudMetadataError:
        current_app.logger.warning("Fraud model metadata is malformed or inconsistent with the API contract.")
        return error_response(503, "MODEL_NOT_READY", "Fraud model metadata is unavailable.")
    return {"success": True, "data": summary}
