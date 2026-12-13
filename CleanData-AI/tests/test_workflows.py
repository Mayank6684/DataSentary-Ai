"""Phase 8 end-to-end workflow: upload → profile → quality → clean → ML → SQL analytics → reports.

Uses a small retail-shaped CSV with known totals; asserts the full acceptance chain
on real PostgreSQL rows, with analytics tables and files cleaned up afterwards.
"""
import io
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

def _retail_csv() -> bytes:
    lines = [
        "InvoiceNo,StockCode,Description,Quantity,InvoiceDate,UnitPrice,CustomerID,Country",
        "1001,A,Widget,2,2024-01-05,10.0,1,UK",
        "1001,B,Gadget,1,2024-01-05,5.0,1,UK",
        "C1002,A,Widget,-1,2024-01-06,10.0,1,UK",
        "1002,A,Widget,3,2024-02-01,10.0,2,FR",
        "1002,A,Widget,3,2024-02-01,10.0,2,FR",
        "1003,B,Gadget,,2024-02-02,5.0,2,FR",
    ]
    # normal filler rows so ML detectors have >=10 rows after cleaning
    for i in range(12):
        lines.append(f"200{i},A,Widget,1,2024-03-01,10.0,3,UK")
    return ("\n".join(lines) + "\n").encode()


RETAIL_CSV = _retail_csv()


def test_full_workflow():
    from config.database import check_database, session_scope
    from core.ingestion.loader import load_dataframe
    from services import analytics_service, cleaning_service, dataset_service, ml_service, profiling_service, quality_service, report_service

    if not check_database()["ok"]:
        pytest.skip("PostgreSQL unavailable")
    df, meta = load_dataframe(RETAIL_CSV, "retail.csv")
    raw = dataset_service.save_raw_upload(RETAIL_CSV, "retail.csv")
    original_hash = raw["sha256"]
    dataset_id = None
    try:
        with session_scope() as s:
            # register + profile
            ds = dataset_service.register_dataset(
                s, name="e2e-retail", original_filename="retail.csv", file_format="csv",
                raw_info=raw, df=df, ingest_meta=meta,
            )
            dataset_id = ds.id
            v1 = dataset_service.latest_version(s, dataset_id)
            profile = profiling_service.profile_and_save(s, dataset_id, v1.id, df)
            assert profile["dataset_stats"]["type_counts"].get("date") == 1

            # quality (business key InvoiceNo+StockCode duplicates the repeated line)
            q = quality_service.run_quality_and_save(s, dataset_id, v1.id, df, key_columns=["InvoiceNo", "StockCode"])
            assert q["scores"]["score"] < 100
            assert {i["issue_type"] for i in q["issues"]} >= {"missing_values", "duplicate_rows"}

            # clean: median-impute Quantity, drop exact dup -> new version
            outcome = cleaning_service.execute_cleaning_run(
                s, dataset_id, v1.id, df,
                [
                    {"action_type": "impute_missing", "column": "Quantity", "method": "median"},
                    {"action_type": "drop_duplicates", "keep": "first"},
                ],
            )
            assert outcome["version"].version_number == 2
            assert outcome["quality_after"]["score"] > outcome["quality_before"]["score"]
            cleaned = outcome["cleaned"]
            assert len(cleaned) == 17 and cleaned["Quantity"].isna().sum() == 0

            # ML on cleaned version (flags something or at least persists a run)
            ml = ml_service.run_detection(
                s, dataset_id, outcome["version"].id, cleaned, "statistical",
                ["Quantity", "UnitPrice"], config={},
            )
            assert ml["run"].model_type == "statistical"

            # SQL analytics on cleaned retail data; oracle = Σ qty×price over cleaned rows
            expected_net = float((pd.to_numeric(cleaned["Quantity"]) * pd.to_numeric(cleaned["UnitPrice"])).sum())
            table, mapping = analytics_service.ensure_analytics_table(dataset_id, 2, cleaned)
            assert mapping is not None
            try:
                metrics = analytics_service.retail_metrics(table, cleaned)
                assert float(metrics["summary"].iloc[0]["net_revenue"]) == pytest.approx(expected_net)
            finally:
                analytics_service.drop_analytics_table(dataset_id, 2)

            # reports from saved state
            report = report_service.build_report_data(s, dataset_id, outcome["version"].id)
            assert report_service.pdf_bytes(report)[:4] == b"%PDF"
            workbook = report_service.workbook_bytes(s, report)
            with pd.ExcelFile(io.BytesIO(workbook)) as xls:
                assert "cleaned_data" in xls.sheet_names
            assert raw["absolute_path"].read_bytes() == RETAIL_CSV  # original untouched
            assert __import__("hashlib").sha256(RETAIL_CSV).hexdigest() == original_hash
    finally:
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
            shutil.rmtree(settings.processed_dir / str(dataset_id), ignore_errors=True)
            for joblib_file in settings.models_dir.glob(f"*.joblib"):
                joblib_file.unlink(missing_ok=True)
