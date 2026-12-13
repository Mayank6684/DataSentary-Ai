"""Cleaning service (Phase 4): executes approved actions as a new version.

Creates a CleaningRun + CleaningAction rows, writes the cleaned dataset to
data/processed/<dataset_id>/v<n>.parquet, registers a new DatasetVersion,
scores before/after, and persists remaining quality issues for the new version.
Reproducing a run replays its saved config onto its source version, producing
yet another new version — nothing is ever overwritten.
"""
from __future__ import annotations

import uuid
from pathlib import Path

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config.settings import PROJECT_ROOT, settings
from core.cleaning.engine import apply_cleaning
from core.quality.scorer import score_dataset
from database.models import CleaningAction, CleaningRun, DatasetVersion
from services import dataset_service, quality_service


def _next_version_number(session: Session, dataset_id: uuid.UUID) -> int:
    current = session.scalar(
        select(func.max(DatasetVersion.version_number)).where(DatasetVersion.dataset_id == dataset_id)
    )
    return int(current or 0) + 1


def execute_cleaning_run(
    session: Session,
    dataset_id: uuid.UUID,
    source_version_id: uuid.UUID,
    source_df: pd.DataFrame,
    actions: list[dict],
    reproduced_from: str | None = None,
) -> dict:
    settings.ensure_data_dirs()
    cleaned, results = apply_cleaning(source_df, actions)
    before = score_dataset(source_df)
    after = score_dataset(cleaned)

    version_number = _next_version_number(session, dataset_id)
    dest_dir = settings.processed_dir / str(dataset_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"v{version_number}.parquet"
    cleaned.to_parquet(dest, index=False)
    try:
        rel_path = str(dest.relative_to(PROJECT_ROOT))
    except ValueError:
        rel_path = str(dest)

    run = CleaningRun(
        dataset_id=dataset_id,
        source_version_id=source_version_id,
        status="completed",
        quality_before=before["score"],
        quality_after=after["score"],
        config={
            "actions": actions,
            "source_version_id": str(source_version_id),
            **({"reproduced_from": reproduced_from} if reproduced_from else {}),
        },
    )
    session.add(run)
    session.flush()
    for r in results:
        session.add(
            CleaningAction(
                cleaning_run_id=run.id,
                action_type=r["action_type"],
                column_name=r["column"],
                parameters=r["parameters"],
                affected_rows=r["affected_rows"],
                approved=True,
            )
        )
    version = DatasetVersion(
        dataset_id=dataset_id,
        version_number=version_number,
        kind="cleaned",
        file_path=rel_path,
        row_count=int(len(cleaned)),
        column_count=int(len(cleaned.columns)),
        quality_score=after["score"],
        metadata_json={"source_version_id": str(source_version_id), "cleaning_run_id": str(run.id)},
    )
    session.add(version)
    session.commit()
    session.refresh(run)
    session.refresh(version)

    # Persist remaining issues for the cleaned version (also refreshes its score).
    quality_service.run_quality_and_save(session, dataset_id, version.id, cleaned)
    return {
        "run": run,
        "version": version,
        "results": results,
        "quality_before": before,
        "quality_after": after,
        "cleaned": cleaned,
    }


def reproduce_run(session: Session, cleaning_run_id: uuid.UUID) -> dict:
    """Replay a saved run's config onto its source version as a brand-new version."""
    run = session.get(CleaningRun, cleaning_run_id)
    if run is None:
        raise ValueError("Cleaning run not found.")
    actions = (run.config or {}).get("actions") or []
    if not actions or run.source_version_id is None:
        raise ValueError("Run has no saved actions or source version to reproduce from.")
    df, _ = dataset_service.load_version_dataframe(session, run.source_version_id)
    return execute_cleaning_run(
        session, run.dataset_id, run.source_version_id, df, actions,
        reproduced_from=str(run.id),
    )


def list_runs(session: Session, dataset_id: uuid.UUID) -> list[dict]:
    rows = session.scalars(
        select(CleaningRun).where(CleaningRun.dataset_id == dataset_id).order_by(CleaningRun.created_at.desc())
    ).all()
    return [
        {
            "id": str(r.id),
            "status": r.status,
            "quality_before": r.quality_before,
            "quality_after": r.quality_after,
            "action_count": len((r.config or {}).get("actions", [])),
            "created_at": str(r.created_at),
            "config": r.config or {},
        }
        for r in rows
    ]


def load_run_actions(session: Session, cleaning_run_id: uuid.UUID) -> list[dict]:
    rows = session.scalars(
        select(CleaningAction).where(CleaningAction.cleaning_run_id == cleaning_run_id)
    ).all()
    return [
        {
            "action_type": r.action_type,
            "column": r.column_name,
            "parameters": r.parameters or {},
            "affected_rows": r.affected_rows,
            "approved": r.approved,
        }
        for r in rows
    ]
