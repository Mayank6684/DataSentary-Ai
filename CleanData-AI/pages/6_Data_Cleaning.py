"""CleanData AI — Data Cleaning page (Phase 4).

Flow: build actions → preview (affected rows + before/after quality) →
explicit approval → execute as a NEW dataset version. The original version
file is never modified, and every action is logged for reproducibility.
"""
from __future__ import annotations

import hashlib
import json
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
from core.cleaning.engine import CleaningError, apply_cleaning
from core.profiling.profiler import infer_column_type
from core.quality.detector import is_identifier_like
from core.quality.scorer import score_dataset
from database.models import DatasetVersion
from services import dataset_service
from utils.ui import apply_theme, dataset_selector, empty_state, page_header

st.set_page_config(page_title="Data Cleaning · CleanData AI", page_icon="🧹", layout="wide")
apply_theme()
page_header(
    "Data Cleaning",
    "Propose transformations, preview their impact, approve them, then save as a new version.",
    phase="Phase 4 · Cleaning Engine",
)


@st.cache_data(show_spinner="Loading version…")
def load_version_cached(version_id: str) -> pd.DataFrame:
    with session_scope() as s:
        df, _ = dataset_service.load_version_dataframe(s, uuid.UUID(version_id))
    return df


dataset_id = dataset_selector()
if dataset_id:
    uid = uuid.UUID(dataset_id)
    with session_scope() as s:
        versions = s.scalars(
            select(DatasetVersion).where(DatasetVersion.dataset_id == uid)
            .order_by(DatasetVersion.version_number.desc())
        ).all()
        version_rows = [
            {"id": str(v.id), "number": v.version_number, "kind": v.kind,
             "rows": v.row_count, "cols": v.column_count, "score": v.quality_score}
            for v in versions
        ]
    if not version_rows:
        empty_state("This dataset has no versions yet.")
        st.stop()

    v_labels = {f"v{r['number']} · {r['kind']} · {r['rows']}×{r['cols']}" + (f" · score {r['score']:.1f}" if r["score"] is not None else ""): r for r in version_rows}
    chosen_label = st.selectbox("Source version", list(v_labels.keys()), index=0)
    chosen = v_labels[chosen_label]
    df = load_version_cached(chosen["id"])
    prefix = f"{dataset_id}_{chosen['id']}"
    types = {c: infer_column_type(df[c]) for c in df.columns}

    st.caption(f"Source: {len(df):,} rows × {len(df.columns)} columns. Nothing is changed until you approve and execute.")

    # --- action builder -------------------------------------------------------
    st.markdown("### 1 · Missing values")
    for col in df.columns:
        missing = int(df[col].isna().sum())
        if not missing:
            continue
        id_like = is_identifier_like(col)
        options = ["preserve"]
        if not id_like:
            options += ["mean", "median", "mode"]
        options += ["constant", "ffill", "bfill"]
        method = st.selectbox(
            f"{col} — {missing:,} missing" + (" · identifier-like: statistical imputation disabled" if id_like else ""),
            options, key=f"imp_{prefix}_{col}",
        )
        if method == "constant":
            st.text_input("Replacement value", value="", key=f"const_{prefix}_{col}")

    st.markdown("### 2 · Standardization & types")
    normalize_names = st.checkbox("Normalize column names to snake_case", key=f"names_{prefix}")
    for col in df.columns:
        ctype = types[col]
        left, mid, right = st.columns(3)
        if ctype in ("categorical", "text"):
            left.checkbox(f"Trim whitespace · {col}", key=f"trim_{prefix}_{col}")
            mid.selectbox(f"Case · {col}", ["none", "lower", "upper", "title"], key=f"case_{prefix}_{col}")
        else:
            left.caption(f"{col} ({ctype})")
            mid.caption("")
        if ctype == "date":
            right.selectbox(
                f"Date format · {col}", ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S"],
                key=f"datefmt_{prefix}_{col}",
            )
        else:
            right.selectbox(f"Convert · {col}", ["keep", "numeric", "date", "text"], key=f"conv_{prefix}_{col}")

    st.markdown("### 3 · Outliers (numeric columns)")
    st.caption("Default is no treatment. 'Remove' needs the extra confirmation below; originals are preserved regardless.")
    for col in df.columns:
        if types[col] != "numeric":
            continue
        c1, c2 = st.columns(2)
        c1.selectbox(f"Method · {col}", ["none", "iqr", "zscore", "robust_zscore"], key=f"outm_{prefix}_{col}")
        c2.selectbox(f"Treatment · {col}", ["cap", "flag", "remove"], key=f"outt_{prefix}_{col}")

    st.markdown("### 4 · Duplicates")
    exact_dedup = st.checkbox("Remove exact duplicate rows", key=f"dedup_{prefix}")
    dedup_cols = st.multiselect("…or duplicates on selected columns", list(df.columns), key=f"dedupcols_{prefix}")
    dedup_keep = st.radio("Keep", ["first", "last"], horizontal=True, key=f"dedupkeep_{prefix}")

    def build_actions() -> list[dict]:
        acts: list[dict] = []
        for col in df.columns:
            method = st.session_state.get(f"imp_{prefix}_{col}", "preserve")
            if method != "preserve":
                a = {"action_type": "impute_missing", "column": col, "method": method}
                if method == "constant":
                    a["value"] = st.session_state.get(f"const_{prefix}_{col}", "")
                acts.append(a)
        for col in df.columns:
            if st.session_state.get(f"trim_{prefix}_{col}"):
                acts.append({"action_type": "trim_whitespace", "column": col})
            case = st.session_state.get(f"case_{prefix}_{col}", "none")
            if case != "none":
                acts.append({"action_type": "normalize_case", "column": col, "case": case})
            if types[col] == "date":
                acts.append({"action_type": "standardize_dates", "column": col,
                             "format": st.session_state.get(f"datefmt_{prefix}_{col}", "%Y-%m-%d")})
            conv = st.session_state.get(f"conv_{prefix}_{col}", "keep")
            if conv != "keep":
                acts.append({"action_type": "convert_type", "column": col, "target": conv})
        for col in df.columns:
            if types[col] != "numeric":
                continue
            om = st.session_state.get(f"outm_{prefix}_{col}", "none")
            if om != "none":
                acts.append({"action_type": "outlier_treatment", "column": col, "method": om,
                             "treatment": st.session_state.get(f"outt_{prefix}_{col}", "cap")})
        if dedup_cols:
            acts.append({"action_type": "drop_duplicates", "columns": dedup_cols, "keep": dedup_keep})
        elif exact_dedup:
            acts.append({"action_type": "drop_duplicates", "keep": dedup_keep})
        if normalize_names:
            acts.append({"action_type": "normalize_column_names"})
        return acts

    # --- preview ---------------------------------------------------------------
    if st.button("Build preview", type="primary"):
        actions = build_actions()
        if not actions:
            st.warning("No transformations selected — pick at least one action above.")
            st.session_state.pop("clean_preview", None)
        else:
            try:
                cleaned, results = apply_cleaning(df, actions)
                fingerprint = hashlib.sha256(json.dumps(actions, sort_keys=True, default=str).encode()).hexdigest()
                st.session_state["clean_preview"] = {
                    "actions": actions,
                    "results": results,
                    "fingerprint": fingerprint,
                    "dataset_id": dataset_id,
                    "version_id": chosen["id"],
                    "score_before": score_dataset(df)["score"],
                    "score_after": score_dataset(cleaned)["score"],
                    "head": cleaned.head(20),
                    "rows_before": len(df),
                    "rows_after": len(cleaned),
                }
            except CleaningError as exc:
                st.error(str(exc))
                st.session_state.pop("clean_preview", None)

    preview = st.session_state.get("clean_preview")
    current_fp = hashlib.sha256(json.dumps(build_actions(), sort_keys=True, default=str).encode()).hexdigest()
    if preview and preview["dataset_id"] == dataset_id and preview["version_id"] == chosen["id"]:
        st.markdown("### Preview")
        if preview["fingerprint"] != current_fp:
            st.warning("Selections changed since the preview — click **Build preview** again before executing.")
        m1, m2, m3 = st.columns(3)
        m1.metric("Rows", f"{preview['rows_before']:,} → {preview['rows_after']:,}")
        m2.metric("Quality score", f"{preview['score_before']:.1f} → {preview['score_after']:.1f}", delta=f"{preview['score_after'] - preview['score_before']:+.1f}")
        m3.metric("Actions", f"{len(preview['actions'])}")
        from utils.ui import before_after_bars

        before_after_bars(preview["score_before"], preview["score_after"])
        st.write("")
        st.dataframe(pd.DataFrame(preview["results"])[["action_type", "column", "method", "affected_rows", "detail"]], use_container_width=True)
        st.caption("Cleaned preview (first rows):")
        st.dataframe(preview["head"], use_container_width=True)

        approved = st.checkbox("I approve these transformations")
        removes_rows = any(
            a["action_type"] == "drop_duplicates" or (a["action_type"] == "outlier_treatment" and a.get("treatment") == "remove")
            for a in preview["actions"]
        )
        confirmed = True
        if removes_rows:
            confirmed = st.checkbox("I understand rows will be removed in the NEW version (original preserved)")
        can_execute = approved and confirmed and preview["fingerprint"] == current_fp
        if st.button("Execute approved actions (creates new version)", type="primary", disabled=not can_execute):
            from services import cleaning_service

            try:
                with session_scope() as s:
                    outcome = cleaning_service.execute_cleaning_run(
                        s, uid, uuid.UUID(chosen["id"]), df, preview["actions"]
                    )
                st.session_state.pop("clean_preview", None)
                st.cache_data.clear()
                st.success(
                    f"Created version v{outcome['version'].version_number} (run `{outcome['run'].id}`). "
                    f"Quality {preview['score_before']:.1f} → {outcome['version'].quality_score:.1f}. "
                    "Original version untouched. See Cleaning History for lineage."
                )
                st.balloons()
            except CleaningError as exc:
                st.error(str(exc))
    else:
        empty_state("Configure actions above, then click **Build preview**. Execution requires preview + explicit approval.")
