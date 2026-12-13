"""Phase 3 quality tests: detection severities, rules, and hand-computed scores."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.quality.detector import (  # noqa: E402
    AllowedValuesRule,
    DateOrderRule,
    RangeRule,
    detect_issues,
)
from core.quality.scorer import score_dataset  # noqa: E402


def clean_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id": [1, 2, 3, 4],
            "name": ["Alice", "Bob", "Carol", "Dan"],
            "amount": [10.0, 20.5, 30.0, 40.25],
            "when": ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"],
        }
    )


def dirty_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "a": [1.0, 1.0, None, 2.0],
            "b": [" x", "y", "Y", "z"],
        }
    )


def test_clean_dataset_scores_100():
    result = score_dataset(clean_df())
    assert result["score"] == 100.0
    assert all(d["score"] == 100.0 for d in result["dimensions"].values() if d["applicable"])
    assert detect_issues(clean_df()) == []


def test_dirty_dataset_hand_computed_score():
    result = score_dataset(dirty_df())
    dims = result["dimensions"]
    assert dims["completeness"]["score"] == 87.5        # 7/8 cells
    assert dims["uniqueness"]["score"] == 100.0         # no duplicate rows
    assert dims["validity"]["score"] == 100.0           # all parse, no rules
    assert dims["type_consistency"]["score"] == 100.0
    assert dims["standardization"]["score"] == 25.0     # only "z" fully standardized
    # Q = .30*87.5 + .20*100 + .20*100 + .15*100 + .15*25
    assert result["score"] == pytest.approx(85.0)


def test_column_score_renormalizes_na_standardization():
    result = score_dataset(dirty_df())
    col_a = result["columns"]["a"]
    assert col_a["dimensions"]["standardization"]["applicable"] is False  # numeric column
    assert col_a["dimensions"]["completeness"]["score"] == 75.0
    assert col_a["dimensions"]["uniqueness"]["score"] == pytest.approx(66.67)
    assert col_a["score"] == pytest.approx(83.33, abs=0.05)


def test_numeric_only_dataset_excludes_standardization_weight():
    df = pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [4.0, 5.0, 6.0]})
    result = score_dataset(df)
    assert result["dimensions"]["standardization"]["applicable"] is False
    assert "standardization" not in result["effective_weights"]
    assert sum(result["effective_weights"].values()) == pytest.approx(1.0)
    assert result["score"] == 100.0


def test_missing_severity_and_recommendation():
    df = pd.DataFrame({"a": [1.0, None, None, None], "customer_id": [1, 2, None, 4]})
    issues = detect_issues(df)
    missing = {i["column_name"]: i for i in issues if i["issue_type"] == "missing_values"}
    assert missing["a"]["severity"] == "critical"       # 75% missing (>=50%)
    assert missing["a"]["issue_count"] == 3
    assert "Identifier" in missing["customer_id"]["recommended_correction"]


def test_duplicates_and_business_keys():
    df = pd.DataFrame({"k": [1, 1, 1, 2], "v": ["a", "b", "c", "d"]})
    issues = detect_issues(df, key_columns=["k"])
    types = {i["issue_type"] for i in issues}
    assert "duplicate_rows" not in types                # rows differ in v
    key_issue = next(i for i in issues if i["issue_type"] == "duplicate_business_keys")
    assert key_issue["issue_count"] == 2
    scored = score_dataset(df, key_columns=["k"])
    assert scored["dimensions"]["uniqueness"]["score"] == 50.0  # 2 dup-extra of 4 rows


def test_whitespace_and_case_variants_detected():
    issues = detect_issues(dirty_df())
    types = {i["issue_type"] for i in issues}
    assert "inconsistent_text_whitespace" in types
    assert "inconsistent_categories" in types
    ws = next(i for i in issues if i["issue_type"] == "inconsistent_text_whitespace")
    assert ws["issue_count"] == 1


def test_invalid_dates_and_mixed_type():
    df = pd.DataFrame(
        {
            "when": ["2024-01-01", "2024-01-02", "2024-13-45", "2024-01-04", "2024-01-05"],
            "mixed": ["1", "2", 3, "4", "5"],
        }
    )
    issues = detect_issues(df)
    by_type = {}
    for i in issues:
        by_type.setdefault(i["issue_type"], []).append(i)
    assert "invalid_dates" in by_type or "invalid_date_format" in by_type
    # 'when' infers as date (80% parse) -> invalid_dates expected
    assert any(i["column_name"] == "when" for i in by_type.get("invalid_dates", []))


def test_outlier_detection_iqr():
    df = pd.DataFrame({"amount": [1, 2, 3, 4, 5, 6, 7, 8, 9, 1000]})
    issues = detect_issues(df)
    outlier = next(i for i in issues if i["issue_type"] == "statistical_outlier")
    assert outlier["issue_count"] == 1
    assert "Review" in outlier["recommended_correction"]


def test_business_rules():
    df = pd.DataFrame(
        {
            "amount": [10.0, -5.0, 500.0],
            "country": ["UK", "XX", "uk"],
            "start": ["2024-02-01", "2024-01-01", "2024-01-01"],
            "end": ["2024-01-01", "2024-02-01", "2024-01-02"],
        }
    )
    rules = [
        RangeRule("amount", min_value=0, max_value=100),
        AllowedValuesRule("country", ("UK", "US")),
        DateOrderRule("start", "end"),
    ]
    issues = [i for i in detect_issues(df, rules=rules) if i["issue_type"] == "business_rule_violation"]
    by_col = {i["column_name"]: i["issue_count"] for i in issues}
    assert by_col["amount"] == 2          # -5 and 500
    assert by_col["country"] == 1         # XX (uk ok, case-insensitive)
    assert by_col["end"] == 1             # first row end < start
    scored = score_dataset(df, rules=rules)
    assert scored["dimensions"]["validity"]["score"] < 100.0


def test_quality_persistence_roundtrip():
    from config.database import check_database, session_scope
    from core.ingestion.loader import load_dataframe
    from services import dataset_service, profiling_service, quality_service

    if not check_database()["ok"]:
        pytest.skip("PostgreSQL unavailable")
    csv = b"id,amount\n1,10.0\n2,\n1,10.0\n"
    df, meta = load_dataframe(csv, "q.csv")
    raw = dataset_service.save_raw_upload(csv, "q.csv")
    dataset_id = None
    try:
        with session_scope() as s:
            ds = dataset_service.register_dataset(
                s, name="phase3-test", original_filename="q.csv", file_format="csv",
                raw_info=raw, df=df, ingest_meta=meta,
            )
            dataset_id = ds.id
            ver = dataset_service.latest_version(s, dataset_id)
            profiling_service.profile_and_save(s, dataset_id, ver.id, df)
            result = quality_service.run_quality_and_save(s, dataset_id, ver.id, df)
            assert result["scores"]["score"] < 100.0
            saved = quality_service.load_issues(s, dataset_id, ver.id)
            assert {i["issue_type"] for i in saved} >= {"missing_values", "duplicate_rows"}
            refreshed = dataset_service.latest_version(s, dataset_id)
            assert refreshed.quality_score == result["scores"]["score"]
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
