"""CleanData AI — Upload Dataset page (Phase 2)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

from config.database import session_scope
from config.settings import settings
from core.ingestion.loader import IngestionError, list_excel_sheets, load_dataframe
from core.profiling.profiler import profile_dataset
from services import dataset_service, profiling_service
from utils.ui import apply_theme, empty_state, page_header

st.set_page_config(page_title="Upload Dataset · CleanData AI", page_icon="🧹", layout="wide")
apply_theme()
page_header(
    "Upload Dataset",
    "CSV, Excel, or Parquet — preview first, then save the original untouched and run profiling.",
    phase="Phase 2 · Ingestion & Profiling",
)

uploaded = st.file_uploader(
    "Drag and drop a dataset",
    type=["csv", "xlsx", "xls", "parquet"],
    accept_multiple_files=False,
)
if uploaded is not None:
    st.caption(f"{uploaded.name} · {uploaded.size / 1024:.1f} KB · limit {settings.max_upload_mb} MB")

sheet_choice = None
sheets: list[str] = []
if uploaded is not None and uploaded.name.lower().endswith((".xlsx", ".xls")):
    try:
        sheets = list_excel_sheets(uploaded.getvalue())
        sheet_choice = st.selectbox("Excel sheet", sheets, index=0)
    except IngestionError as exc:
        st.error(str(exc))

col_a, col_b = st.columns(2)
has_header = col_a.checkbox("First row is a header", value=True)
encoding_choice = col_b.selectbox(
    "CSV encoding", ["auto-detect", "utf-8", "latin-1"], index=0,
    help="Only applies to CSV. Auto-detect tries UTF-8 then charset detection.",
)

load_clicked = st.button("Load & preview", type="primary", disabled=uploaded is None)
if load_clicked and uploaded is not None:
    data = uploaded.getvalue()
    try:
        df, meta = load_dataframe(
            data,
            uploaded.name,
            sheet_name=sheet_choice,
            has_header=has_header,
            encoding=None if encoding_choice == "auto-detect" else encoding_choice,
        )
        st.session_state["pending_upload"] = {
            "data": data,
            "filename": uploaded.name,
            "df": df,
            "meta": meta,
        }
        st.success(f"Loaded {len(df):,} rows × {len(df.columns)} columns.")
    except IngestionError as exc:
        st.session_state.pop("pending_upload", None)
        st.error(str(exc))

pending = st.session_state.get("pending_upload")
if pending is not None:
    df = pending["df"]
    meta = pending["meta"]
    st.markdown("### Preview")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Rows", f"{len(df):,}")
    c2.metric("Columns", f"{len(df.columns):,}")
    c3.metric("Format", meta.get("file_format", ""))
    detail = meta.get("encoding") or meta.get("sheet_name") or (f"delimiter '{meta['delimiter']}'" if "delimiter" in meta else "")
    c4.metric("Detected", str(detail))
    st.dataframe(df.head(20), use_container_width=True)
    with st.expander("Column types & missing values"):
        summary = df.isna().sum().rename("missing").to_frame()
        summary["dtype"] = df.dtypes.astype(str)
        summary["unique"] = df.nunique(dropna=True)
        st.dataframe(summary, use_container_width=True)

    dataset_name = st.text_input("Dataset name", value=Path(pending["filename"]).stem)
    if st.button("Save dataset & run profiling", type="primary"):
        try:
            raw_info = dataset_service.save_raw_upload(pending["data"], pending["filename"])
            with session_scope() as s:
                dataset = dataset_service.register_dataset(
                    s,
                    name=dataset_name or pending["filename"],
                    original_filename=pending["filename"],
                    file_format=meta["file_format"],
                    raw_info=raw_info,
                    df=df,
                    ingest_meta=meta,
                )
                version = dataset_service.latest_version(s, dataset.id)
                result = profiling_service.profile_and_save(s, dataset.id, version.id if version else None, df)
            st.session_state["active_dataset_id"] = str(dataset.id)
            st.session_state.pop("pending_upload", None)
            st.cache_data.clear()
            stats = result["dataset_stats"]
            st.success(
                f"Saved as dataset `{dataset.id}` — {stats['row_count']:,} rows × "
                f"{stats['column_count']} columns, {stats['duplicate_rows_extra']} duplicate rows, "
                f"{stats['total_missing']:,} missing cells. Original stored at `{raw_info['file_path']}` "
                "(never overwritten). Profiles saved to PostgreSQL."
            )
            st.balloons()
            st.rerun()
        except (IngestionError, ValueError) as exc:
            st.error(f"Save failed: {exc}")
else:
    empty_state("Upload a file and click **Load & preview**. Nothing is stored until you confirm the save.")
