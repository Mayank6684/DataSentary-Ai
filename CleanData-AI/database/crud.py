"""CRUD operations for CleanData AI metadata (Phase 1 surface)."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models import Dataset, DatasetVersion, Project


def create_project(session: Session, name: str, description: str | None = None, config: dict | None = None) -> Project:
    project = Project(name=name, description=description, config=config or {})
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


def get_or_create_default_project(session: Session) -> Project:
    project = session.scalar(select(Project).where(Project.name == "Default Project"))
    if project is None:
        project = Project(name="Default Project", description="Created automatically on first use", config={})
        session.add(project)
        session.commit()
        session.refresh(project)
    return project


def create_dataset(session: Session, **fields: Any) -> Dataset:
    dataset = Dataset(**fields)
    session.add(dataset)
    session.commit()
    session.refresh(dataset)
    return dataset


def get_dataset(session: Session, dataset_id: str | uuid.UUID) -> Dataset | None:
    return session.get(Dataset, uuid.UUID(str(dataset_id)) if not isinstance(dataset_id, uuid.UUID) else dataset_id)


def list_datasets(session: Session, limit: int = 100) -> list[Dataset]:
    return list(session.scalars(select(Dataset).order_by(Dataset.created_at.desc()).limit(limit)))


def add_dataset_version(session: Session, dataset_id: uuid.UUID, **fields: Any) -> DatasetVersion:
    version = DatasetVersion(dataset_id=dataset_id, **fields)
    session.add(version)
    session.commit()
    session.refresh(version)
    return version


def count_datasets(session: Session) -> int:
    return int(session.scalar(select(func.count()).select_from(Dataset)) or 0)
