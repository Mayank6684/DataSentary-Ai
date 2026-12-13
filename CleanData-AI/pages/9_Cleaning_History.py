"""CleanData AI — Cleaning History page (Phase 4): lineage & reproducibility."""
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
from core.cleaning.engine import CleaningError
from services import cleaning_service
from utils.ui import apply_theme, dataset_selector, empty_state, page_header

st.set_page_config(page_title="Cleaning History · CleanData AI", page_icon="🧹", layout="wide")
apply_theme()
page_header(
    "Cleaning History",
    "Every cleaning run with its actions, parameters, affected rows, and before/after scores. Runs can be reproduced as new versions.",
    phase="Phase 4 · Cleaning Engine",
)

dataset_id = dataset_selector()
if dataset_id:
    uid = uuid.UUID(dataset_id)
    with session_scope() as s:
        runs = cleaning_service.list_runs(s, uid)
    if not runs:
        empty_state("No cleaning runs yet for this dataset. Use **Data Cleaning** to preview and approve transformations.")
        st.stop()

    table = pd.DataFrame(
        [
            {
                "run_id": r["id"][:8] + "…",
                "created_at": r["created_at"][:19],
                "status": r["status"],
                "actions": r["action_count"],
                "quality_before": r["quality_before"],
                "quality_after": r["quality_after"],
            }
            for r in runs
        ]
    )
    st.dataframe(table, use_container_width=True)

    labels = {f"{r['created_at'][:19]} · run {r['id'][:8]} · {r['quality_before']:.1f} → {r['quality_after']:.1f}": r for r in runs}
    chosen_label = st.selectbox("Inspect run", list(labels.keys()))
    chosen = labels[chosen_label]
    run_id = uuid.UUID(chosen["id"])

    with session_scope() as s:
        actions = cleaning_service.load_run_actions(s, run_id)
    if actions:
        st.markdown("### Actions")
        rows = [
            {
                "action": a["action_type"],
                "column": a["column"],
                "parameters": str(a["parameters"]),
                "affected_rows": a["affected_rows"],
                "approved": a["approved"],
            }
            for a in actions
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True)
    with st.expander("Saved run configuration (JSON)"):
        st.json(chosen["config"])

    st.markdown("### Reproduce this run")
    st.caption("Replays the saved actions onto the original source version and saves the result as a brand-new version — existing versions are never overwritten.")
    if st.button("Reproduce run (creates new version)", type="primary"):
        try:
            with session_scope() as s:
                outcome = cleaning_service.reproduce_run(s, run_id)
            st.cache_data.clear()
            st.success(
                f"Reproduced as version v{outcome['version'].version_number} "
                f"(new run `{outcome['run'].id}`), quality {outcome['quality_before']['score']:.1f} → {outcome['quality_after']['score']:.1f}."
            )
            st.balloons()
        except (CleaningError, ValueError) as exc:
            st.error(str(exc))
