"""CleanData AI — Analytics Dashboard (Phases 6–7).

A. Data Quality Dashboard: KPIs, missing-by-column, issue severity, score by version.
B. Business Intelligence (retail datasets): SQL-driven revenue/customer/product metrics
   from the PostgreSQL analytic table with date + country filters. Every number is
   computed from the loaded dataset — nothing is fabricated.
"""
from __future__ import annotations

import sys
import uuid
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st
from sqlalchemy import select

from config.database import engine, session_scope
from core.analytics.queries import RetailQueries
from core.analytics.retail_adapter import detect_retail_columns
from database.models import DatasetVersion
from services import analytics_service, dataset_service, ml_service
from utils.ui import apply_theme, dataset_selector, dataset_versions_cached, ml_runs_cached, page_header, quality_summaries_cached
from visualizations.customer_charts import top_customers_fig
from visualizations.quality_charts import issue_severity_fig, missing_by_column_fig, score_by_version_fig
from visualizations.sales_charts import country_revenue_fig, monthly_revenue_fig

st.set_page_config(page_title="Analytics Dashboard · CleanData AI", page_icon="🧹", layout="wide")
apply_theme()
page_header(
    "Analytics Dashboard",
    "Data-quality dashboard plus SQL business analytics from PostgreSQL — all values computed from your dataset.",
    phase="Phase 6–7 · SQL Analytics & Dashboards",
)


@st.cache_data(show_spinner="Loading version…")
def load_version_cached(version_id: str) -> pd.DataFrame:
    with session_scope() as s:
        df, _ = dataset_service.load_version_dataframe(s, uuid.UUID(version_id))
    return df


@st.cache_data(ttl=300, show_spinner=False)
def _table_exists_cached(dataset_id: str, version_number: int) -> bool:
    return analytics_service.table_exists(uuid.UUID(dataset_id), version_number)


@st.cache_data(ttl=300, show_spinner=False)
def _bounds_countries_cached(table: str, mapping_key: tuple) -> tuple:
    mapping = dict(mapping_key)
    rq = RetailQueries(table, mapping)
    with engine.connect() as conn:
        mn, mx = rq.date_bounds(conn)
        countries = rq.distinct_countries(conn) if "country" in mapping else []
    return mn, mx, tuple(countries)


@st.cache_data(ttl=300, show_spinner=False)
def _retail_metrics_cached(table: str, mapping_key: tuple, start, end_exclusive, country):
    dummy = pd.DataFrame(columns=[v for _, v in mapping_key])
    return analytics_service.retail_metrics(
        table, dummy, start=start, end_exclusive=end_exclusive, country=country
    )


dataset_id = dataset_selector()
if dataset_id:
    uid = uuid.UUID(dataset_id)
    version_rows = dataset_versions_cached(dataset_id)
    if not version_rows:
        page_header("No versions", "Upload a dataset first.")
        st.stop()
    v_labels = {f"v{r['number']} · {r['kind']}": r for r in version_rows}
    chosen = v_labels[st.selectbox("Dataset version", list(v_labels.keys()))]
    df = load_version_cached(chosen["id"])

    summaries = quality_summaries_cached(dataset_id)
    ml_runs = ml_runs_cached(dataset_id)
    anomaly_total = int(sum(r["anomaly_count"] for r in ml_runs))
    issues_df = summaries["issues"]
    missing = df.isna().sum()
    dup_extra = int(df.duplicated().sum())

    # --- A. Quality dashboard ---------------------------------------------------
    st.markdown("## A · Data Quality Dashboard")
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Rows", f"{len(df):,}")
    k2.metric("Columns", f"{len(df.columns):,}")
    k3.metric("Missing cells", f"{int(missing.sum()):,}")
    k4.metric("Duplicate rows", f"{dup_extra:,}")
    k5.metric("Quality score", f"{chosen['score']:.1f}" if chosen["score"] is not None else "— run analysis")
    k6.metric("ML anomalies flagged", f"{anomaly_total:,}")
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(missing_by_column_fig(missing), use_container_width=True)
    with c2:
        st.plotly_chart(issue_severity_fig(issues_df), use_container_width=True)
    st.plotly_chart(score_by_version_fig(summaries["versions"]), use_container_width=True)
    if not issues_df.empty:
        st.dataframe(issues_df, use_container_width=True)

    # --- B. Business intelligence -------------------------------------------------
    st.markdown("## B · Business Intelligence (SQL Analytics)")
    mapping = detect_retail_columns(df)
    if mapping is None:
        st.info("This dataset is not retail-shaped (needs InvoiceNo, Quantity, InvoiceDate, UnitPrice), so retail BI metrics are unavailable. Quality summaries above still apply.")
    else:
        table = analytics_service.analytic_table_name(uid, chosen["number"])
        if not _table_exists_cached(dataset_id, chosen["number"]):
            with st.spinner("Loading this version into the PostgreSQL analytic table…"):
                analytics_service.ensure_analytics_table(uid, chosen["number"], df)
            _table_exists_cached.clear()
        mapping_key = tuple(sorted(mapping.items()))
        mn, mx, countries_t = _bounds_countries_cached(table, mapping_key)
        countries = list(countries_t)
        f1, f2, f3 = st.columns(3)
        min_d = pd.to_datetime(mn).date() if mn is not None and pd.notna(mn) else None
        max_d = pd.to_datetime(mx).date() if mx is not None and pd.notna(mx) else None
        start_d = f1.date_input("From", value=min_d, min_value=min_d, max_value=max_d) if min_d else None
        end_d = f2.date_input("To (inclusive)", value=max_d, min_value=min_d, max_value=max_d) if max_d else None
        country = f3.selectbox("Country", ["All"] + countries) if countries else "All"
        country_param = None if country == "All" else country

        metrics = _retail_metrics_cached(
            table, mapping_key,
            start_d, (end_d + timedelta(days=1)) if end_d else None,
            country_param,
        )
        srow = metrics["summary"].iloc[0]
        orders = int(srow["orders"])
        aov = float(srow["net_revenue"]) / orders if orders else 0.0
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Net revenue", f"{float(srow['net_revenue']):,.2f}")
        m2.metric("Gross revenue", f"{float(srow['gross_revenue']):,.2f}")
        m3.metric("Returns", f"{float(srow['return_value']):,.2f}")
        m4.metric("Orders", f"{orders:,}")
        m5.metric("Avg order value (net)", f"{aov:,.2f}")

        st.plotly_chart(monthly_revenue_fig(metrics["monthly"]), use_container_width=True)
        if "countries" in metrics:
            st.plotly_chart(country_revenue_fig(metrics["countries"]), use_container_width=True)
        if "top_customers" in metrics:
            st.plotly_chart(top_customers_fig(metrics["top_customers"]), use_container_width=True)

        t1, t2 = st.columns(2)
        with t1:
            st.markdown("#### Monthly revenue")
            st.dataframe(metrics["monthly"], use_container_width=True)
            st.markdown("#### Top 10 products")
            st.dataframe(metrics.get("top_products", pd.DataFrame()), use_container_width=True)
        with t2:
            st.markdown("#### Top 10 customers")
            st.dataframe(metrics.get("top_customers", pd.DataFrame()), use_container_width=True)
            st.markdown("#### Return analysis")
            st.dataframe(metrics["returns"], use_container_width=True)
        if "countries" in metrics:
            st.markdown("#### Country revenue")
            st.dataframe(metrics["countries"], use_container_width=True)
        st.caption("Definitions: gross excludes cancellations (invoice 'C%' or negative quantity) from sales; net = gross + returns; AOV = net / distinct non-cancellation invoices.")
