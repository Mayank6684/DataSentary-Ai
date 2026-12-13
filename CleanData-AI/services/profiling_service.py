"""Profiling service: run profiler, persist column profiles to PostgreSQL."""
from __future__ import annotations

import uuid

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from core.profiling.profiler import profile_dataset
from database.models import ColumnProfile, Dataset


def profile_and_save(
    session: Session,
    dataset_id: uuid.UUID,
    version_id: uuid.UUID | None,
    df: pd.DataFrame,
) -> dict:
    """Profile df and replace column_profiles rows for this dataset+version."""
    result = profile_dataset(df)
    stmt = delete(ColumnProfile).where(
        ColumnProfile.dataset_id == dataset_id,
        ColumnProfile.version_id == version_id if version_id else ColumnProfile.version_id.is_(None),
    )
    session.execute(stmt)
    for col in result["columns"]:
        session.add(
            ColumnProfile(
                dataset_id=dataset_id,
                version_id=version_id,
                column_name=col["column_name"],
                inferred_type=col["inferred_type"],
                stats=col["stats"],
            )
        )
    dataset = session.get(Dataset, dataset_id)
    if dataset is not None:
        dataset.status = "profiled"
    session.commit()
    return result


def load_profiles(session: Session, dataset_id: uuid.UUID, version_id: uuid.UUID | None = None) -> list[dict]:
    stmt = select(ColumnProfile).where(ColumnProfile.dataset_id == dataset_id)
    if version_id:
        stmt = stmt.where(ColumnProfile.version_id == version_id)
    rows = session.scalars(stmt).all()
    return [
        {"column_name": r.column_name, "inferred_type": r.inferred_type, "stats": r.stats or {}}
        for r in rows
    ]
