"""Shared Streamlit UI: theme, components (hero/KPI/donut/bars), DB health, selectors."""
from __future__ import annotations

import streamlit as st

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap');
:root{
  --ink:#0f172a;
  --muted:#64748b;
  --line:#e2e8f0;
  --card:#ffffff;
  --glow:#3b82f6;
  --accent:#2563eb;
  --success:#10b981;
  --warn:#f59e0b;
  --danger:#ef4444;
}
html, body, [class*="css"] { font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif; }
.stApp {
  background:
    radial-gradient(circle at 10% 20%, rgba(37,99,235,.12) 0%, transparent 45%),
    radial-gradient(circle at 90% 80%, rgba(14,165,233,.10) 0%, transparent 45%),
    linear-gradient(180deg, #f8fafc 0%, #f1f5f9 100%);
}

/* ---------- sidebar ---------- */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0f172a 0%, #1e293b 55%, #334155 100%) !important;
  border-right: 1px solid rgba(255,255,255,.06);
}
section[data-testid="stSidebar"] * { color: #e2e8f0 !important; }
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a {
  border-radius: 10px; margin: 3px 10px; padding: 7px 12px; font-weight: 600; font-size: .92rem;
  transition: all .18s ease; color: #cbd5e1 !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a:hover {
  background: rgba(59,130,246,.18) !important; color: #fff !important; transform: translateX(3px);
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a[aria-current="page"] {
  background: linear-gradient(90deg, #2563eb, #3b82f6) !important; color: #fff !important;
  box-shadow: 0 6px 16px rgba(37,99,235,.45);
}
section[data-testid="stSidebar"] hr { border-color: rgba(255,255,255,.08); }

/* ---------- mesh glow layer ---------- */
.cd-mesh {
  position: fixed; top: 0; left: 0; width: 100vw; height: 100vh; z-index: 0; pointer-events: none;
  overflow: hidden;
}
.cd-blob {
  position: absolute; border-radius: 50%; filter: blur(68px); opacity: .55; animation: cdFloat 14s ease-in-out infinite;
}
.cd-blob:nth-child(1){ top: 10%; left: 15%; width: 600px; height: 600px; background: #2563eb; animation-delay: 0s; }
.cd-blob:nth-child(2){ bottom: 15%; right: 10%; width: 700px; height: 700px; background: #0ea5e9; animation-delay: -4s; }
.cd-blob:nth-child(3){ top: 40%; left: 45%; width: 500px; height: 500px; background: #8b5cf6; animation-delay: -8s; }
@keyframes cdFloat { 0%,100%{ transform: translate(0,0) scale(1); } 50%{ transform: translate(30px,-40px) scale(1.05); } }

/* ---------- layout & cards ---------- */
.block-container { padding-top: 2rem; max-width: 1240px; position: relative; z-index: 1; animation: cdFade .5s ease both; }
@keyframes cdFade { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
.cd-card { background: var(--card); border: 1px solid var(--line); border-radius: 20px; padding: 1.35rem 1.5rem;
  box-shadow: 0 8px 24px rgba(15,23,42,.06); transition: transform .22s ease, box-shadow .22s ease, border-color .22s ease;
  backdrop-filter: blur(6px); }
.cd-card:hover { transform: translateY(-3px); box-shadow: 0 14px 32px rgba(15,23,42,.10); border-color: #cbd5e1; }
.cd-card-glass {
  background: rgba(255,255,255,.65); border: 1px solid rgba(255,255,255,.5); border-radius: 20px;
  padding: 1.15rem 1.35rem; box-shadow: 0 8px 24px rgba(15,23,42,.04); backdrop-filter: blur(12px);
}
.cd-title { font-size: 2.15rem; font-weight: 900; letter-spacing: -.02em; color: var(--ink); margin: 0 0 .2rem; }
.cd-sub { color: var(--muted); font-size: 1rem; margin-bottom: .65rem; }
.cd-badge { display: inline-block; padding: .3rem .85rem; border-radius: 999px;
  background: linear-gradient(90deg, #2563eb, #0ea5e9); color: #fff; font-size: .72rem; font-weight: 800;
  letter-spacing: .04em; text-transform: uppercase; box-shadow: 0 4px 12px rgba(37,99,235,.35); }
.cd-dbok { color: var(--success); font-weight: 700; } .cd-dberr { color: var(--danger); font-weight: 700; }

/* ---------- hero ---------- */
.cd-hero { border-radius: 28px; padding: 2.2rem 2.4rem; color: #fff; position: relative; overflow: hidden; z-index: 1;
  background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 45%, #3b82f6 100%);
  animation: cdHeroShift 10s ease infinite alternate;
  box-shadow: 0 20px 40px rgba(15,23,42,.25), inset 0 0 0 1px rgba(255,255,255,.12); }
@keyframes cdHeroShift { from { background-position: 0% 50%; } to { background-position: 100% 50%; } }
.cd-hero::before {
  content: ""; position: absolute; inset: 0; background: url("data:image/svg+xml,%3Csvg width='40' height='40' viewBox='0 0 40 40' xmlns='http://www.w3.org/2000/svg'%3E%3Cg fill='%233b82f6' fill-opacity='.06'%3E%3Cpath d='M0 40h40v-40H0v40zm30-30h10v10h-10v-10z'/%3E%3C/g%3E%3C/svg%3E");
  opacity: .35; z-index: 0;
}
.cd-hero > * { position: relative; z-index: 1; }
.cd-hero h1 { font-size: 2.5rem; font-weight: 900; margin: 0 0 .35rem; letter-spacing: -.02em; line-height: 1.1; }
.cd-hero p { opacity: .92; margin: 0; font-size: 1.08rem; max-width: 700px; line-height: 1.5; }
.cd-hero .cd-hero-emoji { font-size: 3rem; float: right; filter: drop-shadow(0 12px 24px rgba(0,0,0,.35)); }

/* ---------- KPI cards ---------- */
.cd-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin: 1rem 0 1.5rem; }
.cd-kpi { background: var(--card); border: 1px solid var(--line); border-top: 4px solid var(--accent); border-radius: 20px;
  padding: 1.15rem 1.3rem; box-shadow: 0 8px 20px rgba(15,23,42,.06); transition: transform .2s ease, box-shadow .2s ease; }
.cd-kpi:hover { transform: translateY(-4px); box-shadow: 0 16px 32px rgba(15,23,42,.10); }
.cd-kpi .v { font-size: 1.85rem; font-weight: 900; color: var(--ink); line-height: 1.1; margin-bottom: .1rem; }
.cd-kpi .l { font-size: .75rem; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: .06em; }

div[data-testid="stMetric"] { background: var(--card); border: 1px solid var(--line); border-radius: 20px;
  padding: 1rem 1.15rem; box-shadow: 0 8px 20px rgba(15,23,42,.05); transition: transform .2s ease, box-shadow .2s ease;
  backdrop-filter: blur(4px); }
div[data-testid="stMetric"]:hover { transform: translateY(-3px); box-shadow: 0 14px 28px rgba(15,23,42,.08); border-color: #cbd5e1; }
div[data-testid="stMetricValue"] { font-weight: 900; color: var(--ink); }

/* ---------- buttons, inputs, tables, expanders ---------- */
.stButton > button, .stDownloadButton > button { border-radius: 14px; font-weight: 700; padding: .5rem 1.25rem;
  transition: all .18s ease; border: 1px solid var(--line); background: var(--card); color: var(--ink); }
.stButton > button:hover, .stDownloadButton > button:hover { transform: translateY(-2px); box-shadow: 0 10px 22px rgba(15,23,42,.14); }
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background: linear-gradient(90deg, #2563eb, #3b82f6) !important; border: none !important; color: #fff !important;
  box-shadow: 0 8px 20px rgba(37,99,235,.4); }
.stButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover {
  transform: translateY(-2px); box-shadow: 0 14px 26px rgba(37,99,235,.55); filter: brightness(1.05); }
div[data-testid="stTextInput"] input, div[data-testid="stNumberInput"] input,
div[data-testid="stSelectbox"] > div:first-child, div[data-testid="stMultiSelect"] > div:first-child {
  border-radius: 12px !important; }
div[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 18px; overflow: hidden;
  box-shadow: 0 8px 24px rgba(15,23,42,.06); }
details[data-testid="stExpander"] { background: var(--card); border: 1px solid var(--line); border-radius: 18px;
  box-shadow: 0 4px 16px rgba(15,23,42,.04); margin-bottom: .65rem; }
details[data-testid="stExpander"] > summary { font-weight: 700; color: var(--ink); }
div[data-testid="stAlert"] { border-radius: 14px; border: 1px solid var(--line); }

/* ---------- score donut & bars ---------- */
.cd-donut-wrap { display: flex; align-items: center; gap: 1.6rem; flex-wrap: wrap; }
.cd-donut { width: 170px; height: 170px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  box-shadow: 0 16px 32px rgba(15,23,42,.14); border: 6px solid #fff; background: #fff; }
.cd-donut-hole { width: 112px; height: 112px; border-radius: 50%; background: #fff; display: flex; flex-direction: column;
  align-items: center; justify-content: center; box-shadow: inset 0 0 16px rgba(0,0,0,.04); }
.cd-donut-hole .n { font-size: 1.9rem; font-weight: 900; color: var(--ink); line-height: 1; }
.cd-donut-hole .t { font-size: .7rem; font-weight: 800; color: var(--muted); text-transform: uppercase; letter-spacing: .07em; }
.cd-bar-row { margin: .45rem 0; }
.cd-bar-label { display: flex; justify-content: space-between; font-size: .85rem; font-weight: 700; color: #334155; margin-bottom: .2rem; }
.cd-bar-track { height: 12px; border-radius: 999px; background: #e2e8f0; overflow: hidden; }
.cd-bar-fill { height: 100%; border-radius: 999px; transition: width 1s cubic-bezier(.22,1,.36,1); }

/* ---------- step cards & anchor links ---------- */
.cd-step { background: var(--card); border: 1px solid var(--line); border-radius: 20px; padding: 1.25rem; text-align: center;
  box-shadow: 0 8px 24px rgba(15,23,42,.06); transition: transform .22s ease, box-shadow .22s ease, border-color .22s ease; }
.cd-step:hover { transform: translateY(-4px) scale(1.02); box-shadow: 0 16px 32px rgba(15,23,42,.10); border-color: #cbd5e1; }
.cd-step .ic { font-size: 1.9rem; display: block; margin-bottom: .5rem; }
.cd-step .nm { font-weight: 800; color: var(--ink); margin-top: .2rem; font-size: .95rem; }
.cd-open { display: inline-block; margin-top: .7rem; padding: .4rem .95rem; border-radius: 999px; text-decoration: none !important;
  background: linear-gradient(90deg, #2563eb, #0ea5e9); color: #fff !important; font-size: .8rem; font-weight: 800;
  box-shadow: 0 6px 16px rgba(37,99,235,.4); transition: all .18s ease; }
.cd-open:hover { transform: translateY(-2px); box-shadow: 0 10px 22px rgba(37,99,235,.55); }
.cd-open-btn { display: block; text-align: center; padding: .75rem 1rem; margin-bottom: .5rem; border-radius: 16px;
  text-decoration: none !important; background: var(--card); border: 1px solid var(--line); color: var(--ink) !important;
  font-weight: 800; box-shadow: 0 6px 18px rgba(15,23,42,.06); transition: all .18s ease; }
.cd-open-btn:hover { background: linear-gradient(90deg, #2563eb, #0ea5e9); color: #fff !important; transform: translateY(-3px); }
::-webkit-scrollbar { width: 10px; height: 10px; } ::-webkit-scrollbar-thumb { background: #94a3b8; border-radius: 99px; }
::-webkit-scrollbar-track { background: transparent; }
</style>
"""


def apply_theme() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)
    st.markdown(
        '<div class="cd-mesh">'
        '<div class="cd-blob"></div><div class="cd-blob"></div><div class="cd-blob"></div>'
        "</div>",
        unsafe_allow_html=True,
    )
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
