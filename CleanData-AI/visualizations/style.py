"""Plotly styling: branded colorway/layout applied to plotly.express figures.

install() wraps the px constructors once (idempotent); apply_theme() calls it,
so every chart in the app gets the same look without touching call sites.
"""
from __future__ import annotations

import functools

COLORWAY = ["#2563eb", "#0ea5e9", "#059669", "#d97706", "#7c3aed", "#db2777", "#ea580c", "#64748b"]
_installed = False


def style_fig(fig):
    try:
        fig.update_layout(
            template="plotly_white",
            colorway=COLORWAY,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Inter, sans-serif", color="#334155", size=12),
            title_font=dict(family="Inter, sans-serif", size=15, color="#0f1f38"),
            margin=dict(l=48, r=24, t=52, b=44),
            legend=dict(bgcolor="rgba(255,255,255,0.6)"),
        )
        fig.update_xaxes(gridcolor="#e2e8f0", zerolinecolor="#cbd5e1")
        fig.update_yaxes(gridcolor="#e2e8f0", zerolinecolor="#cbd5e1")
    except Exception:
        pass
    return fig


def install() -> None:
    global _installed
    if _installed:
        return
    import plotly.express as px

    for name in ("bar", "line", "histogram", "pie", "scatter"):
        original = getattr(px, name, None)
        if original is None or getattr(original, "_cd_styled", False):
            continue

        @functools.wraps(original)
        def wrapped(*args, _orig=original, **kwargs):
            return style_fig(_orig(*args, **kwargs))

        wrapped._cd_styled = True
        setattr(px, name, wrapped)
    _installed = True
