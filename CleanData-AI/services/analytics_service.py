"""Analytics service (Phase 6): load versions into PostgreSQL analytic tables
and run retail + data-quality SQL summaries.

Analytic table names are generated (``analytics_<dataset8>__v<n>``), values are
always bound parameters, and identifiers are quoted with quote_ident().
"""
from __future__ import annotations

import re
import uuid

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from config.database import engine
from core.analytics.queries import RetailQueries, quote_ident
from core.analytics.retail_adapter import detect_retail_columns
from core.profiling.profiler import infer_column_type
from database.models import ColumnProfile, DatasetVersion, QualityIssue


def analytic_table_name(dataset_id: uuid.UUID, version_number: int) -> str:
    return f"analytics_{str(dataset_id).replace('-', '')[:12]}__v{int(version_number)}"


def _analytics_ready_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Convert date/numeric-inferred columns to real SQL types (dates stay dates)."""
    out = df.copy()
    for col in out.columns:
        ctype = infer_column_type(out[col])
        if ctype == "date":
            out[col] = pd.to_datetime(out[col], errors="coerce", format="mixed")
        elif ctype == "numeric":
            out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def ensure_analytics_table(
    dataset_id: uuid.UUID,
    version_number: int,
    df: pd.DataFrame,
) -> tuple[str, dict | None]:
    """(Re)create the analytic table for a version. Returns (table, retail_mapping)."""
    table = analytic_table_name(dataset_id, version_number)
    ready = _analytics_ready_frame(df)
    ready.to_sql(table, engine, if_exists="replace", index=False)
    mapping = detect_retail_columns(ready)
    # helpful indexes for the dashboard filters
    if mapping:
        date_col = quote_ident(mapping["date"])
        with engine.begin() as conn:
            conn.execute(text(f"CREATE INDEX IF NOT EXISTS {quote_ident(table + '_date_idx')} ON {quote_ident(table)} ({date_col})"))
    return table, mapping


def table_exists(dataset_id: uuid.UUID, version_number: int) -> bool:
    table = analytic_table_name(dataset_id, version_number)
    with engine.connect() as conn:
        return bool(conn.execute(
            text("SELECT 1 FROM information_schema.tables WHERE table_name = :t"), {"t": table}
        ).first())


def drop_analytics_table(dataset_id: uuid.UUID, version_number: int) -> None:
    table = analytic_table_name(dataset_id, version_number)
    with engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {quote_ident(table)}"))


def retail_queries_for(table: str, df: pd.DataFrame) -> RetailQueries | None:
    mapping = detect_retail_columns(df)
    if mapping is None:
        return None
    return RetailQueries(table, mapping)


def retail_metrics(
    table: str,
    df: pd.DataFrame,
    start=None,
    end_exclusive=None,
    country: str | None = None,
) -> dict[str, pd.DataFrame]:
    """All retail summaries available for this mapping (missing optional columns skipped)."""
    rq = retail_queries_for(table, df)
    if rq is None:
        raise ValueError("Dataset is not retail-shaped (needs InvoiceNo, Quantity, InvoiceDate, UnitPrice).")
    out: dict[str, pd.DataFrame] = {}
    with engine.connect() as conn:
        out["summary"] = rq.revenue_summary(conn, start, end_exclusive, country)
        out["monthly"] = rq.monthly_revenue(conn, start, end_exclusive, country)
        out["returns"] = rq.return_analysis(conn, start, end_exclusive, country)
        if "country" in rq.c:
            out["countries"] = rq.country_revenue(conn, start, end_exclusive, country)
        if "stock_code" in rq.c:
            out["top_products"] = rq.top_products(conn, 10, start, end_exclusive, country)
            out["product_performance"] = rq.product_performance(conn, 50, start, end_exclusive, country)
        if "customer" in rq.c:
            out["top_customers"] = rq.top_customers(conn, 10, start, end_exclusive, country)
            out["customer_frequency"] = rq.customer_frequency(conn, start, end_exclusive, country)
    return out


def quality_summaries(session: Session, dataset_id: uuid.UUID) -> dict:
    """SQL summaries over metadata tables: issues, missing-by-column, cleaning, score trail."""
    with engine.connect() as conn:
        issues = pd.read_sql_query(text("""
            SELECT severity, issue_type, COUNT(*) AS groups, SUM(issue_count) AS affected_cells
            FROM quality_issues WHERE dataset_id = :ds GROUP BY 1, 2 ORDER BY affected_cells DESC
        """), conn, params={"ds": str(dataset_id)})
        missing = pd.read_sql_query(text("""
            SELECT column_name, inferred_type,
                   (stats->>'missing')::int AS missing,
                   (stats->>'missing_pct')::float AS missing_pct,
                   (stats->>'unique')::int AS unique_values
            FROM column_profiles WHERE dataset_id = :ds ORDER BY missing DESC
        """), conn, params={"ds": str(dataset_id)})
        cleaning = pd.read_sql_query(text("""
            SELECT (SELECT COUNT(*) FROM cleaning_runs WHERE dataset_id = :ds) AS runs,
                   (SELECT COALESCE(SUM(a.affected_rows), 0) FROM cleaning_actions a
                    JOIN cleaning_runs r ON r.id = a.cleaning_run_id WHERE r.dataset_id = :ds) AS affected_rows
        """), conn, params={"ds": str(dataset_id)})
        before_after = pd.read_sql_query(text("""
            SELECT version_number, kind, row_count, column_count, quality_score
            FROM dataset_versions WHERE dataset_id = :ds ORDER BY version_number
        """), conn, params={"ds": str(dataset_id)})
    return {"issues": issues, "missing_by_column": missing, "cleaning": cleaning, "versions": before_after}


def latest_version_row(session: Session, dataset_id: uuid.UUID) -> DatasetVersion | None:
    from services.dataset_service import latest_version

    return latest_version(session, dataset_id)
