"""CleanData AI — Data Profiling page (Phase 2)."""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import plotly.express as px
import streamlit as st

from config.database import session_scope
from core.profiling.profiler import profile_column
from services import dataset_service, profiling_service
from utils.ui import apply_theme, dataset_selector, page_header

st.set_page_config(page_title="Data Profiling · CleanData AI", page_icon="🧹", layout="wide")
apply_theme()
page_header(
    "Data Profiling",
    "Automatic dataset- and column-level statistics. Stored profiles come from PostgreSQL; re-run to refresh.",
    phase="Phase 2 · Ingestion & Profiling",
)


@st.cache_data(show_spinner="Loading dataset…")
def load_cached(dataset_id: str, version_number: int) -> pd.DataFrame:
    with session_scope() as s:
        # latest_version is queried fresh outside the cache; version_number keys it
        ver = dataset_service.latest_version(s, uuid.UUID(dataset_id))
        df, _ = dataset_service.load_version_dataframe(s, ver.id)
    return df


dataset_id = dataset_selector()
if dataset_id:
    with session_scope() as _s:
        _ver = dataset_service.latest_version(_s, uuid.UUID(dataset_id))
    df = load_cached(dataset_id, _ver.version_number if _ver else 0)
    uid = uuid.UUID(dataset_id)

    if st.button("Re-run profiling and save to PostgreSQL", type="primary"):
        with session_scope() as s:
            version = dataset_service.latest_version(s, uid)
            profiling_service.profile_and_save(s, uid, version.id if version else None, df)
        st.success("Profiling refreshed and saved.")
        st.rerun()

    with session_scope() as s:
        version = dataset_service.latest_version(s, uid)
        saved = profiling_service.load_profiles(s, uid, version.id if version else None)
        if not saved:
            saved = profiling_service.load_profiles(s, uid)
    if saved:
        profiles = saved
    else:
        profiles = [profile_column(c, df[c]) for c in df.columns]
        st.info("No saved profiles found — showing a live in-memory profile (click re-run to persist).")

    prof = {p["column_name"]: p for p in profiles}
    total_missing = int(sum(p["stats"].get("missing", 0) for p in profiles))
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Rows", f"{len(df):,}")
    c2.metric("Columns", f"{len(df.columns):,}")
    c3.metric("Missing cells", f"{total_missing:,}")
    c4.metric("Duplicate rows", f"{int(df.duplicated().sum()):,}")
    c5.metric("Memory", f"{df.memory_usage(deep=True).sum() / 1e6:.2f} MB")

    type_counts = pd.Series([p["inferred_type"] for p in profiles]).value_counts()
    st.plotly_chart(
        px.pie(names=type_counts.index, values=type_counts.values, title="Column types"),
        use_container_width=True,
    )
    missing_by_col = pd.Series({p["column_name"]: p["stats"].get("missing", 0) for p in profiles})
    if (missing_by_col > 0).any():
        st.plotly_chart(
            px.bar(x=missing_by_col.index, y=missing_by_col.values, labels={"x": "Column", "y": "Missing values"}, title="Missing values by column"),
            use_container_width=True,
        )

    st.markdown("### Column profiles")
    table = pd.DataFrame(
        [
            {
                "column": p["column_name"],
                "type": p["inferred_type"],
                "missing": p["stats"].get("missing"),
                "missing_%": p["stats"].get("missing_pct"),
                "unique": p["stats"].get("unique"),
            }
            for p in profiles
        ]
    )
    st.dataframe(table, use_container_width=True)

    for p in profiles:
        with st.expander(f"{p['column_name']} — {p['inferred_type']}"):
            st.json(p["stats"])
            s = df[p["column_name"]]
            if p["inferred_type"] == "numeric":
                numeric = pd.to_numeric(s, errors="coerce")
                st.plotly_chart(px.histogram(x=numeric.dropna(), nbins=40, title=f"Distribution: {p['column_name']}"), use_container_width=True)
            elif p["inferred_type"] in ("categorical", "text", "boolean"):
                vc = s.astype(str).value_counts().head(15)
                st.plotly_chart(px.bar(x=vc.index.astype(str), y=vc.values, labels={"x": p["column_name"], "y": "Count"}), use_container_width=True)
