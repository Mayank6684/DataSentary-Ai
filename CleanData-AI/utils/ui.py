"""Shared Streamlit UI: theme, components (hero/KPI/donut/bars), DB health, selectors."""
from __future__ import annotations

import streamlit as st

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
:root{
  --ink:#0f172a;
  --ink-soft:#334155;
  --muted:#64748b;
  --line:#e2e8f0;
  --line-soft:#f1f5f9;
  --bg:#f8fafc;
  --card:#ffffff;
  --primary:#2563eb;
  --primary-hover:#1d4ed8;
  --success:#059669;
  --warn:#d97706;
  --danger:#dc2626;
}
html, body, [class*="css"] { font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif; color: var(--ink); }
.stApp { background: var(--bg) !important; }
[data-testid="stAppViewContainer"] { background: var(--bg) !important; }
[data-testid="stMain"], [data-testid="stMainBlock"] { background: var(--bg) !important; }
[data-testid="stSidebar"] .block-container { background: #ffffff !important; }

header[data-testid="stHeader"] { background: transparent; border-bottom: 1px solid var(--line); }
section[data-testid="stSidebar"],
section[data-testid="stSidebar"] > div,
section[data-testid="stSidebar"] [data-testid="stSidebarContent"],
section[data-testid="stSidebar"] .block-container,
section[data-testid="stSidebar"] [class*="sidebar"] {
  background: #ffffff !important; background-color: #ffffff !important;
  border-right: 1px solid var(--line);
}
section[data-testid="stSidebar"] [class*="sidebar"] p,
section[data-testid="stSidebar"] [class*="sidebar"] div,
section[data-testid="stSidebar"] [class*="sidebar"] span,
section[data-testid="stSidebar"] [class*="sidebar"] label {
  color: var(--ink-soft) !important;
}
section[data-testid="stSidebarNav"] a {
  color: var(--muted) !important;
  background: transparent !important;
}
section[data-testid="stSidebarNav"] a:hover,
section[data-testid="stSidebarNav"] a[aria-current="page"] {
  background: #eff6ff !important;
  color: var(--primary) !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a {
  border-radius: 8px; margin: 2px 8px; padding: 6px 10px; font-weight: 500; font-size: .88rem;
  transition: all .15s ease; color: var(--muted) !important; border: 1px solid transparent;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a:hover {
  background: #f1f5f9 !important; color: var(--primary) !important; border-color: #e2e8f0;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a[aria-current="page"] {
  background: #eff6ff !important; color: var(--primary) !important; border-color: #bfdbfe;
  box-shadow: 0 2px 6px rgba(37,99,235,.08);
}
section[data-testid="stSidebar"] hr { border-color: var(--line); }

.block-container { padding-top: 2rem; max-width: 1240px; }
.cd-card { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 1.1rem 1.25rem;
  box-shadow: 0 1px 3px rgba(0,0,0,.04); }
.cd-title { font-size: 1.5rem; font-weight: 700; color: var(--ink); margin: 0 0 .25rem; letter-spacing: -.01em; }
.cd-sub { color: var(--muted); font-size: .95rem; margin-bottom: .5rem; }
.cd-badge { display: inline-flex; align-items: center; gap: .35rem; padding: .25rem .65rem; border-radius: 999px;
  background: #eff6ff; color: var(--primary); font-size: .72rem; font-weight: 700; letter-spacing: .02em;
  border: 1px solid #bfdbfe; }
.cd-dbok { color: var(--success); font-weight: 600; } .cd-dberr { color: var(--danger); font-weight: 600; }

.cd-hero { border-radius: 14px; padding: 1.9rem 2.1rem; color: #fff; position: relative; overflow: hidden;
  background: linear-gradient(135deg, var(--primary) 0%, var(--primary-hover) 100%);
  box-shadow: 0 10px 24px rgba(37,99,235,.25); border: 1px solid rgba(255,255,255,.12); }
.cd-hero h1 { font-size: 1.9rem; font-weight: 800; margin: 0 0 .35rem; letter-spacing: -.01em; line-height: 1.2; }
.cd-hero p { opacity: .92; margin: 0; font-size: 1rem; max-width: 720px; line-height: 1.55; }
.cd-hero .cd-hero-emoji { font-size: 2.6rem; float: right; opacity: .85; }

.cd-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 1rem 0 1.25rem; }
.cd-kpi { background: var(--card); border: 1px solid var(--line); border-top: 3px solid var(--primary);
  border-radius: 10px; padding: 1rem 1.15rem; box-shadow: 0 1px 3px rgba(0,0,0,.04); transition: border-color .15s ease; }
.cd-kpi:hover { border-color: #cbd5e1; }
.cd-kpi .v { font-size: 1.55rem; font-weight: 800; color: var(--ink); line-height: 1.15; margin-bottom: .08rem; }
.cd-kpi .l { font-size: .72rem; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }

div[data-testid="stMetric"] { background: var(--card); border: 1px solid var(--line); border-radius: 10px;
  padding: 1rem 1.15rem; box-shadow: 0 1px 3px rgba(0,0,0,.04); }
div[data-testid="stMetric"]:hover { border-color: #cbd5e1; }
div[data-testid="stMetricValue"] { font-weight: 800; color: var(--ink); }

.stButton > button, .stDownloadButton > button { border-radius: 8px; font-weight: 600; padding: .45rem 1.1rem;
  transition: all .15s ease; border: 1px solid var(--line); background: var(--card); color: var(--ink-soft); }
.stButton > button:hover, .stDownloadButton > button:hover { border-color: #94a3b8; box-shadow: 0 1px 3px rgba(0,0,0,.06); }
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background: var(--primary) !important; border: none !important; color: #fff !important; box-shadow: 0 2px 6px rgba(37,99,235,.18); }
.stButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover {
  background: var(--primary-hover) !important; box-shadow: 0 4px 10px rgba(37,99,235,.26); }
div[data-testid="stTextInput"] input, div[data-testid="stNumberInput"] input,
div[data-testid="stSelectbox"] > div:first-child, div[data-testid="stMultiSelect"] > div:first-child {
  border-radius: 8px !important; }
div[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 10px; overflow: hidden;
  box-shadow: 0 1px 3px rgba(0,0,0,.04); }
details[data-testid="stExpander"] { background: var(--card); border: 1px solid var(--line); border-radius: 10px;
  box-shadow: 0 1px 3px rgba(0,0,0,.04); margin-bottom: .5rem; }
details[data-testid="stExpander"] > summary { font-weight: 600; color: var(--ink-soft); }
div[data-testid="stAlert"] { border-radius: 10px; border: 1px solid var(--line); }

.cd-donut-wrap { display: flex; align-items: center; gap: 1.5rem; flex-wrap: wrap; }
.cd-donut { width: 150px; height: 150px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  box-shadow: 0 8px 20px rgba(15,23,42,.08); border: 5px solid #fff; background: #fff; }
.cd-donut-hole { width: 110px; height: 110px; border-radius: 50%; background: #fff; display: flex; flex-direction: column;
  align-items: center; justify-content: center; box-shadow: inset 0 0 12px rgba(0,0,0,.03); }
.cd-donut-hole .n { font-size: 1.7rem; font-weight: 800; color: var(--ink); line-height: 1; }
.cd-donut-hole .t { font-size: .68rem; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: .06em; }
.cd-bar-row { margin: .45rem 0; }
.cd-bar-label { display: flex; justify-content: space-between; font-size: .82rem; font-weight: 600; color: var(--ink-soft); margin-bottom: .18rem; }
.cd-bar-track { height: 9px; border-radius: 999px; background: var(--line-soft); overflow: hidden; border: 1px solid var(--line); }
.cd-bar-fill { height: 100%; border-radius: 999px; transition: width .8s cubic-bezier(.22,1,.36,1); }

.cd-step { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 1.1rem; text-align: center;
  box-shadow: 0 1px 3px rgba(0,0,0,.04); transition: border-color .15s ease; }
.cd-step:hover { border-color: #cbd5e1; }
.cd-step .ic { font-size: 1.6rem; display: block; margin-bottom: .5rem; }
.cd-step .nm { font-weight: 700; color: var(--ink); margin-top: .2rem; font-size: .9rem; }
.cd-open { display: inline-block; margin-top: .65rem; padding: .35rem .9rem; border-radius: 999px; text-decoration: none !important;
  background: var(--primary); color: #fff !important; font-size: .78rem; font-weight: 700;
  box-shadow: 0 2px 6px rgba(37,99,235,.18); transition: all .15s ease; }
.cd-open:hover { background: var(--primary-hover); box-shadow: 0 4px 10px rgba(37,99,235,.26); }
.cd-open-btn { display: block; text-align: center; padding: .65rem 1rem; margin-bottom: .5rem; border-radius: 10px;
  text-decoration: none !important; background: var(--card); border: 1px solid var(--line); color: var(--ink-soft) !important;
  font-weight: 600; transition: all .15s ease; }
.cd-open-btn:hover { background: var(--line-soft); border-color: #cbd5e1; color: var(--ink) !important; }
::-webkit-scrollbar { width: 10px; height: 10px; } ::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 99px; }
::-webkit-scrollbar-track { background: transparent; }
</style>
"""



def apply_theme() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)
    try:
        from visualizations.style import install as _install_plotly_style

        _install_plotly_style()
    except Exception:
        pass
    try:
        st.logo("assets/logo.png", size="large")
    except Exception:
        pass
    status = db_status()
    dot = "🟢" if status.get("ok") else "🔴"
    label = "PostgreSQL connected" if status.get("ok") else "Database unavailable"
    st.sidebar.markdown(
        f"<div style='font-size:.82rem;padding:.4rem .2rem'>{dot} <b>{label}</b><br>"
        "<span style='opacity:.75'>CleanData AI · v1.0</span></div>",
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=30, show_spinner=False)
def cached_db_health() -> dict:
    from config.database import check_database
    return check_database()


def db_status() -> dict:
    try:
        return cached_db_health()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def page_header(title: str, subtitle: str, phase: str = "CleanData AI") -> None:
    status = db_status()
    db_html = (
        '<span class="cd-dbok">● PostgreSQL connected</span>'
        if status.get("ok")
        else f'<span class="cd-dberr">● Database unavailable — {status.get("error", "unknown error")}</span>'
    )
    st.markdown(
        f'<div class="cd-title">{title}</div>'
        f'<div class="cd-sub">{subtitle} &nbsp;·&nbsp; {db_html}</div>'
        f'<span class="cd-badge">{phase}</span>',
        unsafe_allow_html=True,
    )
    st.write("")


def hero(title: str, subtitle: str, emoji: str = "🧹") -> None:
    st.markdown(
        f'<div class="cd-hero"><span class="cd-hero-emoji">{emoji}</span>'
        f"<h1>{title}</h1><p>{subtitle}</p></div>",
        unsafe_allow_html=True,
    )
    st.write("")


def kpi_cards(items: list[tuple[str, str, str]]) -> None:
    """items: [(label, value, accent_color)] rendered as animated cards."""
    cards = "".join(
        f'<div class="cd-kpi" style="border-top-color:{c}"><div class="l">{l}</div><div class="v">{v}</div></div>'
        for l, v, c in items
    )
    st.markdown(f'<div class="cd-kpis">{cards}</div>', unsafe_allow_html=True)


def _score_color(score: float) -> str:
    if score >= 85:
        return "#059669"
    if score >= 65:
        return "#d97706"
    if score >= 40:
        return "#ea580c"
    return "#dc2626"


def score_donut(score: float, caption: str = "quality score") -> str:
    pct = max(0.0, min(100.0, float(score)))
    color = _score_color(pct)
    return (
        f'<div class="cd-donut" style="background:conic-gradient({color} {pct*3.6:.1f}deg, #e2e8f0 0deg)">'
        f'<div class="cd-donut-hole"><span class="n">{pct:.1f}</span><span class="t">{caption}</span></div></div>'
    )


def dimension_bars(dimensions: dict) -> str:
    rows = []
    for name, d in dimensions.items():
        if not d.get("applicable") or d.get("score") is None:
            rows.append(
                f'<div class="cd-bar-row"><div class="cd-bar-label"><span>{name.replace("_", " ").title()}</span><span>n/a</span></div>'
                f'<div class="cd-bar-track"><div class="cd-bar-fill" style="width:0%;background:#94a3b8"></div></div></div>'
            )
            continue
        val = float(d["score"])
        rows.append(
            f'<div class="cd-bar-row"><div class="cd-bar-label"><span>{name.replace("_", " ").title()}</span><span>{val:.1f}</span></div>'
            f'<div class="cd-bar-track"><div class="cd-bar-fill" style="width:{val:.1f}%;background:{_score_color(val)}"></div></div></div>'
        )
    return "".join(rows)


def score_showcase(scores: dict) -> None:
    """Donut + animated dimension bars side by side."""
    left, right = st.columns([1, 2.2])
    with left:
        st.markdown(score_donut(scores["score"]), unsafe_allow_html=True)
    with right:
        st.markdown(dimension_bars(scores.get("dimensions", {})), unsafe_allow_html=True)


def before_after_bars(before: float, after: float) -> None:
    html = (
        '<div class="cd-bar-row"><div class="cd-bar-label"><span>Before cleaning</span><span>{:.1f}</span></div>'
        '<div class="cd-bar-track"><div class="cd-bar-fill" style="width:{:.1f}%;background:#94a3b8"></div></div></div>'
        '<div class="cd-bar-row"><div class="cd-bar-label"><span>After cleaning</span><span>{:.1f}</span></div>'
        '<div class="cd-bar-track"><div class="cd-bar-fill" style="width:{:.1f}%;background:{}</div></div></div>'
    ).format(before, before, after, after, _score_color(after))
    st.markdown(html, unsafe_allow_html=True)


def empty_state(message: str) -> None:
    st.markdown(f'<div class="cd-card">✨ {message}</div>', unsafe_allow_html=True)


# --- cached DB lookups (cloud latency: avoid re-querying Supabase on every rerun) ---
@st.cache_data(ttl=30, show_spinner=False)
def dataset_summaries_cached() -> list[dict]:
    from config.database import session_scope
    from services.dataset_service import list_summaries

    with session_scope() as s:
        return list_summaries(s)


@st.cache_data(ttl=30, show_spinner=False)
def dataset_versions_cached(dataset_id: str) -> list[dict]:
    import uuid as _uuid

    from sqlalchemy import select

    from config.database import session_scope
    from database.models import DatasetVersion

    with session_scope() as s:
        rows = s.scalars(
            select(DatasetVersion)
            .where(DatasetVersion.dataset_id == _uuid.UUID(dataset_id))
            .order_by(DatasetVersion.version_number.desc())
        ).all()
        return [
            {"id": str(v.id), "number": v.version_number, "kind": v.kind,
             "rows": v.row_count, "cols": v.column_count, "score": v.quality_score}
            for v in rows
        ]


@st.cache_data(ttl=30, show_spinner=False)
def latest_quality_score_cached() -> float | None:
    from sqlalchemy import select

    from config.database import session_scope
    from database.models import DatasetVersion

    with session_scope() as s:
        return s.scalar(
            select(DatasetVersion.quality_score)
            .where(DatasetVersion.quality_score.is_not(None))
            .order_by(DatasetVersion.created_at.desc())
            .limit(1)
        )


@st.cache_data(ttl=30, show_spinner=False)
def quality_issues_cached(dataset_id: str, version_id: str | None) -> list[dict]:
    import uuid as _uuid

    from config.database import session_scope
    from services import quality_service

    with session_scope() as s:
        return quality_service.load_issues(
            s, _uuid.UUID(dataset_id), _uuid.UUID(version_id) if version_id else None
        )


@st.cache_data(ttl=30, show_spinner=False)
def ml_runs_cached(dataset_id: str) -> list[dict]:
    import uuid as _uuid

    from config.database import session_scope
    from services import ml_service

    with session_scope() as s:
        return ml_service.list_runs(s, _uuid.UUID(dataset_id))


@st.cache_data(ttl=30, show_spinner=False)
def quality_summaries_cached(dataset_id: str):
    import uuid as _uuid

    from config.database import session_scope
    from services import analytics_service

    with session_scope() as s:
        return analytics_service.quality_summaries(s, _uuid.UUID(dataset_id))


@st.cache_data(ttl=30, show_spinner=False)
def cleaning_runs_cached(dataset_id: str) -> list[dict]:
    import uuid as _uuid

    from config.database import session_scope
    from services import cleaning_service

    with session_scope() as s:
        return cleaning_service.list_runs(s, _uuid.UUID(dataset_id))


@st.cache_data(ttl=30, show_spinner=False)
def profiles_cached(dataset_id: str, version_id: str | None) -> list[dict]:
    import uuid as _uuid

    from config.database import session_scope
    from services import profiling_service

    with session_scope() as s:
        return profiling_service.load_profiles(
            s, _uuid.UUID(dataset_id), _uuid.UUID(version_id) if version_id else None
        )


@st.cache_data(ttl=30, show_spinner=False)
def anomalies_cached(ml_run_id: str) -> list[dict]:
    import uuid as _uuid

    from config.database import session_scope
    from services import ml_service

    with session_scope() as s:
        return ml_service.load_anomalies(s, _uuid.UUID(ml_run_id))


@st.cache_data(ttl=30, show_spinner=False)
def cleaning_run_actions_cached(run_id: str) -> list[dict]:
    import uuid as _uuid

    from config.database import session_scope
    from services import cleaning_service

    with session_scope() as s:
        return cleaning_service.load_run_actions(s, _uuid.UUID(run_id))


@st.cache_data(ttl=30, show_spinner=False)
def report_data_cached(dataset_id: str, version_id: str):
    import uuid as _uuid

    from config.database import session_scope
    from services import report_service

    with session_scope() as s:
        return report_service.build_report_data(
            s, _uuid.UUID(dataset_id), _uuid.UUID(version_id)
        )


def dataset_selector(key: str = "dataset_selector") -> str | None:
    """Dropdown of DB datasets; defaults to session active dataset or latest."""
    try:
        summaries = dataset_summaries_cached()
    except Exception as exc:
        st.error(f"Could not load datasets from PostgreSQL: {exc}")
        return None
    if not summaries:
        empty_state("No datasets registered yet. Go to **Upload Dataset**, load a file, and save it.")
        return None
    labels = {f"{d['name']} · {d['row_count']}×{d['column_count']} · {d['created_at'][:19] if d['created_at'] else ''}": d["id"] for d in summaries}
    active = st.session_state.get("active_dataset_id")
    keys = list(labels.keys())
    default_idx = next((i for i, k in enumerate(keys) if labels[k] == active), 0)
    choice = st.selectbox("📂 Dataset", keys, index=default_idx, key=key)
    chosen = labels[choice]
    st.session_state["active_dataset_id"] = chosen
    return chosen
