"""Shared Streamlit UI: theme, components (hero/KPI/donut/bars), DB health, selectors."""
from __future__ import annotations

import streamlit as st

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800;900&display=swap');
html, body, [class*="css"] { font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif; }
.stApp { background: linear-gradient(180deg, #eef2fb 0%, #f6f8fc 320px, #f6f8fc 100%); }

/* ---------- sidebar ---------- */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0b1226 0%, #12244d 55%, #1b3a6b 100%) !important;
  border-right: 1px solid rgba(255,255,255,.08);
}
section[data-testid="stSidebar"] * { color: #dbe6f7 !important; }
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a {
  border-radius: 10px; margin: 2px 10px; padding: 7px 12px; font-weight: 600; font-size: .92rem;
  transition: all .18s ease;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a:hover {
  background: rgba(96,165,250,.22) !important; transform: translateX(3px);
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a[aria-current="page"] {
  background: linear-gradient(90deg, #2563eb, #38bdf8) !important; color: #fff !important;
  box-shadow: 0 6px 16px rgba(37,99,235,.45);
}
section[data-testid="stSidebar"] hr { border-color: rgba(255,255,255,.14); }

/* ---------- layout & cards ---------- */
.block-container { padding-top: 1.4rem; max-width: 1240px; animation: cdFade .45s ease both; }
@keyframes cdFade { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
.cd-card { background:#fff; border:1px solid #e2e8f0; border-radius:16px; padding:1.15rem 1.35rem;
  box-shadow: 0 4px 18px rgba(15,31,56,.07); transition: transform .18s ease, box-shadow .18s ease; }
.cd-card:hover { transform: translateY(-2px); box-shadow: 0 10px 26px rgba(15,31,56,.12); }
.cd-title { font-size:2.15rem; font-weight:900; letter-spacing:-.02em; color:#0f1f38; margin:0 0 .15rem; }
.cd-sub { color:#5b6b82; font-size:1rem; margin-bottom:.7rem; }
.cd-badge { display:inline-block; padding:.28rem .8rem; border-radius:999px;
  background:linear-gradient(90deg,#2563eb,#0ea5e9); color:#fff; font-size:.72rem; font-weight:800;
  letter-spacing:.04em; text-transform:uppercase; box-shadow:0 4px 12px rgba(37,99,235,.35); }
.cd-dbok { color:#047857; font-weight:700; } .cd-dberr { color:#b91c1c; font-weight:700; }

/* ---------- hero ---------- */
.cd-hero { border-radius:22px; padding:1.9rem 2.1rem; color:#fff; position:relative; overflow:hidden;
  background: linear-gradient(120deg,#0b1226,#1d4ed8 55%,#0ea5e9); background-size:180% 180%;
  animation: cdHeroShift 9s ease infinite alternate; box-shadow:0 14px 34px rgba(29,78,216,.35); }
@keyframes cdHeroShift { from { background-position:0% 40%; } to { background-position:100% 60%; } }
.cd-hero h1 { font-size:2.3rem; font-weight:900; margin:0 0 .3rem; letter-spacing:-.02em; }
.cd-hero p { opacity:.88; margin:0; font-size:1.02rem; max-width:640px; }
.cd-hero .cd-hero-emoji { font-size:2.6rem; float:right; filter: drop-shadow(0 8px 16px rgba(0,0,0,.35)); }

/* ---------- KPI cards (HTML) & st.metric ---------- */
.cd-kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:14px; margin:1rem 0; }
.cd-kpi { background:#fff; border:1px solid #e2e8f0; border-top:4px solid #2563eb; border-radius:16px;
  padding:1rem 1.15rem; box-shadow:0 4px 16px rgba(15,31,56,.07); transition:transform .18s ease; }
.cd-kpi:hover { transform:translateY(-3px); }
.cd-kpi .v { font-size:1.65rem; font-weight:900; color:#0f1f38; line-height:1.15; }
.cd-kpi .l { font-size:.78rem; font-weight:700; color:#64748b; text-transform:uppercase; letter-spacing:.05em; }
div[data-testid="stMetric"] { background:#fff; border:1px solid #e2e8f0; border-radius:16px;
  padding:.85rem 1.05rem; box-shadow:0 4px 16px rgba(15,31,56,.06); transition:transform .18s ease; }
div[data-testid="stMetric"]:hover { transform:translateY(-2px); }
div[data-testid="stMetricValue"] { font-weight:900; color:#0f1f38; }

/* ---------- buttons, inputs, tables, expanders ---------- */
.stButton > button, .stDownloadButton > button { border-radius:12px; font-weight:700; padding:.45rem 1.1rem;
  transition: all .16s ease; border:1px solid #cbd5e1; }
.stButton > button:hover, .stDownloadButton > button:hover { transform:translateY(-1px); box-shadow:0 8px 18px rgba(15,31,56,.16); }
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background:linear-gradient(90deg,#2563eb,#0ea5e9) !important; border:none !important; color:#fff !important; }
div[data-testid="stTextInput"] input, div[data-testid="stNumberInput"] input,
div[data-testid="stSelectbox"] > div:first-child, div[data-testid="stMultiSelect"] > div:first-child {
  border-radius:10px !important; }
div[data-testid="stDataFrame"] { border:1px solid #e2e8f0; border-radius:14px; overflow:hidden;
  box-shadow:0 4px 16px rgba(15,31,56,.06); }
details[data-testid="stExpander"] { background:#fff; border:1px solid #e2e8f0; border-radius:14px;
  box-shadow:0 3px 12px rgba(15,31,56,.05); margin-bottom:.5rem; }
div[data-testid="stAlert"] { border-radius:12px; }

/* ---------- score donut & bars ---------- */
.cd-donut-wrap { display:flex; align-items:center; gap:1.4rem; flex-wrap:wrap; }
.cd-donut { width:150px; height:150px; border-radius:50%; display:flex; align-items:center; justify-content:center;
  flex:none; box-shadow:0 10px 24px rgba(15,31,56,.16); }
.cd-donut-hole { width:104px; height:104px; border-radius:50%; background:#fff; display:flex; flex-direction:column;
  align-items:center; justify-content:center; }
.cd-donut-hole .n { font-size:1.7rem; font-weight:900; color:#0f1f38; line-height:1; }
.cd-donut-hole .t { font-size:.65rem; font-weight:700; color:#64748b; text-transform:uppercase; letter-spacing:.06em; }
.cd-bar-row { margin:.42rem 0; }
.cd-bar-label { display:flex; justify-content:space-between; font-size:.82rem; font-weight:700; color:#334155; margin-bottom:.18rem; }
.cd-bar-track { height:11px; border-radius:999px; background:#e2e8f0; overflow:hidden; }
.cd-bar-fill { height:100%; border-radius:999px; transition:width .8s cubic-bezier(.22,1,.36,1); }
.cd-step { background:#fff; border:1px solid #e2e8f0; border-radius:16px; padding:1rem; text-align:center;
  box-shadow:0 4px 14px rgba(15,31,56,.06); transition:transform .18s ease; }
.cd-step:hover { transform:translateY(-3px) scale(1.02); }
.cd-step .ic { font-size:1.7rem; } .cd-step .nm { font-weight:800; color:#0f1f38; margin-top:.3rem; font-size:.9rem; }
.cd-open { display:inline-block; margin-top:.55rem; padding:.32rem .85rem; border-radius:999px; text-decoration:none !important;
  background:linear-gradient(90deg,#2563eb,#0ea5e9); color:#fff !important; font-size:.78rem; font-weight:800;
  box-shadow:0 4px 12px rgba(37,99,235,.35); transition:all .16s ease; }
.cd-open:hover { transform:translateY(-1px); box-shadow:0 8px 18px rgba(37,99,235,.5); }
.cd-open-btn { display:block; text-align:center; padding:.65rem 1rem; margin-bottom:.4rem; border-radius:14px;
  text-decoration:none !important; background:#fff; border:1px solid #e2e8f0; color:#0f1f38 !important; font-weight:800;
  box-shadow:0 4px 14px rgba(15,31,56,.07); transition:all .16s ease; }
.cd-open-btn:hover { background:linear-gradient(90deg,#2563eb,#0ea5e9); color:#fff !important; transform:translateY(-2px); }
::-webkit-scrollbar { width:10px; height:10px; } ::-webkit-scrollbar-thumb { background:#b6c4dc; border-radius:99px; }
::-webkit-scrollbar-track { background:transparent; }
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
