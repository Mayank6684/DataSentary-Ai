"""Phase 7 report tests: PDF/Excel/CSV bytes generated from real saved runs."""
import io
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture()
def report_env():
    from config.database import check_database, session_scope
    from core.ingestion.loader import load_dataframe
    from services import dataset_service, profiling_service, quality_service, report_service

    if not check_database()["ok"]:
        pytest.skip("PostgreSQL unavailable")
    csv = b"city,amount\n NYC ,10.0\nnyc,\nNYC,30.0\n"
    df, meta = load_dataframe(csv, "r.csv")
    raw = dataset_service.save_raw_upload(csv, "r.csv")
    with session_scope() as s:
        ds = dataset_service.register_dataset(
            s, name="phase7-test", original_filename="r.csv", file_format="csv",
            raw_info=raw, df=df, ingest_meta=meta,
        )
        ver = dataset_service.latest_version(s, ds.id)
        profiling_service.profile_and_save(s, ds.id, ver.id, df)
        quality_service.run_quality_and_save(s, ds.id, ver.id, df)
        report = report_service.build_report_data(s, ds.id, ver.id)
        yield ds.id, ver.id, report, s
        from sqlalchemy import delete

        from database.models import Dataset

        s.execute(delete(Dataset).where(Dataset.id == ds.id))
        s.commit()
    import shutil

    from config.settings import settings

    shutil.rmtree(settings.raw_dir / str(ds.id), ignore_errors=True)
    shutil.rmtree(settings.staging_dir / str(ds.id), ignore_errors=True)


def test_pdf_report_bytes(report_env):
    from services.report_service import pdf_bytes

    _, _, report, _ = report_env
    data = pdf_bytes(report)
    assert data[:4] == b"%PDF"
    assert len(data) > 2000
    assert report["scores"]["score"] is not None
    assert report["dataset"]["name"] == "phase7-test"
    assert len(report["issues"]) >= 1


def test_excel_workbook_sheets(report_env):
    from services.report_service import workbook_bytes

    _, _, report, session = report_env
    data = workbook_bytes(session, report)
    with pd.ExcelFile(io.BytesIO(data)) as xls:
        assert {"cleaned_data", "quality_issues", "column_profiles"} <= set(xls.sheet_names)
        cleaned = pd.read_excel(io.BytesIO(data), sheet_name="cleaned_data")
    assert cleaned.shape == report["df"].shape


def test_csv_export_roundtrip(report_env):
    from services.report_service import cleaned_csv_bytes

    _, _, report, _ = report_env
    out = pd.read_csv(io.BytesIO(cleaned_csv_bytes(report)))
    assert out.shape == report["df"].shape
    assert list(out.columns) == list(report["df"].columns)
