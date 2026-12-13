"""Phase 2 profiling tests: type inference and known-value stats."""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.profiling.profiler import profile_dataset  # noqa: E402


def sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "amount": [10.0, 20.0, 30.0, 40.0, None],
            "city": [" NYC", "nyc", "NYC", "LA", "LA"],
            "when": ["2024-01-01", "2024-01-05", "2024-02-01", "not-a-date", "2024-03-01"],
            "flag": [True, False, True, True, False],
        }
    )


def test_dataset_level_stats():
    result = profile_dataset(sample_df())
    stats = result["dataset_stats"]
    assert stats["row_count"] == 5
    assert stats["column_count"] == 4
    assert stats["total_missing"] == 1
    assert stats["type_counts"]["numeric"] >= 1
    assert stats["type_counts"]["date"] == 1
    assert stats["type_counts"]["boolean"] == 1


def test_numeric_stats_known_values():
    result = profile_dataset(sample_df())
    amount = next(c for c in result["columns"] if c["column_name"] == "amount")
    assert amount["inferred_type"] == "numeric"
    s = amount["stats"]
    assert s["mean"] == 25.0
    assert s["median"] == 25.0
    assert s["min"] == 10.0 and s["max"] == 40.0
    assert s["missing"] == 1
    assert s["q1"] == 17.5 and s["q3"] == 32.5


def test_categorical_whitespace_and_capitalization():
    result = profile_dataset(sample_df())
    city = next(c for c in result["columns"] if c["column_name"] == "city")
    assert city["inferred_type"] == "categorical"
    assert city["stats"]["whitespace_issues"] == 1  # " NYC"
    assert city["stats"]["capitalization_inconsistent_rows"] == 3  # NYC/nyc group
    top = city["stats"]["top_values"][0]
    assert top["count"] == 2


def test_date_stats_invalid_count():
    result = profile_dataset(sample_df())
    when = next(c for c in result["columns"] if c["column_name"] == "when")
    assert when["inferred_type"] == "date"
    assert when["stats"]["invalid_dates"] == 1
    assert when["stats"]["min_date"].startswith("2024-01-01")


def test_duplicate_rows_counted():
    df = pd.DataFrame({"a": [1, 1, 2], "b": ["x", "x", "y"]})
    stats = profile_dataset(df)["dataset_stats"]
    assert stats["duplicate_rows"] == 2  # both copies flagged with keep=False
    assert stats["duplicate_rows_extra"] == 1


def test_stats_json_serializable():
    import json

    result = profile_dataset(sample_df())
    json.dumps(result)  # must not raise
