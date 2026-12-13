"""CleanData AI — ML Anomaly Detection page (Phase 5).

Isolation Forest, Local Outlier Factor, and statistical detection with
human review. Anomalies are flagged only — never deleted or altered.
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
from sqlalchemy import select

from config.database import session_scope
from core.ml.detectors import DetectorError, run_detector
from core.ml.evaluation import evaluate_predictions, generate_synthetic_dataset
from core.ml.features import FeatureError, candidate_categorical_features, candidate_numeric_features
from database.models import DatasetVersion
from services import dataset_service, ml_service
from utils.ui import apply_theme, dataset_selector, empty_state, page_header
from visualizations.anomaly_charts import score_distribution_fig

st.set_page_config(page_title="ML Anomaly Detection · CleanData AI", page_icon="🧹", layout="wide")
apply_theme()
page_header(
    "ML Anomaly Detection",
    "Isolation Forest, Local Outlier Factor, and statistical detection. Flagged records go to human review — nothing is auto-deleted.",
    phase="Phase 5 · ML Engine",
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
        version_rows = [{"id": str(v.id), "number": v.version_number, "kind": v.kind} for v in versions]
    if not version_rows:
        empty_state("This dataset has no versions yet.")
        st.stop()
    v_labels = {f"v{r['number']} · {r['kind']}": r for r in version_rows}
    chosen = v_labels[st.selectbox("Dataset version", list(v_labels.keys()))]
    df = load_version_cached(chosen["id"])

    numeric_candidates = candidate_numeric_features(df)
    st.caption(
        f"{len(df):,} rows × {len(df.columns)} columns · {len(numeric_candidates)} numeric candidate features "
        "(identifier-like columns are excluded as predictors)."
    )

    # --- run configuration -----------------------------------------------------
    st.markdown("### Configure & run")
    derive_retail = st.checkbox("Derive Amount = Quantity × UnitPrice if present", value=False)
    include_cat = st.checkbox("Include low-cardinality categorical features (one-hot)", value=False)
    cat_candidates = candidate_categorical_features(df) if include_cat else []
    all_candidates = numeric_candidates + [c for c in cat_candidates if c not in numeric_candidates]
    selected_features = st.multiselect(
        "Features", all_candidates, default=numeric_candidates,
        help="Identifier-like columns (id/code/key…) are never offered as predictors.",
    )

    model_label = st.radio(
        "Model", ["Isolation Forest", "Local Outlier Factor", "Statistical (IQR + robust z)"], horizontal=True,
    )
    model_type = {"Isolation Forest": "isolation_forest", "Local Outlier Factor": "lof", "Statistical (IQR + robust z)": "statistical"}[model_label]
    config: dict = {}
    c1, c2, c3 = st.columns(3)
    if model_type in ("isolation_forest", "lof"):
        config["contamination"] = c1.slider("Contamination (expected anomaly share)", 0.01, 0.30, 0.05, step=0.01)
    if model_type == "isolation_forest":
        config["n_estimators"] = c2.slider("Trees (n_estimators)", 50, 500, 200, step=50)
        config["random_state"] = int(c3.number_input("Random state", value=42, step=1))
    elif model_type == "lof":
        config["n_neighbors"] = c2.slider("Neighbors (k)", 2, 50, 20, step=1)
        c3.caption("LOF runs transductively on this dataset (novelty=False).")
    else:
        config["iqr_factor"] = float(c1.number_input("IQR factor", value=1.5, step=0.1))
        config["z_threshold"] = float(c2.number_input("Robust |z| threshold", value=3.0, step=0.5))

    if st.button("Run anomaly detection", type="primary", disabled=not selected_features):
        if model_type == "lof" and config.get("n_neighbors", 20) >= len(df):
            st.error(f"Neighbors must be < row count ({len(df)}).")
        else:
            try:
                with session_scope() as s:
                    outcome = ml_service.run_detection(
                        s, uid, uuid.UUID(chosen["id"]), df, model_type, selected_features,
                        config=config, include_categorical=include_cat, derive_retail=derive_retail,
                    )
                run = outcome["run"]
                st.session_state["last_ml_run_id"] = str(run.id)
                st.success(
                    f"{ml_service.MODEL_LABELS[model_type]} flagged {run.anomaly_count:,} of {len(df):,} records "
                    f"({100 * run.anomaly_count / max(len(df), 1):.1f}%). Run `{run.id}` saved. "
                    "Review each anomaly below — records are preserved."
                )
                if outcome["feature_meta"]["dropped"]:
                    st.caption(f"Dropped features: {outcome['feature_meta']['dropped']}")
                st.plotly_chart(score_distribution_fig(outcome["scores"], outcome["mask"]), use_container_width=True)
                st.rerun()
            except (FeatureError, DetectorError, ValueError) as exc:
                st.error(str(exc))

    # --- past runs & review ------------------------------------------------------
    st.markdown("### Past runs & anomaly review")
    with session_scope() as s:
        runs = ml_service.list_runs(s, uid)
    if not runs:
        empty_state("No ML runs yet for this dataset. Configure a model above and run detection.")
    else:
        labels = {f"{r['created_at'][:19]} · {r['model_label']} · {r['anomaly_count']:,} anomalies": r for r in runs}
        last_id = st.session_state.get("last_ml_run_id")
        default_idx = next((i for i, r in enumerate(runs) if r["id"] == last_id), 0)
        chosen_run = labels[st.selectbox("ML run", list(labels.keys()), index=default_idx)]
        with st.expander("Run configuration"):
            st.json(chosen_run["config"])
            st.write(f"Metrics: {chosen_run['metrics']} · Model file: `{chosen_run['model_path'] or '— (statistical/LOF: none persisted)'}`")
            st.caption("No ground-truth labels exist for real data — precision/recall are not reported here. Use human review.")

        with session_scope() as s:
            anomalies = ml_service.load_anomalies(s, uuid.UUID(chosen_run["id"]))
        if anomalies:
            status_counts = pd.Series([a["review_status"] for a in anomalies]).value_counts().to_dict()
            st.caption(f"Review status counts: {status_counts}")
            show_labels = {
                f"row {a['record_ref']} · score {a['anomaly_score']:.3f} · {a['review_status']}": a for a in anomalies
            }
            picked_label = st.selectbox("Anomaly to review", list(show_labels.keys()))
            picked = show_labels[picked_label]
            pos = int(picked["record_ref"])
            st.write(f"**Reason:** {picked['reason'] or '—'}")
            st.write(f"**Features:** {picked['features']}")
            if 0 <= pos < len(df):
                st.caption("Source record:")
                st.dataframe(df.iloc[[pos]], use_container_width=True)
            b1, b2, b3, b4 = st.columns(4)
            for col, label, status in [(b1, "Mark genuine", "genuine"), (b2, "Mark suspicious", "suspicious"), (b3, "Exclude from analysis", "excluded"), (b4, "Reset to pending", "pending")]:
                if col.button(label, key=f"rev_{picked['id']}_{status}"):
                    with session_scope() as s:
                        ml_service.set_review_status(s, uuid.UUID(picked["id"]), status)
                    st.success(f"Record {picked['record_ref']} marked '{status}' (record itself unchanged).")
                    st.rerun()
            table = pd.DataFrame(
                [{"row": a["record_ref"], "score": round(a["anomaly_score"], 4), "status": a["review_status"], "reason": a["reason"]} for a in anomalies]
            )
            st.dataframe(table, use_container_width=True)
        else:
            st.info("This run flagged no anomalies.")

    # --- synthetic evaluation demo ------------------------------------------------
    with st.expander("Synthetic evaluation demo (known labels — illustrative only)"):
        st.caption("Generates data with planted anomalies so precision/recall/F1 can be computed honestly. Not an estimate for your real dataset.")
        if st.button("Evaluate all three detectors on synthetic data"):
            X, y = generate_synthetic_dataset()
            rows = []
            for mtype, cfg in [("isolation_forest", {"contamination": 0.05}), ("lof", {"contamination": 0.05}), ("statistical", {})]:
                mask, _, _, _ = run_detector(mtype, X, cfg)
                metrics = evaluate_predictions(y, mask)
                rows.append({"model": ml_service.MODEL_LABELS[mtype], **{k: metrics[k] for k in ("precision", "recall", "f1")},
                             **metrics["confusion_matrix"]})
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
