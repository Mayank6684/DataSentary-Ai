"""Automatic dataset profiling (pure functions, no DB/UI).

Type inference: boolean → date (≥80% of non-null parse) → numeric
(≥90% coercible) → categorical/text. Every stat is JSON-serializable.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd


def _num(value: Any) -> float | None:
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(f) or math.isinf(f)) else f


def _is_missing_series(s: pd.Series) -> pd.Series:
    return s.isna() | (s.astype(str).str.strip().isin({"", "NaN", "None", "null"}))


def _try_parse_dates(s: pd.Series) -> tuple[pd.Series, float]:
    non_null = s.dropna()
    non_null = non_null[non_null.astype(str).str.strip() != ""]
    if len(non_null) == 0:
        return pd.Series(dtype="datetime64[ns]"), 0.0
    parsed = pd.to_datetime(non_null, errors="coerce", format="mixed")
    rate = float(parsed.notna().mean()) if len(parsed) else 0.0
    return parsed, rate


def _try_parse_numbers(s: pd.Series) -> tuple[pd.Series, float]:
    numeric = pd.to_numeric(s, errors="coerce")
    non_null = s.notna().sum()
    rate = float(numeric.notna().sum() / non_null) if non_null else 0.0
    return numeric, rate


def infer_column_type(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s) or set(s.dropna().unique()) <= {True, False}:
        return "boolean"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "date"
    if pd.api.types.is_numeric_dtype(s):
        return "numeric"
    # object / string columns: try date then numeric
    if s.dropna().shape[0] > 0:
        _, date_rate = _try_parse_dates(s)
        if date_rate >= 0.8:
            # guard: plain numbers / short codes shouldn't count as dates
            sample = s.dropna().astype(str).head(5)
            if sample.str.len().mean() >= 6:
                return "date"
        _, num_rate = _try_parse_numbers(s)
        if num_rate >= 0.9:
            return "numeric"
    return "categorical" if s.nunique(dropna=True) <= max(50, 0.5 * len(s)) else "text"


def _base_stats(s: pd.Series) -> dict:
    missing = int(s.isna().sum())
    return {
        "count": int(len(s)),
        "missing": missing,
        "missing_pct": round(100.0 * missing / len(s), 2) if len(s) else 0.0,
        "unique": int(s.nunique(dropna=True)),
    }


def _numeric_stats(s: pd.Series) -> dict:
    numeric, _ = _try_parse_numbers(s)
    stats = _base_stats(s)
    if numeric.notna().sum() == 0:
        return stats
    q = numeric.quantile([0.25, 0.5, 0.75])
    mode = numeric.mode(dropna=True)
    stats.update(
        mean=_num(numeric.mean()),
        median=_num(numeric.median()),
        mode=_num(mode.iloc[0]) if len(mode) else None,
        min=_num(numeric.min()),
        max=_num(numeric.max()),
        std=_num(numeric.std()),
        variance=_num(numeric.var()),
        q1=_num(q.get(0.25)),
        q3=_num(q.get(0.75)),
        iqr=_num(q.get(0.75) - q.get(0.25)) if pd.notna(q.get(0.75)) else None,
        skewness=_num(numeric.skew()),
        zeros=int((numeric == 0).sum()),
        negatives=int((numeric < 0).sum()),
    )
    return stats


def _categorical_stats(s: pd.Series) -> dict:
    stats = _base_stats(s)
    non_null = s.dropna()
    text = non_null.astype(str)
    stats["cardinality_ratio"] = round(stats["unique"] / len(s), 4) if len(s) else 0.0
    stats["whitespace_issues"] = int((text != text.str.strip()).sum())
    # inconsistent capitalization: same stripped/lowered value in >1 distinct raw form
    lowered = text.str.strip().str.lower()
    inconsistent = 0
    for _, group in text.groupby(lowered):
        if group.nunique() > 1:
            inconsistent += int(len(group))
    stats["capitalization_inconsistent_rows"] = inconsistent
    vc = non_null.value_counts(dropna=True).head(10)
    stats["top_values"] = [
        {"value": str(k), "count": int(v), "pct": round(100.0 * v / max(len(s), 1), 2)}
        for k, v in vc.items()
    ]
    return stats


def _date_stats(s: pd.Series) -> dict:
    stats = _base_stats(s)
    parsed, rate = _try_parse_dates(s)
    stats["parse_rate"] = round(rate, 4)
    stats["invalid_dates"] = int(parsed.isna().sum()) if len(parsed) else 0
    if parsed.notna().any():
        stats["min_date"] = str(parsed.min())
        stats["max_date"] = str(parsed.max())
    else:
        stats["min_date"] = stats["max_date"] = None
    return stats


def profile_column(name: str, s: pd.Series) -> dict:
    ctype = infer_column_type(s)
    if ctype == "numeric":
        stats = _numeric_stats(s)
    elif ctype == "date":
        stats = _date_stats(s)
    elif ctype == "boolean":
        stats = _categorical_stats(s)
    else:
        stats = _categorical_stats(s)
    return {"column_name": str(name), "inferred_type": ctype, "stats": stats}


def profile_dataset(df: pd.DataFrame) -> dict:
    """Return {'dataset_stats': {...}, 'columns': [profile, ...]}."""
    columns = [profile_column(col, df[col]) for col in df.columns]
    by_type: dict[str, int] = {}
    for c in columns:
        by_type[c["inferred_type"]] = by_type.get(c["inferred_type"], 0) + 1
    total_missing = int(df.isna().sum().sum())
    stats = {
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "memory_bytes": int(df.memory_usage(deep=True).sum()),
        "total_missing": total_missing,
        "missing_pct": round(100.0 * total_missing / max(len(df) * max(len(df.columns), 1), 1), 2),
        "duplicate_rows": int(df.duplicated(keep=False).sum()),
        "duplicate_rows_extra": int(df.duplicated(keep="first").sum()),
        "total_unique_values": int(sum(c["stats"]["unique"] for c in columns)),
        "type_counts": by_type,
        "columns": list(df.columns.astype(str)),
    }
    return {"dataset_stats": stats, "columns": columns}
