"""Cleaning engine (Phase 4): pure, reproducible transformations.

apply_cleaning(df, actions) -> (cleaned_df, action_results)
The input DataFrame is never mutated. Each action is a JSON-serializable dict:
  {"action_type": ..., "column": ..., "method": ..., ...params}
Every action reports affected_rows and up to 10 sample row positions in the
source frame. Statistical imputation is refused for identifier-like columns.
Outliers are capped/flagged/removed only when explicitly requested.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from core.quality.detector import is_identifier_like

STATISTICAL_IMPUTE = {"mean", "median", "mode"}


class CleaningError(ValueError):
    pass


def _changed_positions(before: pd.Series, after: pd.Series, limit: int = 10) -> list[int]:
    try:
        changed = before.astype(str) != after.astype(str)
    except Exception:
        changed = before.ne(after) | (before.isna() != after.isna())
    return [int(i) for i in np.flatnonzero(np.asarray(changed.fillna(False)))[:limit]]


def _require_column(df: pd.DataFrame, action: dict) -> str:
    col = action.get("column")
    if col is None or col not in df.columns:
        raise CleaningError(f"Action references missing column '{col}'. Columns: {list(df.columns)}")
    return col


def _result(action: dict, affected: int, samples: list[int], detail: str = "") -> dict:
    return {
        "action_type": action.get("action_type"),
        "column": action.get("column"),
        "method": action.get("method"),
        "parameters": action,
        "affected_rows": int(affected),
        "sample_positions": samples[:10],
        "detail": detail,
    }


# --- individual actions -------------------------------------------------------

def _impute(df: pd.DataFrame, action: dict) -> tuple[pd.DataFrame, dict]:
    col = _require_column(df, action)
    method = action.get("method", "preserve")
    s = df[col]
    before_missing = int(s.isna().sum())
    if method in STATISTICAL_IMPUTE and is_identifier_like(col):
        raise CleaningError(
            f"Refusing statistical imputation ({method}) on identifier-like column '{col}'. "
            "Use constant replacement or review the source records."
        )
    if before_missing == 0:
        return df, _result(action, 0, [], "no missing values")
    out = df.copy()
    if method == "mean":
        out[col] = s.fillna(pd.to_numeric(s, errors="coerce").mean())
    elif method == "median":
        out[col] = s.fillna(pd.to_numeric(s, errors="coerce").median())
    elif method == "mode":
        modes = s.mode(dropna=True)
        if len(modes):
            out[col] = s.fillna(modes.iloc[0])
    elif method == "constant":
        value = action.get("value")
        if pd.api.types.is_numeric_dtype(s) and isinstance(value, str):
            try:
                value = float(value)
            except ValueError:
                pass
        out[col] = s.fillna(value)
    elif method == "ffill":
        out[col] = s.ffill()
    elif method == "bfill":
        out[col] = s.bfill()
    elif method == "preserve":
        out[col] = s
    else:
        raise CleaningError(f"Unknown imputation method '{method}'.")
    filled = before_missing - int(out[col].isna().sum())
    return out, _result(action, filled, _changed_positions(s, out[col]), f"{method} imputation")


def _drop_duplicates(df: pd.DataFrame, action: dict) -> tuple[pd.DataFrame, dict]:
    cols = action.get("columns") or None
    if cols:
        missing = [c for c in cols if c not in df.columns]
        if missing:
            raise CleaningError(f"Duplicate-key columns not found: {missing}")
    keep = action.get("keep", "first")
    if keep not in ("first", "last"):
        raise CleaningError("keep must be 'first' or 'last'.")
    mask = df.duplicated(subset=cols, keep=keep)
    out = df[~mask].copy()
    detail = f"exact duplicates, keep {keep}" if not cols else f"duplicates on {cols}, keep {keep}"
    return out, _result({**action, "column": ",".join(cols) if cols else None}, int(mask.sum()),
                         [int(i) for i in np.flatnonzero(np.asarray(mask))[:10]], detail)


def _trim(df: pd.DataFrame, action: dict) -> tuple[pd.DataFrame, dict]:
    col = _require_column(df, action)
    out = df.copy()
    new = out[col].map(lambda v: v.strip() if isinstance(v, str) else v)
    changed = _changed_positions(out[col], new)
    affected = int((out[col].astype(str) != new.astype(str)).sum())
    out[col] = new
    return out, _result(action, affected, changed, "trimmed whitespace")


def _normalize_case(df: pd.DataFrame, action: dict) -> tuple[pd.DataFrame, dict]:
    col = _require_column(df, action)
    case = action.get("case", "lower")
    funcs = {"lower": str.lower, "upper": str.upper, "title": str.title}
    if case not in funcs:
        raise CleaningError(f"Unknown case normalization '{case}'.")
    fn = funcs[case]
    out = df.copy()
    new = out[col].map(lambda v: fn(v) if isinstance(v, str) else v)
    affected = int((out[col].astype(str) != new.astype(str)).sum())
    samples = _changed_positions(out[col], new)
    out[col] = new
    return out, _result(action, affected, samples, f"case -> {case}")


def _standardize_dates(df: pd.DataFrame, action: dict) -> tuple[pd.DataFrame, dict]:
    col = _require_column(df, action)
    fmt = action.get("format", "%Y-%m-%d")
    out = df.copy()
    parsed = pd.to_datetime(out[col], errors="coerce", format="mixed")
    new = parsed.dt.strftime(fmt)
    # unparseable non-null values become missing (counted as affected)
    affected = int((out[col].notna() & (out[col].astype(str) != new.fillna("<missing>"))).sum())
    samples = [int(i) for i in np.flatnonzero(np.asarray(out[col].notna() & (out[col].astype(str) != new.fillna("<missing>"))))[:10]]
    out[col] = new
    return out, _result(action, affected, samples, f"dates formatted as {fmt}")


def _snake(name: str, i: int) -> str:
    s = re.sub(r"[^0-9a-zA-Z]+", "_", str(name).strip()).lower().strip("_")
    s = re.sub(r"_+", "_", s)
    return s or f"col_{i + 1}"


def _normalize_column_names(df: pd.DataFrame, action: dict) -> tuple[pd.DataFrame, dict]:
    seen: dict[str, int] = {}
    new_names = []
    for i, col in enumerate(df.columns):
        base = _snake(col, i)
        if base in seen:
            seen[base] += 1
            name = f"{base}_{seen[base]}"
            while name in seen:
                seen[base] += 1
                name = f"{base}_{seen[base]}"
        else:
            seen[base] = 1
            name = base
        seen[name] = seen.get(name, 1)
        new_names.append(name)
    renamed = sum(1 for a, b in zip(df.columns, new_names) if a != b)
    out = df.copy()
    out.columns = new_names
    detail = "; ".join(f"{a} -> {b}" for a, b in zip(df.columns, new_names) if a != b)
    return out, _result(action, renamed, [], detail or "no renames needed")


def _convert_type(df: pd.DataFrame, action: dict) -> tuple[pd.DataFrame, dict]:
    col = _require_column(df, action)
    target = action.get("target")
    out = df.copy()
    s = out[col]
    if target == "numeric":
        new = pd.to_numeric(s, errors="coerce")
    elif target == "date":
        new = pd.to_datetime(s, errors="coerce", format="mixed")
    elif target == "text":
        new = s.where(s.isna(), s.astype(str))
    else:
        raise CleaningError(f"Unknown type conversion target '{target}'.")
    affected = int((s.notna() & (s.astype(str) != new.astype(str))).sum())
    samples = _changed_positions(s, new)
    out[col] = new
    return out, _result(action, affected, samples, f"converted to {target}")


def _outlier_bounds(numeric: pd.Series, method: str, threshold: float):
    if method == "iqr":
        q1, q3 = numeric.quantile(0.25), numeric.quantile(0.75)
        iqr = q3 - q1
        return q1 - threshold * iqr, q3 + threshold * iqr
    if method == "zscore":
        mean, std = numeric.mean(), numeric.std()
        return mean - threshold * std, mean + threshold * std
    if method == "robust_zscore":
        median = numeric.median()
        mad = (numeric - median).abs().median()
        sigma = 1.4826 * mad
        if not sigma or pd.isna(sigma):
            q1, q3 = numeric.quantile(0.25), numeric.quantile(0.75)
            sigma = (q3 - q1) / 1.349
        return median - threshold * sigma, median + threshold * sigma
    raise CleaningError(f"Unknown outlier method '{method}'.")


def _outlier_treatment(df: pd.DataFrame, action: dict) -> tuple[pd.DataFrame, dict]:
    col = _require_column(df, action)
    method = action.get("method", "iqr")
    treatment = action.get("treatment", "cap")
    threshold = float(action.get("threshold", 1.5 if method == "iqr" else 3.0))
    numeric = pd.to_numeric(df[col], errors="coerce")
    if numeric.notna().sum() < 4:
        return df, _result(action, 0, [], "too few numeric values")
    lo, hi = _outlier_bounds(numeric, method, threshold)
    if pd.isna(lo) or pd.isna(hi) or lo == hi:
        return df, _result(action, 0, [], "zero spread — no outliers")
    mask = numeric.notna() & ((numeric < lo) | (numeric > hi))
    cnt = int(mask.sum())
    samples = [int(i) for i in np.flatnonzero(np.asarray(mask.fillna(False)))[:10]]
    out = df.copy()
    if treatment == "cap":
        out[col] = numeric.clip(lower=lo, upper=hi)
        # keep original dtype flavour where possible (values already numeric object/float)
    elif treatment == "remove":
        out = out.loc[~mask.fillna(False)].copy()
    elif treatment == "flag":
        flag_col = f"{col}__outlier"
        suffix = 2
        while flag_col in out.columns:
            flag_col = f"{col}__outlier_{suffix}"
            suffix += 1
        out[flag_col] = mask.fillna(False).astype(bool)
    else:
        raise CleaningError(f"Unknown outlier treatment '{treatment}'.")
    return out, _result(action, cnt, samples, f"{method} outliers ({treatment}) outside [{lo:.4g}, {hi:.4g}]")


_HANDLERS = {
    "impute_missing": _impute,
    "drop_duplicates": _drop_duplicates,
    "trim_whitespace": _trim,
    "normalize_case": _normalize_case,
    "standardize_dates": _standardize_dates,
    "normalize_column_names": _normalize_column_names,
    "convert_type": _convert_type,
    "outlier_treatment": _outlier_treatment,
}


def apply_cleaning(df: pd.DataFrame, actions: list[dict]) -> tuple[pd.DataFrame, list[dict]]:
    """Apply approved actions sequentially to a copy. Returns (cleaned, action_results)."""
    if not actions:
        raise CleaningError("No cleaning actions selected.")
    out = df.copy()
    results: list[dict] = []
    for action in actions:
        handler = _HANDLERS.get(action.get("action_type", ""))
        if handler is None:
            raise CleaningError(f"Unknown action_type '{action.get('action_type')}'.")
        out, result = handler(out, action)
        results.append(result)
    return out, results
