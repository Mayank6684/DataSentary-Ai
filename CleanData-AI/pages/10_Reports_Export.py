"""CleanData AI — Reports & Export page (Phase 7)."""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st
from sqlalchemy import select

from config.database import session_scope
from database.models import DatasetVersion
from services import analytics_service, report_service
from utils.ui import apply_theme, dataset_selector, page_header

st.set_page_config(page_title="Reports & Export · CleanData AI", page_icon="🧹", layout="wide")
apply_theme()
page_header(
    "Reports & Export",
    "Download the cleaned dataset, a full Excel workbook, the PDF quality report, and supporting CSVs — all generated from saved runs.",
    phase="Phase 7 · Reports",
)

dataset_id = dataset_selector()
if dataset_id:
    uid = uuid.UUID(dataset_id)
    with session_scope() as s:
        versions = s.scalars(
            select(DatasetVersion).where(DatasetVersion.dataset_id == uid)
            .order_by(DatasetVersion.version_number.desc())
        ).all()
        version_rows = [{"id": str(v.id), "number": v.number if hasattr(v, 'number') else v.version_number, "kind": v.kind} for v in versions]
    v_labels = {f"v{r['number']} · {r['kind']}": r for r in version_rows}
    chosen = v_labels[st.selectbox("Version to export", list(v_labels.keys()))]

    with session_scope() as s:
        report = report_service.build_report_data(s, uid, uuid.UUID(chosen["id"]))

    ds, sc = report["dataset"], report["scores"]
    st.markdown(
        f"**{ds['name']}** · v{report['version']['number']} ({report['version']['kind']}) · "
        f"{len(report['df']):,} rows × {len(report['df'].columns)} columns · "
        f"quality score **{sc['score']}** · {len(report['issues'])} issue groups · "
        f"{len(report['cleaning_runs'])} cleaning runs · {len(report['ml_runs'])} ML runs"
    )
    stem = f"cleandata_{Path(ds['name']).stem}_v{report['version']['number']}"

    d1, d2 = st.columns(2)
    d1.download_button("⬇ Cleaned CSV", report_service.cleaned_csv_bytes(report), f"{stem}.csv", "text/csv", type="primary")
    d2.download_button("⬇ Cleaned Excel (.xlsx)", report_service.cleaned_excel_bytes(report), f"{stem}.xlsx")
    d3, d4 = st.columns(2)
    d3.download_button("⬇ PDF quality report", report_service.pdf_bytes(report), f"{stem}_quality_report.pdf", "application/pdf", type="primary")
    with session_scope() as s:
        workbook = report_service.workbook_bytes(s, report)
        anomalies = report_service.anomalies_df(s, report)
    d4.download_button("⬇ Full workbook (data + issues + history + anomalies)", workbook, f"{stem}_workbook.xlsx")

    e1, e2 = st.columns(2)
    e1.download_button("⬇ Anomaly report (CSV)", anomalies.to_csv(index=False).encode("utf-8"), f"{stem}_anomalies.csv", "text/csv")
    cleaning_hist = pd.DataFrame(report["cleaning_runs"])
    e2.download_button(
        "⬇ Cleaning history (CSV)",
        (cleaning_hist.to_csv(index=False) if not cleaning_hist.empty else "no cleaning runs\n").encode("utf-8"),
        f"{stem}_cleaning_history.csv", "text/csv",
    )
    with st.expander("Version quality trail"):
        with session_scope() as s:
            trail = analytics_service.quality_summaries(s, uid)["versions"]
        st.dataframe(trail, use_container_width=True)
