"""Plotly charts for customer analytics (Phase 7)."""
from __future__ import annotations

import pandas as pd
import plotly.express as px


def top_customers_fig(top: pd.DataFrame, n: int = 10):
    if top.empty:
        return px.bar(title="Top customers by net revenue")
    df = top.head(n).iloc[::-1]
    label = df["customer"].astype(str) if "customer" in df else df.index.astype(str)
    return px.bar(x=df["net_revenue"], y=label, orientation="h",
                  labels={"x": "Net revenue", "y": "Customer"}, title="Top customers by net revenue")
