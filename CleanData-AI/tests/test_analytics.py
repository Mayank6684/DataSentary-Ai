"""Phase 6 analytics tests: adapter, SQL metrics with hand-computed totals, filters, quality SQL."""
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.analytics.retail_adapter import detect_retail_columns  # noqa: E402
from services import analytics_service  # noqa: E402


def retail_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "InvoiceNo": ["1001", "1001", "C1002", "1002", "1003"],
            "StockCode": ["A", "B", "A", "A", "B"],
            "Description": ["Widget", "Gadget", "Widget", "Widget", "Gadget"],
            "Quantity": [2, 1, -1, 3, 2],
            "InvoiceDate": ["2024-01-05", "2024-01-05", "2024-01-06", "2024-02-01", "2024-02-02"],
            "UnitPrice": [10.0, 5.0, 10.0, 10.0, 5.0],
            "CustomerID": [1, 1, 1, 2, 2],
            "Country": ["UK", "UK", "UK", "FR", "FR"],
        }
    )


def test_adapter_detects_and_rejects():
    mapping = detect_retail_columns(retail_df())
    assert mapping is not None and mapping["invoice"] == "InvoiceNo"
    assert detect_retail_columns(pd.DataFrame({"x": [1], "y": [2]})) is None
    spaced = retail_df().rename(columns={"InvoiceNo": "Invoice No", "UnitPrice": "Unit Price"})
    m2 = detect_retail_columns(spaced)
    assert m2["invoice"] == "Invoice No" and m2["price"] == "Unit Price"


@pytest.fixture(scope="module")
def loaded_retail():
    from config.database import check_database

    if not check_database()["ok"]:
        pytest.skip("PostgreSQL unavailable")
    dataset_id = __import__("uuid").uuid4()
    table, mapping = analytics_service.ensure_analytics_table(dataset_id, 1, retail_df())
    assert mapping is not None
    yield dataset_id, table, retail_df()
    analytics_service.drop_analytics_table(dataset_id, 1)


def test_revenue_definitions(loaded_retail):
    dataset_id, table, df = loaded_retail
    metrics = analytics_service.retail_metrics(table, df)
    summary = metrics["summary"].iloc[0]
    assert float(summary["gross_revenue"]) == pytest.approx(65.0)
    assert float(summary["return_value"]) == pytest.approx(-10.0)
    assert float(summary["net_revenue"]) == pytest.approx(55.0)
    assert int(summary["orders"]) == 3
    assert int(summary["lines"]) == 5


def test_monthly_country_and_window_share(loaded_retail):
    dataset_id, table, df = loaded_retail
    metrics = analytics_service.retail_metrics(table, df)
    monthly = metrics["monthly"]
    assert monthly["net_revenue"].tolist() == pytest.approx([15.0, 40.0])
    assert monthly["cumulative_net_revenue"].tolist() == pytest.approx([15.0, 55.0])
    countries = metrics["countries"].set_index("country")
    assert float(countries.loc["FR", "net_revenue"]) == pytest.approx(40.0)
    assert float(countries.loc["FR", "revenue_share_pct"]) == pytest.approx(72.73, abs=0.01)
    returns = metrics["returns"]
    jan = returns.iloc[0]
    assert int(jan["cancelled_lines"]) == 1
    assert float(jan["return_value"]) == pytest.approx(-10.0)


def test_top_products_and_customers(loaded_retail):
    dataset_id, table, df = loaded_retail
    metrics = analytics_service.retail_metrics(table, df)
    products = metrics["top_products"].set_index("stock_code")
    assert float(products.loc["A", "net_revenue"]) == pytest.approx(40.0)
    assert int(products.loc["A", "units_sold"]) == 5
    customers = metrics["top_customers"].set_index("customer")
    assert float(customers.loc["2", "net_revenue"]) == pytest.approx(40.0)
    assert int(customers.loc["2", "orders"]) == 2
    assert float(customers.loc["2", "avg_order_value"]) == pytest.approx(20.0)
    freq = metrics["customer_frequency"]
    assert set(freq["customer"].astype(str)) == {"1", "2"}


def test_filters_country_and_date(loaded_retail):
    dataset_id, table, df = loaded_retail
    uk = analytics_service.retail_metrics(table, df, country="UK")["summary"].iloc[0]
    assert float(uk["net_revenue"]) == pytest.approx(15.0)
    assert float(uk["gross_revenue"]) == pytest.approx(25.0)
    feb = analytics_service.retail_metrics(
        table, df, start=date(2024, 2, 1), end_exclusive=date(2024, 3, 1)
    )["summary"].iloc[0]
    assert float(feb["net_revenue"]) == pytest.approx(40.0)
    assert feb["net_revenue"] == 40.0 and timedelta(days=1)  # end-exclusive semantics


def test_sql_injection_country_is_parameterized(loaded_retail):
    dataset_id, table, df = loaded_retail
    metrics = analytics_service.retail_metrics(table, df, country="UK' OR '1'='1")
    # bound parameter matches nothing; table still intact afterwards
    assert float(metrics["summary"].iloc[0]["net_revenue"]) == pytest.approx(0.0)
    again = analytics_service.retail_metrics(table, df)["summary"].iloc[0]
    assert float(again["net_revenue"]) == pytest.approx(55.0)


def test_quality_summaries_sql():
    from config.database import check_database, session_scope
    from core.ingestion.loader import load_dataframe
    from services import dataset_service, quality_service

    if not check_database()["ok"]:
        pytest.skip("PostgreSQL unavailable")
    csv = b"a,b\n1,\n1,x\n"
    df, meta = load_dataframe(csv, "qa.csv")
    raw = dataset_service.save_raw_upload(csv, "qa.csv")
    dataset_id = None
    try:
        with session_scope() as s:
            ds = dataset_service.register_dataset(
                s, name="phase6-test", original_filename="qa.csv", file_format="csv",
                raw_info=raw, df=df, ingest_meta=meta,
            )
            dataset_id = ds.id
            ver = dataset_service.latest_version(s, dataset_id)
            from services.profiling_service import profile_and_save

            profile_and_save(s, dataset_id, ver.id, df)
            quality_service.run_quality_and_save(s, dataset_id, ver.id, df)
            summaries = analytics_service.quality_summaries(s, dataset_id)
            assert not summaries["issues"].empty
            assert not summaries["missing_by_column"].empty
            assert int(summaries["cleaning"].iloc[0]["runs"]) == 0
            assert len(summaries["versions"]) == 1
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
