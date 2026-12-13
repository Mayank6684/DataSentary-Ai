"""ML service (Phase 5): run detectors, persist runs/anomalies, human review.

Anomalies are flagged for review only — records are never deleted or altered.
IsolationForest models are persisted with joblib; LOF (transductive) and the
statistical detector have no persistent predictive model to save.
"""
from __future__ import annotations

import uuid

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from config.settings import settings
from core.ml.detectors import run_detector
from core.ml.features import derive_retail_features, prepare_features
from database.models import AnomalyRecord, MlRun

REVIEW_STATUSES = ("pending", "genuine", "suspicious", "excluded")
MODEL_LABELS = {"isolation_forest": "Isolation Forest", "lof": "Local Outlier Factor", "statistical": "Statistical (IQR + robust z)"}


def run_detection(
    session: Session,
    dataset_id: uuid.UUID,
    version_id: uuid.UUID | None,
    df: pd.DataFrame,
    model_type: str,
    feature_columns: list[str],
    config: dict | None = None,
    include_categorical: bool = False,
    derive_retail: bool = False,
) -> dict:
    cfg = dict(config or {})
    work = df
    derived: list[str] = []
    if derive_retail:
        work, derived = derive_retail_features(df)
        for c in derived:
            if c not in feature_columns:
                feature_columns = [*feature_columns, c]
    X, feature_meta = prepare_features(work, feature_columns, include_categorical=include_categorical)
    mask, scores, reasons, model = run_detector(model_type, X, cfg)

    run = MlRun(
        dataset_id=dataset_id,
        version_id=version_id,
        model_type=model_type,
        config={**cfg, "features": feature_meta["feature_names"], "requested_features": feature_columns,
                "include_categorical": include_categorical, "derived_features": derived,
                "feature_meta": {k: v for k, v in feature_meta.items() if k != "feature_names"}},
        metrics={"n_rows": int(len(X)), "n_features": int(X.shape[1])},
        anomaly_count=int(mask.sum()),
    )
    session.add(run)
    session.flush()

    model_path = None
    if model is not None and model_type == "isolation_forest":
        settings.ensure_data_dirs()
        dest = settings.models_dir / f"{run.id}.joblib"
        joblib.dump(model, dest)
        try:
            model_path = str(dest.relative_to(settings.project_root))
        except ValueError:
            model_path = str(dest)
        run.model_path = model_path

    anomaly_rows: list[dict] = []
    for pos in np.flatnonzero(np.asarray(mask)):
        row_features = {c: float(X.iloc[pos][c]) for c in X.columns}
        rec = AnomalyRecord(
            ml_run_id=run.id,
            record_ref=str(int(pos)),
            anomaly_score=float(scores[pos]),
            detection_method=model_type,
            features=row_features,
            reason=reasons[pos],
            review_status="pending",
        )
        session.add(rec)
        anomaly_rows.append(rec)
    session.commit()
    session.refresh(run)
    for rec in anomaly_rows:
        session.refresh(rec)
    return {
        "run": run,
        "anomalies": [
            {"id": str(r.id), "record_ref": r.record_ref, "anomaly_score": r.anomaly_score,
             "detection_method": r.detection_method, "features": r.features, "reason": r.reason,
             "review_status": r.review_status}
            for r in anomaly_rows
        ],
        "feature_meta": feature_meta,
        "scores": scores,
        "mask": mask,
    }


def list_runs(session: Session, dataset_id: uuid.UUID) -> list[dict]:
    rows = session.scalars(
        select(MlRun).where(MlRun.dataset_id == dataset_id).order_by(MlRun.created_at.desc())
    ).all()
    return [
        {"id": str(r.id), "model_type": r.model_type, "model_label": MODEL_LABELS.get(r.model_type, r.model_type),
         "anomaly_count": r.anomaly_count, "config": r.config or {}, "metrics": r.metrics or {},
         "model_path": r.model_path, "created_at": str(r.created_at)}
        for r in rows
    ]


def load_anomalies(session: Session, ml_run_id: uuid.UUID, limit: int = 500) -> list[dict]:
    rows = session.scalars(
        select(AnomalyRecord).where(AnomalyRecord.ml_run_id == ml_run_id)
        .order_by(AnomalyRecord.anomaly_score.desc()).limit(limit)
    ).all()
    return [
        {"id": str(r.id), "record_ref": r.record_ref, "anomaly_score": r.anomaly_score,
         "detection_method": r.detection_method, "features": r.features or {},
         "reason": r.reason, "review_status": r.review_status}
        for r in rows
    ]


def set_review_status(session: Session, anomaly_id: uuid.UUID, status: str) -> AnomalyRecord:
    if status not in REVIEW_STATUSES:
        raise ValueError(f"Invalid review status '{status}'. Allowed: {REVIEW_STATUSES}")
    rec = session.get(AnomalyRecord, anomaly_id)
    if rec is None:
        raise ValueError("Anomaly record not found.")
    rec.review_status = status
    session.commit()
    session.refresh(rec)
    return rec
