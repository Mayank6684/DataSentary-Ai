"""Plotly charts for the data-quality dashboard (Phase 7). All data is real, passed in."""
from __future__ import annotations

import pandas as pd
import plotly.express as px


def missing_by_column_fig(missing: pd.Series, title="Missing values by column"):
    s = missing[missing > 0].sort_values(ascending=False)
    if s.empty:
        s = missing.sort_values(ascending=False).head(10)
    return px.bar(x=s.index.astype(str), y=s.values, labels={"x": "Column", "y": "Missing values"}, title=title)


def issue_severity_fig(issues: pd.DataFrame, title="Issue groups by severity"):
    if issues.empty or "severity" not in issues:
        return px.bar(title=title)
    counts = issues["severity"].value_counts()
    order = ["low", "medium", "high", "critical"]
    counts = counts.reindex([o for o in order if o in counts.index])
    return px.bar(x=counts.index, y=counts.values, labels={"x": "Severity", "y": "Issue groups"}, title=title)


def score_by_version_fig(versions: pd.DataFrame, title="Quality score by dataset version"):
    df = versions.dropna(subset=["quality_score"]) if "quality_score" in versions else versions
    if df.empty:
        return px.line(title=title)
    return px.line(df, x="version_number", y="quality_score", markers=True,
                   labels={"version_number": "Version", "quality_score": "Quality score (0–100)"}, title=title)
