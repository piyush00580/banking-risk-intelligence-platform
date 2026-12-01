"""Read-only GET endpoints for the Phase 9.3 Credit Risk Intelligence Workspace.

Scoring stays on POST /api/credit-risk/score in routes.py and is unchanged.
"""
from __future__ import annotations

from flask import Blueprint, current_app

from . import database
from .credit_intelligence import POSTGRES_SOURCE, ModelMetadataError, credit_model_summary, sort_segments
from .serializers import error_response

credit_api = Blueprint("credit_intelligence", __name__, url_prefix="/api/credit-risk")

DATABASE_UNAVAILABLE_MESSAGE = (
    "The PostgreSQL credit portfolio is unavailable. Check the PG* connection settings "
    "and that sql/powerbi_views.sql has been applied."
)


@credit_api.get("/model")
def credit_model():
    try:
        summary = credit_model_summary(current_app.config["CREDIT_METADATA_PATH"])
    except FileNotFoundError:
        return error_response(503, "MODEL_NOT_READY", "Credit-risk model metadata is unavailable.")
    except ModelMetadataError:
        current_app.logger.warning("Credit-risk metadata is malformed or incomplete.")
        return error_response(503, "MODEL_NOT_READY", "Credit-risk model metadata is unavailable.")
    return {"success": True, "data": summary}


def _portfolio(key: str, *, single: bool = False, transform=None):
    view = database.CREDIT_VIEWS[key]
    try:
        rows = database.fetch_credit_view(key)
    except database.DatabaseUnavailableError as exc:
        current_app.logger.warning("Credit portfolio view %s unavailable: %s", view.name, type(exc.__cause__ or exc).__name__)
        return error_response(503, "DATABASE_UNAVAILABLE", DATABASE_UNAVAILABLE_MESSAGE)
    source = {**POSTGRES_SOURCE, "view": view.name}
    if single:
        if len(rows) != 1:
            current_app.logger.warning("View %s returned %d rows; expected 1.", view.name, len(rows))
            return error_response(503, "DATABASE_UNAVAILABLE", DATABASE_UNAVAILABLE_MESSAGE)
        return {"success": True, "data": {"source": source, "summary": rows[0]}}
    if transform is not None:
        rows = transform(rows)
    return {"success": True, "data": {"source": source, "rows": rows}}


@credit_api.get("/portfolio/summary")
def portfolio_summary():
    return _portfolio("summary", single=True)


@credit_api.get("/portfolio/by-grade")
def portfolio_by_grade():
    return _portfolio("by_grade")


@credit_api.get("/portfolio/by-intent")
def portfolio_by_intent():
    return _portfolio("by_intent")


@credit_api.get("/portfolio/segments")
def portfolio_segments():
    return _portfolio("segments", transform=sort_segments)
