"""Phase 1 database tests: health check, schema creation, CRUD round-trip, cascade."""
import uuid

import pytest

from config.database import check_database, engine, session_scope
from database import crud
from database.models import Base, Dataset


@pytest.fixture(scope="module", autouse=True)
def database_ready():
    status = check_database()
    if not status["ok"]:
        pytest.skip(f"PostgreSQL unavailable: {status.get('error')}")
    Base.metadata.create_all(bind=engine)
    return status


def test_health_check_ok(database_ready):
    assert database_ready["ok"] is True
    assert "PostgreSQL" in database_ready["version"]


def test_all_tables_created():
    expected = {
        "projects", "datasets", "dataset_versions", "column_profiles",
        "quality_issues", "validation_rules", "cleaning_runs",
        "cleaning_actions", "ml_runs", "anomaly_records",
    }
    assert expected.issubset(set(Base.metadata.tables))


def test_project_dataset_version_roundtrip_and_cascade():
    suffix = uuid.uuid4().hex[:8]
    with session_scope() as s:
        project = crud.create_project(s, name=f"test-project-{suffix}")
        dataset = crud.create_dataset(
            s,
            project_id=project.id,
            name=f"test-dataset-{suffix}",
            original_filename="sample.csv",
            file_path="data/raw/sample.csv",
            file_format="csv",
            row_count=10,
            column_count=3,
        )
        version = crud.add_dataset_version(
            s, dataset.id, version_number=1, kind="raw",
            file_path="data/raw/sample.csv", row_count=10, column_count=3,
        )
        assert version.id is not None
        assert crud.get_dataset(s, dataset.id).name == dataset.name
        assert crud.count_datasets(s) >= 1

        # Cascade: deleting the dataset removes its versions.
        s.delete(s.get(Dataset, dataset.id))
        s.commit()
        assert crud.get_dataset(s, dataset.id) is None
        from sqlalchemy import select
        from database.models import DatasetVersion
        assert s.scalar(select(DatasetVersion).where(DatasetVersion.dataset_id == dataset.id)) is None

        s.delete(s.get(type(project), project.id))
        s.commit()
