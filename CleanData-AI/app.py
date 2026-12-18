"""CleanData AI — Streamlit entry point (Phase 1: shell + DB health)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from config.logging_config import setup_logging  # noqa: E402
from config.settings import settings  # noqa: E402
from utils.ui import apply_theme, db_status, hero, kpi_cards  # noqa: E402

setup_logging()
settings.ensure_data_dirs()

st.set_page_config(page_title="CleanData AI", page_icon="🧹", layout="wide", initial_sidebar_state="expanded")
apply_theme()

hero(
    "CleanData AI",
    "Intelligent data cleaning, quality monitoring, ML anomaly detection & business analytics — "
    "originals never overwritten, every transformation reviewed and logged.",
    emoji="✨",
)

status = db_status()
kpi_cards([
    ("Database", "Connected 🟢" if status.get("ok") else "Unavailable 🔴", "#059669" if status.get("ok") else "#dc2626"),
    ("Pandas", pd.__version__, "#2563eb"),
    ("Max upload", f"{settings.max_upload_mb} MB", "#d97706"),
    ("Environment", settings.app_env, "#0ea5e9"),
])

st.markdown("### 🚀 Jump into the pipeline")
quick = [
    ("📤 Upload a dataset", "pages/2_Upload_Dataset.py"),
    ("📊 Profile it", "pages/4_Data_Profiling.py"),
    ("🛡️ Check quality & score", "pages/5_Quality_Analysis.py"),
    ("🧽 Clean with approval", "pages/6_Data_Cleaning.py"),
    ("✏️ Edit cells manually", "pages/12_Data_Editor.py"),
    ("🤖 Hunt anomalies", "pages/7_ML_Anomaly_Detection.py"),
    ("📈 See the dashboard", "pages/8_Analytics_Dashboard.py"),
]
routes = {
    "📤 Upload a dataset": "Upload_Dataset", "📊 Profile it": "Data_Profiling",
    "🛡️ Check quality & score": "Quality_Analysis", "🧽 Clean with approval": "Data_Cleaning",
    "✏️ Edit cells manually": "Data_Editor", "🤖 Hunt anomalies": "ML_Anomaly_Detection",
    "📈 See the dashboard": "Analytics_Dashboard",
}
for row_start in range(0, len(quick), 3):
    cols = st.columns(3)
    for col, (label, path) in zip(cols, quick[row_start:row_start + 3]):
        with col:
            st.markdown(
                f'<a class="cd-open-btn" href="{routes[label]}" target="_self">{label} →</a>',
                unsafe_allow_html=True,
            )

st.markdown(
    """
    <div class="cd-card">
    <h3>How it works</h3>
    <p>Upload CSV / Excel / Parquet → automatic profiling → data-quality detection &amp; scoring →
    review-and-approve cleaning (originals never overwritten) → ML anomaly detection
    (Isolation Forest, LOF, statistical) → PostgreSQL SQL analytics → Plotly dashboards →
    PDF/Excel reports with full lineage.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.expander("Database connection details"):
    st.write(f"Target database: **{settings.postgres_db}** @ {settings.postgres_host}:{settings.postgres_port}")
    st.write(f"Driver URL (password redacted): `{status.get('url', settings.database_url)}`")
    if status.get("error"):
        st.error(status["error"])
