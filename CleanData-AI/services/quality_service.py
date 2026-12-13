"""Quality service: detect issues, score, persist to PostgreSQL."""
from __future__ import annotations

import uuid

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from core.profiling.profiler import infer_column_type
from core.quality.detector import detect_issues
from core.quality.scorer import score_dataset
from database.models import DatasetVersion, QualityIssue


def run_quality_and_save(
    session: Session,
    dataset_id: uuid.UUID,
    version_id: uuid.UUID | None,
    df: pd.DataFrame,
    rules=(),
    key_columns: list[str] | None = None,
    weights: dict | None = None,
    detect_outliers: bool = True,
) -> dict:
    """Detect + score; replace open issues for this version; store score on the version."""
    types = {c: infer_column_type(df[c]) for c in df.columns}
    issues = detect_issues(df, types, rules=rules, key_columns=key_columns, detect_outliers=detect_outliers)
    scores = score_dataset(df, types, rules=rules, key_columns=key_columns, weights=weights)

    stmt = delete(QualityIssue).where(QualityIssue.dataset_id == dataset_id)
    if version_id:
        stmt = stmt.where(QualityIssue.version_id == version_id)
    session.execute(stmt)
    for issue in issues:
        session.add(
            QualityIssue(
                dataset_id=dataset_id,
                version_id=version_id,
                column_name=issue["column_name"],
                issue_type=issue["issue_type"],
                severity=issue["severity"],
                issue_count=issue["issue_count"],
                description=issue["description"],
                recommended_correction=issue["recommended_correction"],
                sample_record_refs=issue["sample_record_refs"],
                status="open",
            )
        )
    if version_id:
        version = session.get(DatasetVersion, version_id)
        if version is not None:
            version.quality_score = scores["score"]
    session.commit()
    return {"issues": issues, "scores": scores}


def load_issues(session: Session, dataset_id: uuid.UUID, version_id: uuid.UUID | None = None) -> list[dict]:
    stmt = select(QualityIssue).where(QualityIssue.dataset_id == dataset_id)
    if version_id:
        stmt = stmt.where(QualityIssue.version_id == version_id)
    rows = session.scalars(stmt.order_by(QualityIssue.severity.desc(), QualityIssue.issue_count.desc())).all()
    return [
        {
            "id": str(r.id),
            "column_name": r.column_name,
            "issue_type": r.issue_type,
            "severity": r.severity,
            "issue_count": r.issue_count,
            "description": r.description,
            "recommended_correction": r.recommended_correction,
            "sample_record_refs": r.sample_record_refs or {},
            "status": r.status,
        }
        for r in rows
    ]
