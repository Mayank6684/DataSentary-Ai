"""Phase 4 cleaning tests: transformations, guards, reproducibility, persistence."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.cleaning.engine import CleaningError, apply_cleaning  # noqa: E402


def dirty_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Customer ID": [1, 2, 3, 4],
            "amount": [10.0, None, 30.0, None],
            "city": [" NYC ", "nyc", "NYC", "la"],
            "when": ["13/02/2024", "2024-02-03", "bad", "2024-02-05"],
        }
    )


def test_original_dataframe_never_mutated():
    df = dirty_df()
    before = df.copy(deep=True)
    apply_cleaning(df, [{"action_type": "trim_whitespace", "column": "city"}])
    pd.testing.assert_frame_equal(df, before)


def test_impute_median_mean_mode_constant_ffill():
    df = pd.DataFrame({"x": [1.0, None, 3.0, None], "c": ["a", None, "b", None]})
    out, res = apply_cleaning(df, [{"action_type": "impute_missing", "column": "x", "method": "median"}])
    assert out["x"].tolist() == [1.0, 2.0, 3.0, 2.0]
    assert res[0]["affected_rows"] == 2
    out, _ = apply_cleaning(df, [{"action_type": "impute_missing", "column": "x", "method": "mean"}])
    assert out["x"].tolist()[1] == 2.0
    out, _ = apply_cleaning(df, [{"action_type": "impute_missing", "column": "c", "method": "mode"}])
    assert out["c"].tolist()[1] == "a"
    out, _ = apply_cleaning(df, [{"action_type": "impute_missing", "column": "c", "method": "constant", "value": "?"}])
    assert out["c"].tolist()[3] == "?"
    out, res = apply_cleaning(df, [{"action_type": "impute_missing", "column": "x", "method": "ffill"}])
    assert out["x"].tolist()[1] == 1.0 and pd.isna(out["x"].tolist()[3]) is False  # ffill chain: 3
    out, _ = apply_cleaning(df, [{"action_type": "impute_missing", "column": "x", "method": "bfill"}])
    assert out["x"].tolist()[1] == 3.0


def test_statistical_imputation_blocked_on_identifier():
    df = dirty_df()
    with pytest.raises(CleaningError):
        apply_cleaning(df, [{"action_type": "impute_missing", "column": "Customer ID", "method": "mean"}])
    # constant replacement remains available when explicitly chosen
    df2 = pd.DataFrame({"customer_id": [1.0, None, 3.0]})
    out, _ = apply_cleaning(df2, [{"action_type": "impute_missing", "column": "customer_id", "method": "constant", "value": -1}])
    assert out["customer_id"].tolist() == [1.0, -1.0, 3.0]


def test_dedup_exact_and_subset_keep_last():
    df = pd.DataFrame({"k": [1, 1, 1, 2], "v": ["a", "a", "b", "c"]})
    out, res = apply_cleaning(df, [{"action_type": "drop_duplicates", "keep": "first"}])
    assert len(out) == 3 and res[0]["affected_rows"] == 1
    out, res = apply_cleaning(df, [{"action_type": "drop_duplicates", "columns": ["k"], "keep": "last"}])
    assert out["v"].tolist() == ["b", "c"] and res[0]["affected_rows"] == 2


def test_trim_case_date_and_column_names():
    out, res = apply_cleaning(dirty_df(), [
        {"action_type": "trim_whitespace", "column": "city"},
        {"action_type": "normalize_case", "column": "city", "case": "lower"},
        {"action_type": "standardize_dates", "column": "when", "format": "%Y-%m-%d"},
        {"action_type": "normalize_column_names"},
    ])
    assert out["city"].tolist() == ["nyc", "nyc", "nyc", "la"]
    assert out["when"].tolist()[0] == "2024-02-13"   # 13/02/2024 unambiguous DMY
    assert out["when"].isna().sum() == 1                # "bad" -> missing
    assert list(out.columns) == ["customer_id", "amount", "city", "when"]


def test_convert_type():
    df = pd.DataFrame({"n": ["1", "2.5", "oops"], "d": ["2024-01-01", "2024-01-02", "x"]})
    out, _ = apply_cleaning(df, [
        {"action_type": "convert_type", "column": "n", "target": "numeric"},
        {"action_type": "convert_type", "column": "d", "target": "date"},
    ])
    assert out["n"].tolist()[0] == 1 and pd.isna(out["n"].tolist()[2])
    assert str(out["d"].dtype).startswith("datetime")


def test_outlier_cap_flag_remove():
    df = pd.DataFrame({"x": [1, 2, 3, 4, 5, 6, 7, 8, 9, 1000]})
    out, res = apply_cleaning(df, [{"action_type": "outlier_treatment", "column": "x", "method": "iqr", "treatment": "cap", "threshold": 1.5}])
    assert res[0]["affected_rows"] == 1
    assert out["x"].max() < 100
    out, _ = apply_cleaning(df, [{"action_type": "outlier_treatment", "column": "x", "method": "iqr", "treatment": "flag"}])
    assert out["x__outlier"].sum() == 1 and out["x"].max() == 1000  # values preserved
    out, _ = apply_cleaning(df, [{"action_type": "outlier_treatment", "column": "x", "method": "robust_zscore", "treatment": "remove"}])
    assert len(out) == 9
    # z-score with n=10 can never reach 3.0, so use an explicit 2.0 threshold
    out, _ = apply_cleaning(df, [{"action_type": "outlier_treatment", "column": "x", "method": "zscore", "treatment": "cap", "threshold": 2.0}])
    assert out["x"].max() < 1000


def test_reproducible_and_unknown_action_errors():
    df = dirty_df()
    actions = [
        {"action_type": "impute_missing", "column": "amount", "method": "median"},
        {"action_type": "trim_whitespace", "column": "city"},
    ]
    out1, res1 = apply_cleaning(df, actions)
    out2, res2 = apply_cleaning(df, actions)
    pd.testing.assert_frame_equal(out1, out2)
    assert [r["affected_rows"] for r in res1] == [r["affected_rows"] for r in res2]
    with pytest.raises(CleaningError):
        apply_cleaning(df, [{"action_type": "nope"}])
    with pytest.raises(CleaningError):
        apply_cleaning(df, [{"action_type": "trim_whitespace", "column": "missing_col"}])
    with pytest.raises(CleaningError):
        apply_cleaning(df, [])


def test_execute_run_creates_version_and_reproduces():
    from config.database import check_database, session_scope
    from core.ingestion.loader import load_dataframe
    from services import cleaning_service, dataset_service

    if not check_database()["ok"]:
        pytest.skip("PostgreSQL unavailable")
    csv = b"city,amount\n NYC ,10.0\nnyc,\nNYC,30.0\nNYC,30.0\n"
    df, meta = load_dataframe(csv, "c.csv")
    raw = dataset_service.save_raw_upload(csv, "c.csv")
    dataset_id = None
    try:
        with session_scope() as s:
            ds = dataset_service.register_dataset(
                s, name="phase4-test", original_filename="c.csv", file_format="csv",
                raw_info=raw, df=df, ingest_meta=meta,
            )
            dataset_id = ds.id
            ver = dataset_service.latest_version(s, dataset_id)
            actions = [
                {"action_type": "impute_missing", "column": "amount", "method": "median"},
                {"action_type": "trim_whitespace", "column": "city"},
                {"action_type": "drop_duplicates", "keep": "first"},
            ]
            outcome = cleaning_service.execute_cleaning_run(s, dataset_id, ver.id, df, actions)
            assert outcome["version"].version_number == 2
            assert outcome["version"].kind == "cleaned"
            assert outcome["run"].quality_after is not None
            assert outcome["quality_after"]["score"] >= outcome["quality_before"]["score"]
            runs = cleaning_service.list_runs(s, dataset_id)
            assert len(runs) == 1 and runs[0]["action_count"] == 3
            saved_actions = cleaning_service.load_run_actions(s, outcome["run"].id)
            assert all(a["approved"] for a in saved_actions)
            # raw file untouched
            assert raw["absolute_path"].read_bytes() == csv
            # reproduce -> brand new version v3 with identical cleaned data
            repro = cleaning_service.reproduce_run(s, outcome["run"].id)
            assert repro["version"].version_number == 3
            pd.testing.assert_frame_equal(
                repro["cleaned"].reset_index(drop=True),
                outcome["cleaned"].reset_index(drop=True),
            )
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
