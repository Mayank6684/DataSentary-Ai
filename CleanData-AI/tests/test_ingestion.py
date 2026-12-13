"""Phase 2 ingestion tests: formats, encoding, delimiter, errors, raw immutability."""
import io
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.ingestion.loader import IngestionError, list_excel_sheets, load_dataframe  # noqa: E402
from services import dataset_service  # noqa: E402

SAMPLE_CSV = b"id,name,value,when\n1,Alice,10.5,2024-01-01\n2,Bob,,2024-01-02\n3,alice,7.0,2024-01-03\n"


def make_xlsx_bytes() -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame({"a": [1, 2], "b": ["x", "y"]}).to_excel(writer, sheet_name="First", index=False)
        pd.DataFrame({"c": [9]}).to_excel(writer, sheet_name="Second", index=False)
    return buf.getvalue()


def make_parquet_bytes() -> bytes:
    buf = io.BytesIO()
    pd.DataFrame({"a": [1, 2, 3], "b": ["p", "q", "r"]}).to_parquet(buf, index=False)
    return buf.getvalue()


def test_load_csv_basic():
    df, meta = load_dataframe(SAMPLE_CSV, "sample.csv")
    assert df.shape == (3, 4)
    assert meta["file_format"] == "csv"
    assert meta["delimiter"] == ","
    assert df.loc[1, "name"] == "Bob"


def test_load_csv_semicolon_delimiter():
    df, meta = load_dataframe(b"a;b;c\n1;2;3\n4;5;6\n", "semi.csv")
    assert list(df.columns) == ["a", "b", "c"]
    assert meta["delimiter"] == ";"


def test_load_csv_latin1_encoding():
    raw = "name,city\nJosé,São Paulo\nRenée,Montréal\n".encode("latin-1")
    df, meta = load_dataframe(raw, "latin.csv")
    assert meta["encoding"] != "utf-8-sig" or "José" in df["name"].tolist()
    assert "José" in df["name"].tolist()


def test_load_csv_no_header():
    df, _ = load_dataframe(b"1,10\n2,20\n", "nohead.csv", has_header=False)
    assert list(df.columns) == ["col_1", "col_2"]
    assert df.shape == (2, 2)


def test_load_excel_sheet_selection():
    data = make_xlsx_bytes()
    assert list_excel_sheets(data) == ["First", "Second"]
    df1, meta1 = load_dataframe(data, "book.xlsx", sheet_name="First")
    assert list(df1.columns) == ["a", "b"]
    assert meta1["sheet_name"] == "First"
    df2, _ = load_dataframe(data, "book.xlsx", sheet_name="Second")
    assert list(df2.columns) == ["c"]


def test_load_parquet():
    df, meta = load_dataframe(make_parquet_bytes(), "data.parquet")
    assert df.shape == (3, 2)
    assert meta["file_format"] == "parquet"


def test_empty_and_corrupt_and_unsupported_raise():
    with pytest.raises(IngestionError):
        load_dataframe(b"", "empty.csv")
    with pytest.raises(IngestionError):
        load_dataframe(b"a,b\n", "headers_only.csv")  # no data rows
    with pytest.raises(IngestionError):
        load_dataframe(b"not a zip", "fake.xlsx")
    with pytest.raises(IngestionError):
        load_dataframe(b"{}", "data.json")


def test_duplicate_and_empty_column_names_normalized():
    df, meta = load_dataframe(b"a,a,\n1,2,3\n", "dup.csv")
    assert list(df.columns) == ["a", "a_2", "col_3"]
    assert meta["has_header"] is True


def test_raw_upload_never_overwrites_and_hash_stable():
    info = dataset_service.save_raw_upload(SAMPLE_CSV, "sample.csv")
    path = info["absolute_path"]
    original = path.read_bytes()
    assert len(info["sha256"]) == 64
    # re-saving same filename creates a new file, original untouched
    info2 = dataset_service.save_raw_upload(SAMPLE_CSV, "sample.csv")
    assert info2["absolute_path"] != path
    assert path.read_bytes() == original == SAMPLE_CSV
    for p in (path, info2["absolute_path"]):
        p.unlink()
        p.parent.rmdir()


def test_register_and_profile_roundtrip_in_db():
    from config.database import check_database, session_scope
    from services import profiling_service

    if not check_database()["ok"]:
        pytest.skip("PostgreSQL unavailable")
    df, meta = load_dataframe(SAMPLE_CSV, "sample.csv")
    raw_info = dataset_service.save_raw_upload(SAMPLE_CSV, "sample.csv")
    dataset_id = None
    try:
        with session_scope() as s:
            dataset = dataset_service.register_dataset(
                s, name="phase2-test-dataset", original_filename="sample.csv",
                file_format="csv", raw_info=raw_info, df=df, ingest_meta=meta,
            )
            dataset_id = dataset.id
            version = dataset_service.latest_version(s, dataset.id)
            result = profiling_service.profile_and_save(s, dataset.id, version.id, df)
            assert result["dataset_stats"]["row_count"] == 3
            profiles = profiling_service.load_profiles(s, dataset.id, version.id)
            assert len(profiles) == 4
            loaded, _ = dataset_service.load_active_dataframe(s, dataset.id)
            assert loaded.shape == (3, 4)
    finally:
        # cleanup: DB rows cascade, staging/raw files removed
        if dataset_id is not None:
            from sqlalchemy import delete

            from database.models import Dataset

            with session_scope() as s:
                s.execute(delete(Dataset).where(Dataset.id == dataset_id))
                s.commit()
            import shutil

            from config.settings import settings

            shutil.rmtree(settings.raw_dir / str(dataset_id), ignore_errors=True)
            shutil.rmtree(settings.staging_dir / str(dataset_id), ignore_errors=True)
