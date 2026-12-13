"""Plotly charts for ML anomaly results."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px


def score_distribution_fig(scores: np.ndarray, is_anomaly: np.ndarray, title: str = "Anomaly score distribution"):
    df = pd.DataFrame({"score": np.asarray(scores, dtype=float), "anomaly": np.asarray(is_anomaly, dtype=bool)})
    df["group"] = np.where(df["anomaly"], "flagged anomaly", "normal")
    fig = px.histogram(df, x="score", color="group", nbins=50, title=title,
                       labels={"score": "Anomaly score (higher = more anomalous)", "count": "Records"})
    return fig
