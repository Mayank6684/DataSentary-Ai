"""CleanData AI — Quality Analysis page (Phase 3)."""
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
from services import dataset_service, quality_service
from utils.ui import apply_theme, dataset_selector, empty_state, page_header

st.set_page_config(page_title="Quality Analysis · CleanData AI", page_icon="🧹", layout="wide")
apply_theme()
page_header(
    "Quality Analysis",
    "Detected issues with severity and affected records, plus the transparent 0–100 quality score.",
    phase="Phase 3 · Quality Engine",
)

SEV_ICON = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}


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

    c1, c2 = st.columns([2, 1])
    key_columns = c1.multiselect("Business-key columns (for duplicate-key detection)", list(df.columns), default=[])
    detect_outliers = c2.checkbox("Detect IQR outliers", value=True)

    if st.button("Run quality analysis & save", type="primary"):
        with session_scope() as s:
            version = dataset_service.latest_version(s, uid)
            result = quality_service.run_quality_and_save(
                s, uid, version.id if version else None, df,
                key_columns=key_columns or None, detect_outliers=detect_outliers,
            )
        st.session_state["quality_result"] = {
            "dataset_id": dataset_id,
            "issues": result["issues"],
            "scores": result["scores"],
        }
        st.success(f"Analysis saved: {len(result['issues'])} issue groups, quality score {result['scores']['score']:.1f}/100.")
        st.rerun()

    # Load saved result: session first, else recompute display from DB issues + stored score
    cached = st.session_state.get("quality_result")
    with session_scope() as s:
        version = dataset_service.latest_version(s, uid)
        saved_issues = quality_service.load_issues(s, uid, version.id if version else None)
        stored_score = version.quality_score if version else None

    if cached and cached["dataset_id"] == dataset_id:
        issues, scores = cached["issues"], cached["scores"]
    elif saved_issues or stored_score is not None:
        from core.quality.scorer import score_dataset

        issues = saved_issues
        scores = score_dataset(df, key_columns=key_columns or None)
        if stored_score is not None and not cached:
            scores = {**scores, "score": stored_score}
    else:
        issues, scores = [], None
        empty_state("No quality analysis saved for this version yet. Choose optional business-key columns and click **Run quality analysis & save**.")

    if scores:
        st.markdown("### 🎯 Quality score")
        from utils.ui import score_showcase

        score_showcase(scores)
        st.write("")
        k1, k2 = st.columns(2)
        k1.metric("Open issue groups", f"{sum(1 for i in issues if i.get('status', 'open') == 'open')}")
        sev_counts = pd.Series([i["severity"] for i in issues]).value_counts() if issues else pd.Series(dtype=int)
        k2.metric("Critical + High", f"{int(sev_counts.get('critical', 0) + sev_counts.get('high', 0))}")

        dims = scores["dimensions"]
        dim_rows = [
            {
                "dimension": name.replace("_", " ").title(),
                "score": d["score"],
                "configured_weight": scores.get("configured_weights", {}).get(name),
                "effective_weight": scores.get("effective_weights", {}).get(name),
                "applicable": d["applicable"],
                "explanation": d["explanation"],
            }
            for name, d in dims.items()
        ]
        dim_df = pd.DataFrame(dim_rows)
        applicable = dim_df[dim_df["applicable"] & dim_df["score"].notna()]
        if len(applicable):
            st.plotly_chart(
                px.bar(x=applicable["dimension"], y=applicable["score"], range_y=[0, 100],
                       labels={"x": "", "y": "Score"}, title="Quality score by dimension"),
                use_container_width=True,
            )
        st.dataframe(dim_df, use_container_width=True)
        st.caption(scores.get("methodology", ""))
        st.caption("Checks applied: " + "; ".join(scores.get("checks_applied", [])))

        with st.expander("Column-level scores"):
            col_rows = [
                {"column": name, "type": c["inferred_type"], "score": c["score"],
                 **{f"{dn}": dv["score"] for dn, dv in c["dimensions"].items()}}
                for name, c in scores.get("columns", {}).items()
            ]
            st.dataframe(pd.DataFrame(col_rows), use_container_width=True)

    if issues:
        st.markdown("### Detected issues")
        f1, f2 = st.columns(2)
        sev_filter = f1.multiselect("Severity", ["critical", "high", "medium", "low"], default=["critical", "high", "medium", "low"])
        type_filter = f2.multiselect("Issue type", sorted({i["issue_type"] for i in issues}), default=sorted({i["issue_type"] for i in issues}))
        shown = [i for i in issues if i["severity"] in sev_filter and i["issue_type"] in type_filter]
        st.caption(f"Showing {len(shown)} of {len(issues)} issue groups")
        table = pd.DataFrame(
            [
                {
                    "": SEV_ICON.get(i["severity"], ""),
                    "severity": i["severity"],
                    "type": i["issue_type"],
                    "column": i["column_name"],
                    "count": i["issue_count"],
                    "description": i["description"],
                    "recommended correction": i.get("recommended_correction"),
                }
                for i in shown
            ]
        )
        st.dataframe(table, use_container_width=True)

        for i in shown:
            label = f"{SEV_ICON.get(i['severity'], '')} {i['issue_type']} · {i['column_name'] or '(dataset)'} · {i['issue_count']:,}"
            with st.expander(label):
                st.write(i["description"])
                st.write(f"**Recommended:** {i.get('recommended_correction')}")
                refs = (i.get("sample_record_refs") or {}).get("row_positions", [])
                if refs:
                    st.caption(f"Affected rows (first {len(refs)} positions): {refs}")
                    st.dataframe(df.iloc[refs].head(10), use_container_width=True)
