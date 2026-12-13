"""CleanData AI — Data Explorer page (Phase 2)."""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

from config.database import session_scope
from services import dataset_service
from utils.ui import apply_theme, dataset_selector, dataset_versions_cached, empty_state, page_header

st.set_page_config(page_title="Data Explorer · CleanData AI", page_icon="🧹", layout="wide")
apply_theme()
page_header(
    "Data Explorer",
    "Browse the active dataset version with pagination, column selection, and text search.",
    phase="Phase 2 · Ingestion & Profiling",
)


@st.cache_data(show_spinner="Loading dataset…")
def load_cached(version_id: str) -> pd.DataFrame:
    with session_scope() as s:
        df, _ = dataset_service.load_version_dataframe(s, uuid.UUID(version_id))
    return df


dataset_id = dataset_selector()
if dataset_id:
    _vrows = dataset_versions_cached(dataset_id)
    if not _vrows:
        empty_state("This dataset has no versions yet.")
        st.stop()
    try:
        df = load_cached(_vrows[0]["id"])
    except Exception as exc:
        st.error(f"Could not load dataset: {exc}")
        st.stop()

    st.caption(f"{len(df):,} rows × {len(df.columns)} columns")
    search = st.text_input("Search all columns (contains)", value="")
    filtered = df
    if search:
        mask = df.astype(str).apply(lambda col: col.str.contains(search, case=False, na=False)).any(axis=1)
        filtered = df[mask]
        st.caption(f"{len(filtered):,} rows match '{search}'")

    columns = st.multiselect("Columns to show", list(df.columns), default=list(df.columns))
    if not columns:
        st.warning("Select at least one column.")
        st.stop()

    page_size = st.selectbox("Rows per page", [25, 50, 100, 250], index=1)
    total_pages = max(int(-(-len(filtered) // page_size)), 1)
    page = st.number_input("Page", min_value=1, max_value=total_pages, value=1, step=1)
    start = int((page - 1) * page_size)
    st.caption(f"Showing rows {start + 1}–{min(start + page_size, len(filtered))} of {len(filtered):,} · page {int(page)}/{total_pages}")
    st.dataframe(filtered.iloc[start:start + page_size][columns], use_container_width=True)

    with st.expander("Schema (column types, missing, unique)"):
        schema = pd.DataFrame(
            {
                "dtype": df.dtypes.astype(str),
                "missing": df.isna().sum(),
                "missing_pct": (100 * df.isna().mean()).round(2),
                "unique": df.nunique(dropna=True),
            }
        )
        st.dataframe(schema, use_container_width=True)
