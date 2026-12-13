"""Data quality scoring (Phase 3) — project-defined methodology.

    Q = 0.30·C + 0.20·U + 0.20·V + 0.15·T + 0.15·S

  C Completeness       = 100·(non-missing cells / all cells)
  U Uniqueness         = 100·(1 − duplicate rows beyond first / rows);
                         if business key columns are given, key duplicates are used instead
  V Validity           = 100·(cells passing parse + business-rule checks / all cells);
                         the checks applied are listed in the output
  T Type consistency   = cell-weighted mean of per-column dominant-type share
  S Standardization    = share of standardized cells among text/date columns
                         (trimmed, single casing per category, dominant date pattern)

If a dimension is not applicable (e.g. S for a purely numeric dataset, U when all
values are missing), its weight is redistributed proportionally over the applicable
dimensions and the effective weights are reported — never silently scored as perfect.
Weights are configurable via the `weights` argument (must sum to 1 when all apply).
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from core.profiling.profiler import _try_parse_dates, _try_parse_numbers, infer_column_type
from core.quality.detector import invalid_cell_mask
from utils.constants import QUALITY_WEIGHTS

_DATE_PATTERNS = [
    ("iso", r"^\d{4}-\d{2}-\d{2}"),
    ("dmy_slash", r"^\d{1,2}/\d{1,2}/\d{4}$"),
    ("mdy_slash", r"^\d{1,2}/\d{1,2}/\d{4}$"),
    ("dmy_dash", r"^\d{1,2}-\d{1,2}-\d{4}$"),
    ("iso_datetime", r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}"),
]


def _date_pattern_share(s: pd.Series) -> float:
    text = s.dropna().astype(str).str.strip()
    if len(text) == 0:
        return 1.0
    counts: dict[str, int] = {}
    for pat_name, pat in _DATE_PATTERNS:
        counts[pat_name] = int(text.str.match(pat).sum())
    best = max(counts.values()) if counts else 0
    return best / len(text)


def _standardized_share(s: pd.Series, ctype: str) -> float | None:
    """Fraction of non-missing cells that are standardized; None if N/A."""
    non_null = s.dropna()
    if len(non_null) == 0:
        return None
    if ctype in ("categorical", "text"):
        text = non_null.astype(str)
        trimmed_ok = text == text.str.strip()
        lowered = text.str.strip().str.lower()
        single_form_groups = {
            key for key, group in text.groupby(lowered) if group.nunique() == 1
        }
        case_ok = lowered.isin(single_form_groups)
        return float((trimmed_ok & case_ok).mean())
    if ctype == "date":
        return _date_pattern_share(s)
    return None  # numeric/boolean: standardization not applicable


def _type_consistency(s: pd.Series, ctype: str) -> float:
    non_null = s.dropna()
    if len(non_null) == 0:
        return 100.0
    if ctype == "numeric":
        _, rate = _try_parse_numbers(s)
        return 100.0 * rate
    if ctype == "date":
        _, rate = _try_parse_dates(s)
        return 100.0 * rate
    if s.dtype == object:
        families = non_null.map(lambda v: type(v).__name__)
        return 100.0 * float(families.value_counts(normalize=True).iloc[0])
    return 100.0


def score_column(name: str, s: pd.Series, ctype: str, invalid_mask_col: pd.Series) -> dict:
    n = len(s)
    missing = int(s.isna().sum())
    non_null = int(s.notna().sum())
    dims: dict[str, dict] = {}
    dims["completeness"] = {
        "score": round(100.0 * (1 - missing / n), 2) if n else 0.0,
        "applicable": True,
        "explanation": f"{non_null:,}/{n:,} non-missing",
    }
    if non_null > 0:
        dims["uniqueness"] = {
            "score": round(100.0 * s.nunique(dropna=True) / non_null, 2),
            "applicable": True,
            "explanation": "unique / non-missing values",
        }
    else:
        dims["uniqueness"] = {"score": None, "applicable": False, "explanation": "all values missing"}
    invalid = int(invalid_mask_col.sum()) if invalid_mask_col is not None else 0
    dims["validity"] = {
        "score": round(100.0 * (1 - invalid / n), 2) if n else 0.0,
        "applicable": True,
        "explanation": f"{invalid:,} invalid cells (parse failures + rule violations)",
    }
    dims["type_consistency"] = {
        "score": round(_type_consistency(s, ctype), 2),
        "applicable": True,
        "explanation": "share of values matching the dominant/inferred type",
    }
    std_share = _standardized_share(s, ctype)
    dims["standardization"] = {
        "score": round(100.0 * std_share, 2) if std_share is not None else None,
        "applicable": std_share is not None,
        "explanation": "trimmed + single casing (text) or dominant date pattern" if std_share is not None else "not applicable to this column type",
    }
    total, _ = _combine(dims)
    return {"column_name": name, "inferred_type": ctype, "score": total, "dimensions": dims}


def _combine(dims: dict[str, dict], weights: dict[str, float] | None = None) -> tuple[float, dict]:
    w = dict(weights or QUALITY_WEIGHTS)
    applicable = {k: v for k, v in dims.items() if v.get("applicable") and v.get("score") is not None}
    if not applicable:
        return 0.0, {}
    w_applicable = {k: w.get(k, 0.0) for k in applicable}
    total_w = sum(w_applicable.values())
    if total_w <= 0:
        return 0.0, {}
    effective = {k: round(v / total_w, 4) for k, v in w_applicable.items()}
    score = sum(dims[k]["score"] * effective[k] for k in applicable)
    return round(float(score), 2), effective


def score_dataset(
    df: pd.DataFrame,
    column_types: dict[str, str] | None = None,
    rules=(),
    key_columns: list[str] | None = None,
    weights: dict[str, float] | None = None,
) -> dict:
    """Full dataset + column quality scores with dimension breakdown."""
    types = column_types or {c: infer_column_type(df[c]) for c in df.columns}
    n_rows, n_cols = len(df), len(df.columns)
    total_cells = max(n_rows * n_cols, 1)
    invalid_mask = invalid_cell_mask(df, types, rules)

    columns = {
        str(col): score_column(str(col), df[col], types[col], invalid_mask[col])
        for col in df.columns
    }

    completeness = 100.0 * float(df.notna().sum().sum()) / total_cells

    dup_extra = int(df.duplicated(keep="first").sum())
    basis = "exact duplicate rows"
    if key_columns:
        usable = [c for c in key_columns if c in df.columns]
        if usable:
            dup_extra = int(df.duplicated(subset=usable, keep="first").sum())
            basis = f"duplicate business keys {usable}"
    uniqueness = 100.0 * (1 - dup_extra / max(n_rows, 1)) if n_rows else 0.0

    validity = 100.0 * (1 - float(invalid_mask.sum().sum()) / total_cells)

    # T: cell-weighted mean of column type consistency
    t_values, t_weights = [], []
    for col in df.columns:
        t_values.append(columns[str(col)]["dimensions"]["type_consistency"]["score"])
        t_weights.append(n_rows)
    type_consistency = float(np.average(t_values, weights=t_weights)) if t_values else 100.0

    # S: standardized share among applicable columns (non-missing cells)
    std_num, std_den = 0.0, 0
    for col in df.columns:
        share = _standardized_share(df[col], types[col])
        if share is not None:
            cnt = int(df[col].notna().sum())
            std_num += share * cnt
            std_den += cnt
    standardization = (100.0 * std_num / std_den) if std_den else None

    dims = {
        "completeness": {"score": round(completeness, 2), "applicable": True,
                         "explanation": f"{int(df.notna().sum().sum()):,} non-missing of {total_cells:,} cells"},
        "uniqueness": {"score": round(uniqueness, 2), "applicable": n_rows > 0,
                       "explanation": basis},
        "validity": {"score": round(validity, 2), "applicable": True,
                     "explanation": f"{int(invalid_mask.sum().sum()):,} invalid cells (type parse failures + configured rule violations)"},
        "type_consistency": {"score": round(type_consistency, 2), "applicable": True,
                             "explanation": "cell-weighted mean of per-column dominant-type share"},
        "standardization": {"score": round(standardization, 2) if standardization is not None else None,
                            "applicable": standardization is not None,
                            "explanation": "share of standardized text/date cells" if standardization is not None else "no text/date columns — dimension excluded, weights renormalized"},
    }
    score, effective = _combine(dims, weights)
    return {
        "score": score,
        "dimensions": dims,
        "effective_weights": effective,
        "configured_weights": dict(weights or QUALITY_WEIGHTS),
        "columns": columns,
        "checks_applied": [
            "missing-value scan",
            "exact-duplicate scan" + (f"; business-key duplicates on {key_columns}" if key_columns else ""),
            "type parse checks (numeric/date per inferred type)",
            f"{len(list(rules))} business rule(s)" if rules else "no business rules configured (validity = parse checks only)",
        ],
        "methodology": "Project-defined: Q = 0.30C + 0.20U + 0.20V + 0.15T + 0.15S (weights renormalized over applicable dimensions). Not a universal industry standard.",
    }
