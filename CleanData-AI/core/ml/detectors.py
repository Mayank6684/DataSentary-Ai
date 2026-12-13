"""Anomaly detectors (Phase 5): Isolation Forest, LOF, statistical.

All return (is_anomaly: bool ndarray, scores: float ndarray higher = more
anomalous, reasons: list[str | None]). LOF runs transductively
(novelty=False) — correct for scoring the current dataset. Nothing is
deleted; flagged rows are for human review.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import StandardScaler

from core.ml.features import robust_z_scores, top_deviant_features


class DetectorError(ValueError):
    pass


def _validate(X: pd.DataFrame) -> None:
    if X is None or X.shape[0] < 10:
        raise DetectorError("At least 10 rows are required for anomaly detection.")
    if X.shape[1] == 0:
        raise DetectorError("No features to model.")


def _validate_contamination(c: float) -> float:
    c = float(c)
    if not (0 < c <= 0.5):
        raise DetectorError("contamination must be in (0, 0.5].")
    return c


def _reasons_from_robust_z(X: pd.DataFrame, mask: np.ndarray) -> list[str | None]:
    z = robust_z_scores(X)
    reasons: list[str | None] = []
    for i in range(len(X)):
        if mask[i]:
            tops = top_deviant_features(X.iloc[i], z.iloc[i])
            reasons.append("Largest robust deviations: " + "; ".join(tops))
        else:
            reasons.append(None)
    return reasons


def run_isolation_forest(X: pd.DataFrame, contamination: float = 0.05, n_estimators: int = 200, random_state: int = 42):
    _validate(X)
    contamination = _validate_contamination(contamination)
    model = IsolationForest(
        contamination=contamination, n_estimators=int(n_estimators), random_state=int(random_state)
    )
    labels = model.fit_predict(X.values)
    scores = -model.decision_function(X.values)  # higher = more anomalous
    mask = labels == -1
    return mask, scores.astype(float), _reasons_from_robust_z(X, mask), model


def run_lof(X: pd.DataFrame, n_neighbors: int = 20, contamination: float = 0.05):
    _validate(X)
    contamination = _validate_contamination(contamination)
    n_neighbors = int(n_neighbors)
    if n_neighbors >= len(X):
        raise DetectorError(f"n_neighbors ({n_neighbors}) must be smaller than row count ({len(X)}).")
    if n_neighbors < 2:
        raise DetectorError("n_neighbors must be at least 2.")
    Xs = StandardScaler().fit_transform(X.values)
    model = LocalOutlierFactor(n_neighbors=n_neighbors, contamination=contamination, novelty=False)
    labels = model.fit_predict(Xs)
    scores = -model.negative_outlier_factor_
    mask = labels == -1
    return mask, scores.astype(float), _reasons_from_robust_z(X, mask), model


def run_statistical(X: pd.DataFrame, iqr_factor: float = 1.5, z_threshold: float = 3.0):
    """Flag rows outside IQR fences or with |robust z| > threshold on any feature."""
    _validate(X)
    reasons: list[str | None] = [None] * len(X)
    mask = np.zeros(len(X), dtype=bool)
    flagged_by: dict[int, list[str]] = {}
    for col in X.columns:
        s = X[col]
        q1, q3 = s.quantile(0.25), s.quantile(0.75)
        iqr = q3 - q1
        col_mask = np.zeros(len(X), dtype=bool)
        if pd.notna(iqr) and iqr > 0:
            col_mask |= ((s < q1 - iqr_factor * iqr) | (s > q3 + iqr_factor * iqr)).fillna(False).values
        z = robust_z_scores(X[[col]])[col]
        col_mask |= (z.abs() > z_threshold).fillna(False).values
        for i in np.flatnonzero(col_mask):
            flagged_by.setdefault(int(i), []).append(col)
    for i, cols in flagged_by.items():
        mask[i] = True
        reasons[i] = "Statistical outliers in: " + ", ".join(cols)
    z_all = robust_z_scores(X).abs()
    scores = z_all.max(axis=1).fillna(0.0).values.astype(float)
    return mask, scores, reasons, None


def run_detector(model_type: str, X: pd.DataFrame, config: dict | None = None):
    cfg = config or {}
    if model_type == "isolation_forest":
        return run_isolation_forest(X, cfg.get("contamination", 0.05), cfg.get("n_estimators", 200), cfg.get("random_state", 42))
    if model_type == "lof":
        return run_lof(X, cfg.get("n_neighbors", 20), cfg.get("contamination", 0.05))
    if model_type == "statistical":
        return run_statistical(X, cfg.get("iqr_factor", 1.5), cfg.get("z_threshold", 3.0))
    raise DetectorError(f"Unknown model_type '{model_type}'.")
