"""Synthetic labeled evaluation (Phase 5).

Ground truth exists only here by construction. On real datasets there are no
labels — evaluation is manual review, and no accuracy is claimed.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, precision_score, recall_score, f1_score


def generate_synthetic_dataset(n_normal: int = 400, n_anomalies: int = 20, n_features: int = 4, seed: int = 42):
    """Normal rows ~ N(0,1); anomalies are diffuse — scattered at radius 5–8 in
    random directions (a tight cluster would legitimately defeat LOF)."""
    rng = np.random.default_rng(seed)
    X_normal = rng.normal(0, 1, size=(n_normal, n_features))
    directions = rng.normal(0, 1, size=(n_anomalies, n_features))
    directions /= np.linalg.norm(directions, axis=1, keepdims=True)
    radii = rng.uniform(5.0, 8.0, size=(n_anomalies, 1))
    X_anom = directions * radii + rng.normal(0, 0.5, size=(n_anomalies, n_features))
    X = np.vstack([X_normal, X_anom])
    y = np.array([False] * n_normal + [True] * n_anomalies)
    order = rng.permutation(len(y))
    columns = [f"f{i + 1}" for i in range(n_features)]
    return pd.DataFrame(X[order], columns=columns), y[order]


def evaluate_predictions(y_true_anomaly: np.ndarray, y_pred_anomaly: np.ndarray) -> dict:
    tn, fp, fn, tp = confusion_matrix(y_true_anomaly, y_pred_anomaly, labels=[False, True]).ravel()
    return {
        "precision": round(float(precision_score(y_true_anomaly, y_pred_anomaly, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true_anomaly, y_pred_anomaly, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true_anomaly, y_pred_anomaly, zero_division=0)), 4),
        "confusion_matrix": {"true_negative": int(tn), "false_positive": int(fp), "false_negative": int(fn), "true_positive": int(tp)},
        "note": "Synthetic data with known labels only — not an estimate of real-data accuracy.",
    }
