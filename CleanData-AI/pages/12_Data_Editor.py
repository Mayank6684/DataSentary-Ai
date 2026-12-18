"""CleanData AI — Interactive Data Editor (Phase 9).

Manually fix cells in an editable grid, review the diff, and save corrections
as a new dataset version. The raw file and every prior version stay untouched.
"""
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
from utils.ui import (
    apply_theme,
    dataset_selector,
    dataset_versions_cached,
    empty_state,
    page_header,
)

st.set_page_config(page_title="Data Editor · CleanData AI", page_icon="✏️", layout="wide")
apply_theme()
page_header(
    "Data Editor",
    "Fix cells directly in the grid, preview the diff, then save as a new "
    "dataset version — originals are never overwritten.",
    phase="Phase 9 · Interactive Editing",
)


@st.cache_data(show_spinner="Loading version…")
def load_version_cached(version_id: str) -> pd.DataFrame:
    with session_scope() as s:
        df, _ = dataset_service.load_version_dataframe(s, uuid.UUID(version_id))
    return df


dataset_id = dataset_selector()
if not dataset_id:
    st.stop()

uid = uuid.UUID(dataset_id)
version_rows = dataset_versions_cached(dataset_id)
if not version_rows:
    empty_state("This dataset has no versions yet.")
    st.stop()

v_labels = {
    f"v{r['number']} · {r['kind']} · {r['rows']}×{r['cols']}" + (f" · score {r['score']:.1f}" if r["score"] is not None else ""): r
    for r in version_rows
}
chosen_label = st.selectbox("Source version", list(v_labels.keys()), index=0)
chosen = v_labels[chosen_label]

try:
    df = load_version_cached(chosen["id"])
except Exception as exc:
    st.error(f"Could not load dataset: {exc}")
    st.stop()

st.caption(f"Editing {len(df):,} rows × {len(df.columns)} columns — nothing is saved until you confirm.")

edited = st.data_editor(
    df,
    use_container_width=True,
    num_rows="fixed",
    key=f"editor_{dataset_id}_{chosen['id']}",
)

changed = not edited.equals(df)
if changed:
    diff_mask = (edited.astype(str) != df.astype(str)).any(axis=1)
    n_changed_rows = int(diff_mask.sum())
    n_changed_cells = int((edited.astype(str) != df.astype(str)).to_numpy().sum())
    c1, c2, c3 = st.columns(3)
    c1.metric("Changed rows", f"{n_changed_rows:,}")
    c2.metric("Changed cells", f"{n_changed_cells:,}")
    c3.metric("Version", f"v{chosen['number']} → v{chosen['number'] + 1}")

    with st.expander("Preview changed cells (first 50)", expanded=True):
        changed_df = edited[diff_mask].head(50)
        st.dataframe(changed_df, use_container_width=True)

    confirm = st.checkbox("I confirm these edits should become a new version")
    if st.button("Save edits as new version", type="primary", disabled=not confirm):
        with session_scope() as s:
            new_version = dataset_service.save_edited_version(
                s, uid, uuid.UUID(chosen["id"]), edited
            )
        st.cache_data.clear()
        st.success(
            f"Saved as version v{new_version.version_number} "
            f"({n_changed_rows:,} rows / {n_changed_cells:,} cells changed). "
            "Original version untouched."
        )
        st.rerun()
else:
    st.info("Make edits in the grid above — changed cells are highlighted automatically.")
