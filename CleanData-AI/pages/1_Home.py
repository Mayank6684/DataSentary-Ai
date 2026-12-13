"""CleanData AI — Home page."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

from utils.ui import apply_theme, db_status, hero, kpi_cards, score_donut

st.set_page_config(page_title="Home · CleanData AI", page_icon="🧹", layout="wide")
apply_theme()
hero(
    "Welcome to CleanData AI",
    "Upload any dataset and we profile it, flag quality issues, score it, clean it with your approval, "
    "detect anomalies, and turn it into SQL-powered business insight.",
)

status = db_status()
dataset_count, score_metric, latest_score = "—", "—", None
recent = pd.DataFrame()
if status.get("ok"):
    try:
        from config.database import session_scope
        from database.models import DatasetVersion
        from services.dataset_service import list_summaries
        from sqlalchemy import select

        with session_scope() as s:
            summaries = list_summaries(s, limit=8)
            dataset_count = f"{len(summaries):,}" if summaries else "0"
            latest_score = s.scalar(
                select(DatasetVersion.quality_score)
                .where(DatasetVersion.quality_score.is_not(None))
                .order_by(DatasetVersion.created_at.desc())
                .limit(1)
            )
            recent = pd.DataFrame(summaries)
    except Exception:
        pass
if latest_score is not None:
    score_metric = f"{latest_score:.1f} / 100"

kpi_cards([
    ("Database", "Connected 🟢" if status.get("ok") else "Unavailable 🔴", "#059669" if status.get("ok") else "#dc2626"),
    ("Datasets stored", dataset_count, "#2563eb"),
    ("Latest quality score", score_metric, "#d97706"),
    ("Pipeline", "Upload → Clean → Analyse", "#0ea5e9"),
])

left, right = st.columns([3, 1.4])
with left:
    st.markdown("### 🚀 Start here — pick a step")
    steps = [
        ("📤", "Upload Dataset", "pages/2_Upload_Dataset.py"),
        ("🔎", "Data Explorer", "pages/3_Data_Explorer.py"),
        ("📊", "Data Profiling", "pages/4_Data_Profiling.py"),
        ("🛡️", "Quality Analysis", "pages/5_Quality_Analysis.py"),
        ("🧽", "Data Cleaning", "pages/6_Data_Cleaning.py"),
        ("🤖", "ML Anomaly Detection", "pages/7_ML_Anomaly_Detection.py"),
        ("📈", "Analytics Dashboard", "pages/8_Analytics_Dashboard.py"),
        ("🕘", "Cleaning History", "pages/9_Cleaning_History.py"),
        ("📥", "Reports & Export", "pages/10_Reports_Export.py"),
    ]
    routes = {
        "Upload Dataset": "Upload_Dataset", "Data Explorer": "Data_Explorer",
        "Data Profiling": "Data_Profiling", "Quality Analysis": "Quality_Analysis",
        "Data Cleaning": "Data_Cleaning", "ML Anomaly Detection": "ML_Anomaly_Detection",
        "Analytics Dashboard": "Analytics_Dashboard", "Cleaning History": "Cleaning_History",
        "Reports & Export": "Reports_Export",
    }
    for row_start in range(0, len(steps), 3):
        cols = st.columns(3)
        for col, (icon, label, path) in zip(cols, steps[row_start:row_start + 3]):
            with col:
                st.markdown(
                    f'<div class="cd-step"><div class="ic">{icon}</div><div class="nm">{label}</div>'
                    f'<a class="cd-open" href="{routes[label]}" target="_self">Open →</a></div>',
                    unsafe_allow_html=True,
                )
with right:
    st.markdown("### 🎯 Latest quality")
    if latest_score is not None:
        st.markdown(score_donut(float(latest_score), "latest score"), unsafe_allow_html=True)
        st.caption("From the most recently scored dataset version. Run Quality Analysis to update it.")
    else:
        st.markdown(
            '<div class="cd-card">No score yet.<br><br>1️⃣ Upload a dataset<br>2️⃣ Open <b>Quality Analysis</b><br>3️⃣ Click <b>Run</b></div>',
            unsafe_allow_html=True,
        )

if not recent.empty:
    st.markdown("### 📁 Recent datasets")
    st.dataframe(
        recent[["name", "original_filename", "file_format", "row_count", "column_count", "status", "created_at"]],
        use_container_width=True,
    )
else:
    st.markdown(
        '<div class="cd-card">📂 <b>No datasets yet.</b> Head to <b>Upload Dataset</b> and drop a CSV, Excel, or Parquet file — '
        "it profiles instantly and your original file stays untouched.</div>",
        unsafe_allow_html=True,
    )
