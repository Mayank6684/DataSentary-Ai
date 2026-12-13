"""CleanData AI — Settings page."""
from __future__ import annotations
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import streamlit as st
from utils.ui import apply_theme, db_status, empty_state, page_header

st.set_page_config(page_title="Settings · CleanData AI", page_icon="🧹", layout="wide")
apply_theme()
page_header("Settings", "Database status, storage paths, upload limits, and quality-score weights. (Phase 1 + expanded later)")

from config.settings import settings
st.markdown("### Connection & storage")
st.write(f"**Database:** {settings.postgres_db} @ {settings.postgres_host}:{settings.postgres_port} (user: {settings.postgres_user})")
st.write(f"**Environment:** {settings.app_env} · **Max upload:** {settings.max_upload_mb} MB")
for label, path in [("Raw", settings.raw_dir), ("Staging", settings.staging_dir), ("Processed", settings.processed_dir), ("Models", settings.models_dir), ("Reports", settings.reports_dir)]:
    st.write(f"**{label}:** `{path}` — exists: {path.exists()}")
with st.expander("Quality score weights (configurable; Phase 3)"):
    st.write("Completeness 0.30 · Uniqueness 0.20 · Validity 0.20 · Type consistency 0.15 · Standardization 0.15")
    st.caption("Project-defined methodology, not a universal industry standard.")
if st.button("Re-check database health"):
    st.cache_data.clear()
    st.rerun()

