"""SQLAlchemy ORM models for CleanData AI (PostgreSQL).

Tables: projects, datasets, dataset_versions, column_profiles,
quality_issues, validation_rules, cleaning_runs, cleaning_actions,
ml_runs, anomaly_records.

UUID primary keys, JSONB config columns, created/updated timestamps,
foreign keys with cascade deletes from datasets down to child records.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JSONVariant = JSON().with_variant(JSONB, "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class Project(TimestampMixin, Base):
    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    config: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)

    datasets: Mapped[list["Dataset"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Dataset(TimestampMixin, Base):
    __tablename__ = "datasets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False, comment="Raw storage path; never a DB blob")
    file_format: Mapped[str] = mapped_column(String(20), nullable=False)  # csv|xlsx|xls|parquet
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    column_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(30), default="uploaded", nullable=False, index=True)
    metadata_json: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)

    project: Mapped[Project | None] = relationship(back_populates="datasets")
    versions: Mapped[list["DatasetVersion"]] = relationship(back_populates="dataset", cascade="all, delete-orphan")
    column_profiles: Mapped[list["ColumnProfile"]] = relationship(back_populates="dataset", cascade="all, delete-orphan")
    quality_issues: Mapped[list["QualityIssue"]] = relationship(back_populates="dataset", cascade="all, delete-orphan")
    cleaning_runs: Mapped[list["CleaningRun"]] = relationship(back_populates="dataset", cascade="all, delete-orphan")
    ml_runs: Mapped[list["MlRun"]] = relationship(back_populates="dataset", cascade="all, delete-orphan")


class DatasetVersion(TimestampMixin, Base):
    __tablename__ = "dataset_versions"
    __table_args__ = (UniqueConstraint("dataset_id", "version_number", name="uq_dataset_version"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="raw")  # raw|cleaned|staging
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    column_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)

    dataset: Mapped[Dataset] = relationship(back_populates="versions")


class ColumnProfile(TimestampMixin, Base):
    __tablename__ = "column_profiles"
    __table_args__ = (Index("ix_column_profiles_dataset_col", "dataset_id", "column_name"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    column_name: Mapped[str] = mapped_column(String(255), nullable=False)
    inferred_type: Mapped[str] = mapped_column(String(50), nullable=False, default="unknown")  # numeric|categorical|date|boolean|text
    stats: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)

    dataset: Mapped[Dataset] = relationship(back_populates="column_profiles")


class QualityIssue(TimestampMixin, Base):
    __tablename__ = "quality_issues"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    column_name: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    issue_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="medium", index=True)  # low|medium|high|critical
    issue_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_correction: Mapped[str | None] = mapped_column(Text, nullable=True)
    sample_record_refs: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False, index=True)  # open|resolved|ignored

    dataset: Mapped[Dataset] = relationship(back_populates="quality_issues")


class ValidationRule(TimestampMixin, Base):
    __tablename__ = "validation_rules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=True, index=True
    )
    rule_name: Mapped[str] = mapped_column(String(255), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(80), nullable=False)
    column_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    parameters: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    dataset: Mapped[Dataset | None] = relationship()


class CleaningRun(TimestampMixin, Base):
    __tablename__ = "cleaning_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True
    )
    result_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(30), default="planned", nullable=False, index=True)
    quality_before: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_after: Mapped[float | None] = mapped_column(Float, nullable=True)
    config: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False, comment="Full reproducible run config")

    dataset: Mapped[Dataset] = relationship(back_populates="cleaning_runs")
    actions: Mapped[list["CleaningAction"]] = relationship(back_populates="cleaning_run", cascade="all, delete-orphan")


class CleaningAction(TimestampMixin, Base):
    __tablename__ = "cleaning_actions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    cleaning_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cleaning_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action_type: Mapped[str] = mapped_column(String(80), nullable=False)
    column_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    parameters: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)
    affected_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    cleaning_run: Mapped[CleaningRun] = relationship(back_populates="actions")


class MlRun(TimestampMixin, Base):
    __tablename__ = "ml_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="SET NULL"), nullable=True
    )
    model_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)  # isolation_forest|lof|statistical
    config: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)
    model_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    anomaly_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    dataset: Mapped[Dataset] = relationship(back_populates="ml_runs")
    anomalies: Mapped[list["AnomalyRecord"]] = relationship(back_populates="ml_run", cascade="all, delete-orphan")


class AnomalyRecord(TimestampMixin, Base):
    __tablename__ = "anomaly_records"
    __table_args__ = (Index("ix_anomaly_ml_run_status", "ml_run_id", "review_status"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    ml_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ml_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    record_ref: Mapped[str] = mapped_column(String(255), nullable=False, index=True, comment="Row index / business key reference")
    anomaly_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    detection_method: Mapped[str] = mapped_column(String(50), nullable=False)
    features: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(30), default="pending", nullable=False, index=True
    )  # pending|genuine|suspicious|excluded

    ml_run: Mapped[MlRun] = relationship(back_populates="anomalies")


def create_all(engine) -> None:
    """Create tables if absent. Alembic is preferred in production."""
    Base.metadata.create_all(bind=engine)
