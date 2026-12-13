"""Plotly charts for retail sales analytics (Phase 7)."""
from __future__ import annotations

import pandas as pd
import plotly.express as px


def monthly_revenue_fig(monthly: pd.DataFrame):
    if monthly.empty:
        return px.line(title="Monthly net revenue")
    fig = px.line(monthly, x="month", y="net_revenue", markers=True,
                  labels={"month": "Month", "net_revenue": "Net revenue"}, title="Monthly net revenue")
    if "cumulative_net_revenue" in monthly:
        fig.add_scatter(x=monthly["month"], y=monthly["cumulative_net_revenue"], mode="lines",
                        name="Cumulative net", line=dict(dash="dot"))
    return fig


def country_revenue_fig(countries: pd.DataFrame):
    if countries.empty:
        return px.bar(title="Revenue by country")
    return px.bar(countries, x="country", y="net_revenue",
                  labels={"country": "Country", "net_revenue": "Net revenue"}, title="Net revenue by country")
