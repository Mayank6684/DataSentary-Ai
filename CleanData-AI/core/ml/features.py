"""ML feature preparation (Phase 5).

Rules: identifier-like columns are never used as predictors; missing numeric
values are median-imputed (counts reported); constant columns are dropped;
low-cardinality categoricals can optionally be one-hot encoded.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.quality.detector import is_identifier_like


class FeatureError(ValueError):
    pass


def candidate_numeric_features(df: pd.DataFrame) -> list[str]:
    """Numeric (or ≥90% coercible) non-identifier columns, in dataset order."""
    out: list[str] = []
    for col in df.columns:
        if is_identifier_like(col):
            continue
        s = df[col]
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            out.append(col)
        elif s.dtype == object:
            numeric = pd.to_numeric(s, errors="coerce")
            if s.notna().sum() and numeric.notna().sum() / max(s.notna().sum(), 1) >= 0.9:
                out.append(col)
    return out


def candidate_categorical_features(df: pd.DataFrame, max_cardinality: int = 20) -> list[str]:
    out: list[str] = []
    for col in df.columns:
        if is_identifier_like(col):
            continue
        if df[col].dtype == object and 1 < df[col].nunique(dropna=True) <= max_cardinality:
            out.append(col)
    return out


def derive_retail_features(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Add Amount = Quantity × UnitPrice when both exist numerically. Returns (df, added)."""
    if "Quantity" in df.columns and "UnitPrice" in df.columns and "Amount" not in df.columns:
        out = df.copy()
        out["Amount"] = pd.to_numeric(out["Quantity"], errors="coerce") * pd.to_numeric(out["UnitPrice"], errors="coerce")
        return out, ["Amount"]
    return df, []


def prepare_features(
    df: pd.DataFrame,
    columns: list[str],
    include_categorical: bool = False,
    categorical_max_cardinality: int = 20,
) -> tuple[pd.DataFrame, dict]:
    """Build a numeric feature matrix. Returns (X, metadata with drop/impute/encode info)."""
    meta: dict = {"dropped": {}, "imputed_missing": {}, "encoded": [], "raw_columns_requested": list(columns)}
    parts: list[pd.DataFrame] = []
    for col in columns:
        if col not in df.columns:
            meta["dropped"][col] = "column not found"
            continue
        if is_identifier_like(col):
            meta["dropped"][col] = "identifier-like column excluded from predictors"
            continue
        s = df[col]
        if pd.api.types.is_bool_dtype(s):
            parts.append(pd.DataFrame({col: s.astype(float)}, index=df.index))
            continue
        numeric = pd.to_numeric(s, errors="coerce")
        coercible_rate = numeric.notna().sum() / max(s.notna().sum(), 1) if s.notna().sum() else 0.0
        if pd.api.types.is_numeric_dtype(s) or coercible_rate >= 0.9:
            missing = int(numeric.isna().sum())
            if missing:
                meta["imputed_missing"][col] = missing
                numeric = numeric.fillna(numeric.median())
            parts.append(pd.DataFrame({col: numeric.astype(float)}, index=df.index))
        elif include_categorical and s.nunique(dropna=True) <= categorical_max_cardinality:
            dummies = pd.get_dummies(s.astype(str), prefix=col, dtype=float)
            parts.append(dummies)
            meta["encoded"].append(col)
        else:
            meta["dropped"][col] = "non-numeric (enable categorical encoding for low-cardinality columns)"
    if not parts:
        raise FeatureError("No usable numeric features. Select numeric features (identifiers are excluded).")
    X = pd.concat(parts, axis=1)
    # constant / near-zero-variance columns carry no signal
    constant_cols = [c for c in X.columns if X[c].nunique(dropna=True) <= 1]
    for c in constant_cols:
        meta["dropped"][c] = "constant column"
    X = X.drop(columns=constant_cols)
    if X.shape[1] == 0:
        raise FeatureError("All selected features were constant or dropped — nothing left to model.")
    X = X.replace([np.inf, -np.inf], np.nan).fillna(0.0)
    meta["feature_names"] = list(X.columns)
    meta["row_count"] = int(len(X))
    return X.astype(float), meta


def robust_z_scores(X: pd.DataFrame) -> pd.DataFrame:
    """Per-feature robust z-scores (median / 1.4826·MAD). Zero-spread features -> 0."""
    medians = X.median()
    mad = (X - medians).abs().median()
    sigma = 1.4826 * mad
    sigma = sigma.replace(0, np.nan)
    z = (X - medians) / sigma
    return z.fillna(0.0)


def top_deviant_features(X_row: pd.Series, z_row: pd.Series, top_n: int = 3) -> list[str]:
    order = z_row.abs().sort_values(ascending=False).head(top_n).index
    return [f"{c}={z_row[c]:+.1f}σ (value {X_row[c]:.4g})" for c in order]
