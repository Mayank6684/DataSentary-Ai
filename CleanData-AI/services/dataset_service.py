"""Dataset registration & storage service (Phase 2).

Raw uploads go to data/raw/<dataset_id>/<safe filename> and are NEVER modified.
A staging Parquet copy speeds up exploration. PostgreSQL stores paths/metadata only.
"""
from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

import pandas as pd
from sqlalchemy.orm import Session

from config.settings import PROJECT_ROOT, settings
from core.ingestion.loader import IngestionError
from database import crud
from database.models import Dataset, DatasetVersion
from utils.helpers import safe_filename


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def _resolve(rel_or_abs: str) -> Path:
    p = Path(rel_or_abs)
    return p if p.is_absolute() else PROJECT_ROOT / p


def save_raw_upload(data: bytes, filename: str, dataset_id: uuid.UUID | None = None) -> dict:
    """Persist original bytes once under a fresh UUID directory. Returns metadata."""
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise IngestionError(f"File is {len(data) / 1e6:.1f} MB; limit is {settings.max_upload_mb} MB.")
    dataset_id = dataset_id or uuid.uuid4()
    dest_dir = settings.raw_dir / str(dataset_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / safe_filename(filename)
    if dest.exists():  # never overwrite an existing raw file
        dest = dest_dir / f"{uuid.uuid4().hex[:8]}_{dest.name}"
    dest.write_bytes(data)
    return {
        "dataset_id": dataset_id,
        "file_path": _rel(dest),
        "absolute_path": dest,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size_bytes": len(data),
    }


def save_staging_parquet(df: pd.DataFrame, dataset_id: uuid.UUID, version: int = 1) -> str:
    dest_dir = settings.staging_dir / str(dataset_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"v{version}.parquet"
    df.to_parquet(dest, index=False)
    return _rel(dest)


def register_dataset(
    session: Session,
    *,
    name: str,
    original_filename: str,
    file_format: str,
    raw_info: dict,
    df: pd.DataFrame,
    ingest_meta: dict,
) -> Dataset:
    """Create Dataset + v1 (raw) version rows; write staging parquet."""
    settings.ensure_data_dirs()
    project = crud.get_or_create_default_project(session)
    dataset = crud.create_dataset(
        session,
        project_id=project.id,
        name=name,
        original_filename=original_filename,
        file_path=raw_info["file_path"],
        file_format=file_format,
        file_size_bytes=raw_info["size_bytes"],
        row_count=int(len(df)),
        column_count=int(len(df.columns)),
        checksum_sha256=raw_info["sha256"],
        status="profiled",
        metadata_json={
            "ingestion": {k: (str(v) if not isinstance(v, (str, int, float, bool, list)) else v) for k, v in ingest_meta.items()},
        },
    )
    staging_rel = save_staging_parquet(df, dataset.id, version=1)
    crud.add_dataset_version(
        session,
        dataset.id,
        version_number=1,
        kind="raw",
        file_path=raw_info["file_path"],
        row_count=int(len(df)),
        column_count=int(len(df.columns)),
        checksum_sha256=raw_info["sha256"],
        metadata_json={"staging_parquet": staging_rel},
    )
    session.refresh(dataset)
    return dataset


def latest_version(session: Session, dataset_id: uuid.UUID):
    from sqlalchemy import select

    from database.models import DatasetVersion

    return session.scalar(
        select(DatasetVersion)
        .where(DatasetVersion.dataset_id == dataset_id)
        .order_by(DatasetVersion.version_number.desc())
        .limit(1)
    )


def load_active_dataframe(session: Session, dataset_id: uuid.UUID) -> tuple[pd.DataFrame, dict]:
    """Load latest version: prefer staging parquet, else parse the raw file."""
    version = latest_version(session, dataset_id)
    if version is None:
        raise IngestionError("Dataset has no versions.")
    staging_rel = (version.metadata_json or {}).get("staging_parquet")
    if staging_rel and _resolve(staging_rel).exists():
        return pd.read_parquet(_resolve(staging_rel)), {"source": "staging_parquet", "version": version.version_number}
    from core.ingestion.loader import load_dataframe

    raw_path = _resolve(version.file_path)
    df, meta = load_dataframe(raw_path.read_bytes(), raw_path.name)
    meta.update(source="raw", version=version.version_number)
    return df, meta


def load_version_dataframe(session: Session, version_id: uuid.UUID) -> tuple[pd.DataFrame, dict]:
    """Load a specific dataset version.

    Tries the version's own file, then its staging parquet, then falls back to
    the dataset's raw upload file. Raises a clear, actionable error when none of
    these files exist on the current instance (e.g. a fresh Streamlit Cloud
    container that never processed this dataset).
    """
    from core.ingestion.loader import load_dataframe

    version = session.get(DatasetVersion, version_id)
    if version is None:
        raise IngestionError("Dataset version not found.")

    candidates: list[tuple[str, Path]] = []
    candidates.append(("version file", _resolve(version.file_path)))
    meta = version.metadata_json or {}
    staging_rel = meta.get("staging_parquet")
    if staging_rel:
        candidates.append(("staging parquet", _resolve(staging_rel)))

    for label, p in candidates:
        try:
            if p.suffix.lower() == ".parquet" and p.exists():
                return pd.read_parquet(p), {"source": label, "version": version.version_number}
            data = p.read_bytes()
            df, load_meta = load_dataframe(data, p.name)
            load_meta.update(source=label, version=version.version_number)
            return df, load_meta
        except FileNotFoundError:
            continue

    # Last resort: fall back to the dataset's raw upload file.
    dataset = session.get(Dataset, version.dataset_id)
    if dataset and dataset.file_path:
        raw_path = _resolve(dataset.file_path)
        try:
            data = raw_path.read_bytes()
            df, load_meta = load_dataframe(data, raw_path.name)
            load_meta.update(source="raw", version=version.version_number)
            return df, load_meta
        except FileNotFoundError:
            pass

    raise IngestionError(
        "Dataset file is not available on this instance. "
        "Please re-upload the dataset so processed files are regenerated."
    )


def list_summaries(session: Session, limit: int = 100) -> list[dict]:
    rows = crud.list_datasets(session, limit=limit)
    return [
        {
            "id": str(d.id),
            "name": d.name,
            "original_filename": d.original_filename,
            "file_format": d.file_format,
            "row_count": d.row_count,
            "column_count": d.column_count,
            "status": d.status,
            "created_at": str(d.created_at) if d.created_at else None,
        }
        for d in rows
    ]


def save_edited_version(
    session: Session,
    dataset_id: uuid.UUID,
    source_version_id: uuid.UUID,
    edited_df: pd.DataFrame,
) -> DatasetVersion:
    """Persist an interactively edited dataframe as a new 'edited' version.

    The raw file and every prior version stay untouched. The edited frame is
    written to data/processed/<dataset_id>/v<n>.parquet and registered as a
    new DatasetVersion row so profiling/quality/analytics can run on it.
    """
    settings.ensure_data_dirs()
    version_number = _next_version_number_local(session, dataset_id)

    dest_dir = settings.processed_dir / str(dataset_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"v{version_number}.parquet"
    edited_df.to_parquet(dest, index=False)
    try:
        rel_path = str(dest.relative_to(PROJECT_ROOT))
    except ValueError:
        rel_path = str(dest)

    version = DatasetVersion(
        dataset_id=dataset_id,
        version_number=version_number,
        kind="edited",
        file_path=rel_path,
        row_count=int(len(edited_df)),
        column_count=int(len(edited_df.columns)),
        metadata_json={"source_version_id": str(source_version_id)},
    )
    session.add(version)
    session.commit()
    session.refresh(version)
    return version


def _next_version_number_local(session: Session, dataset_id: uuid.UUID) -> int:
    from sqlalchemy import func

    from database.models import DatasetVersion

    current = session.scalar(
        select(func.max(DatasetVersion.version_number)).where(DatasetVersion.dataset_id == dataset_id)
    )
    return int(current or 0) + 1
