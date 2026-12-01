"""Read-only, allowlisted PostgreSQL access for the Phase 9.1 credit views.

Only the aggregated ``vw_credit_*`` views below may be queried. Queries are fixed
in code (no client-supplied SQL or identifiers), run in a read-only transaction
with a statement timeout, and each request opens and closes its own connection.
Customer-level views such as ``vw_credit_loan_details`` are intentionally absent.
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable, Mapping

STATEMENT_TIMEOUT_MS = 5000
CONNECT_TIMEOUT_SECONDS = 5
_IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]*$")


class DatabaseUnavailableError(RuntimeError):
    """PostgreSQL is not configured, unreachable, or returned an unexpected shape."""


@dataclass(frozen=True)
class CreditView:
    name: str
    columns: tuple[str, ...]
    order_by: tuple[str, ...] = ()

    def query(self) -> str:
        identifiers = (self.name, *self.columns, *self.order_by)
        if not all(_IDENTIFIER.match(item) for item in identifiers):
            raise ValueError("Credit view definitions must use plain lowercase identifiers.")
        if not self.name.startswith("vw_credit_"):
            raise ValueError("Only vw_credit_* views may be queried.")
        columns = ", ".join(f'"{column}"' for column in self.columns)
        sql = f'SELECT {columns} FROM "{self.name}"'
        if self.order_by:
            sql += " ORDER BY " + ", ".join(f'"{column}" ASC NULLS LAST' for column in self.order_by)
        return sql


# Column lists mirror sql/powerbi_views.sql exactly; a mismatch is reported as unavailable.
CREDIT_VIEWS: dict[str, CreditView] = {
    "summary": CreditView(
        "vw_credit_portfolio_summary",
        ("total_loans", "total_defaults", "non_default_loans", "default_rate",
         "total_loan_amount", "average_loan_amount", "average_interest_rate"),
    ),
    "by_grade": CreditView(
        "vw_credit_risk_by_grade",
        ("loan_grade", "total_loans", "defaults", "default_rate",
         "average_loan_amount", "average_interest_rate"),
        ("loan_grade",),
    ),
    "by_intent": CreditView(
        "vw_credit_risk_by_intent",
        ("loan_intent", "total_loans", "defaults", "default_rate", "average_loan_amount"),
        ("loan_intent",),
    ),
    "segments": CreditView(
        "vw_credit_risk_by_customer_segment",
        ("home_ownership", "age_segment", "income_segment", "total_loans",
         "defaults", "default_rate", "average_loan_amount"),
        ("home_ownership", "age_segment", "income_segment"),
    ),
}


def connection_settings(environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Build psycopg2 settings from PG* environment variables; the password is required."""
    env = os.environ if environ is None else environ
    password = env.get("PGPASSWORD")
    if not password:
        raise DatabaseUnavailableError("PostgreSQL is not configured (PGPASSWORD is not set).")
    try:
        port = int(env.get("PGPORT", "5432"))
    except ValueError:
        raise DatabaseUnavailableError("PGPORT must be an integer.") from None
    return {
        "host": env.get("PGHOST", "localhost"),
        "port": port,
        "dbname": env.get("PGDATABASE", "banking_risk_intelligence"),
        "user": env.get("PGUSER", "postgres"),
        "password": password,
        "connect_timeout": CONNECT_TIMEOUT_SECONDS,
        "application_name": "bri-credit-intelligence",
        # Server-side guards in addition to the read-only session set below.
        "options": f"-c statement_timeout={STATEMENT_TIMEOUT_MS} -c default_transaction_read_only=on",
    }


def to_json_value(value: Any) -> Any:
    """Convert PostgreSQL driver values (notably NUMERIC -> Decimal) to strict JSON values."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        if value == value.to_integral_value() and value.as_tuple().exponent >= 0:
            return int(value)
        return float(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return value
    raise DatabaseUnavailableError(f"Unsupported database value type: {type(value).__name__}")


def _default_connect(**settings):
    try:
        import psycopg2
    except ImportError as exc:  # pragma: no cover - depends on the local environment
        raise DatabaseUnavailableError("The PostgreSQL driver (psycopg2) is not installed.") from exc
    return psycopg2.connect(**settings)


def _is_driver_error(exc: BaseException) -> bool:
    try:
        import psycopg2
    except ImportError:  # pragma: no cover
        return False
    return isinstance(exc, psycopg2.Error)


def fetch_credit_view(
    key: str,
    *,
    connect: Callable[..., Any] | None = None,
    environ: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Return JSON-safe rows from one allowlisted credit view."""
    if key not in CREDIT_VIEWS:
        raise ValueError(f"Unknown credit view key: {key}")
    view = CREDIT_VIEWS[key]
    settings = connection_settings(environ)
    connector = connect or _default_connect
    try:
        connection = connector(**settings)
    except DatabaseUnavailableError:
        raise
    except Exception as exc:
        if connect is None and not _is_driver_error(exc):
            raise
        raise DatabaseUnavailableError("Could not connect to PostgreSQL.") from exc
    try:
        connection.set_session(readonly=True, autocommit=False)
        cursor = connection.cursor()
        try:
            cursor.execute(view.query())
            names = tuple(description[0] for description in (cursor.description or ()))
            if names != view.columns:
                raise DatabaseUnavailableError(f"View {view.name} does not match the expected columns.")
            raw_rows = cursor.fetchall()
        finally:
            cursor.close()
        connection.rollback()
    except DatabaseUnavailableError:
        raise
    except Exception as exc:
        if connect is None and not _is_driver_error(exc):
            raise
        raise DatabaseUnavailableError(f"Query against {view.name} failed.") from exc
    finally:
        connection.close()
    return [{column: to_json_value(value) for column, value in zip(view.columns, row)} for row in raw_rows]
