"""Data quality detection engine (Phase 3).

Detects missing values, exact/business-key duplicates, inconsistent text,
invalid dates, type inconsistencies, IQR outliers, and violations of
user-supplied business rules. Every issue carries a recommended correction
and sample row positions. Nothing is auto-fixed or deleted here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from core.profiling.profiler import _try_parse_dates, _try_parse_numbers, infer_column_type

_ID_TOKENS = {"id", "code", "key", "no", "number", "sku", "ref"}


@dataclass(frozen=True)
class RangeRule:
    column: str
    min_value: float | None = None
    max_value: float | None = None


@dataclass(frozen=True)
class AllowedValuesRule:
    column: str
    allowed_values: tuple[str, ...]
    case_insensitive: bool = True


@dataclass(frozen=True)
class RegexRule:
    column: str
    pattern: str


@dataclass(frozen=True)
class DateOrderRule:
    start_column: str
    end_column: str


@dataclass(frozen=True)
class NotNullRule:
    column: str


Rule = RangeRule | AllowedValuesRule | RegexRule | DateOrderRule | NotNullRule


def _positions(mask: pd.Series, limit: int = 25) -> list[int]:
    idx = np.flatnonzero(np.asarray(mask.fillna(False)))[:limit]
    return [int(i) for i in idx]


def _severity_by_pct(pct: float) -> str:
    if pct >= 50:
        return "critical"
    if pct >= 25:
        return "high"
    if pct >= 10:
        return "medium"
    return "low"


def is_identifier_like(column: str) -> bool:
    tokens = set(re.split(r"[^a-z]+", str(column).lower())) - {""}
    return bool(tokens & _ID_TOKENS) or str(column).lower().endswith("id")


def _issue(issue_type, column, severity, count, description, recommendation, mask=None, extra=None):
    return {
        "issue_type": issue_type,
        "column_name": column,
        "severity": severity,
        "issue_count": int(count),
        "description": description,
        "recommended_correction": recommendation,
        "sample_record_refs": {
            "row_positions": _positions(mask) if mask is not None else [],
            "truncated": bool(mask is not None and int(np.asarray(mask.fillna(False)).sum()) > 25),
            **(extra or {}),
        },
    }


def rule_violation_masks(df: pd.DataFrame, rules=()) -> dict[str, pd.Series]:
    """Column -> boolean mask of cells violating rules on that column."""
    masks: dict[str, pd.Series] = {c: pd.Series(False, index=df.index) for c in df.columns}
    for rule in rules:
        if isinstance(rule, RangeRule) and rule.column in df.columns:
            vals = pd.to_numeric(df[rule.column], errors="coerce")
            mask = pd.Series(False, index=df.index)
            if rule.min_value is not None:
                mask |= vals.notna() & (vals < rule.min_value)
            if rule.max_value is not None:
                mask |= vals.notna() & (vals > rule.max_value)
            masks[rule.column] |= mask.fillna(False)
        elif isinstance(rule, AllowedValuesRule) and rule.column in df.columns:
            vals = df[rule.column]
            if rule.case_insensitive:
                allowed = {str(a).strip().lower() for a in rule.allowed_values}
                bad = vals.notna() & ~vals.astype(str).str.strip().str.lower().isin(allowed)
            else:
                bad = vals.notna() & ~vals.astype(str).isin([str(a) for a in rule.allowed_values])
            masks[rule.column] |= bad.fillna(False)
        elif isinstance(rule, RegexRule) and rule.column in df.columns:
            vals = df[rule.column]
            bad = vals.notna() & ~vals.astype(str).str.contains(rule.pattern, regex=True, na=False)
            masks[rule.column] |= bad.fillna(False)
        elif isinstance(rule, DateOrderRule) and rule.start_column in df.columns and rule.end_column in df.columns:
            start = pd.to_datetime(df[rule.start_column], errors="coerce", format="mixed")
            end = pd.to_datetime(df[rule.end_column], errors="coerce", format="mixed")
            bad = start.notna() & end.notna() & (end < start)
            masks[rule.end_column] |= bad.fillna(False)
        elif isinstance(rule, NotNullRule) and rule.column in df.columns:
            masks[rule.column] |= df[rule.column].isna()
    return masks


def invalid_cell_mask(df: pd.DataFrame, column_types: dict[str, str], rules=()) -> pd.DataFrame:
    """Cells that fail parsing (per inferred type) or any business rule. Used for Validity."""
    mask = pd.DataFrame(False, index=df.index, columns=df.columns)
    for col in df.columns:
        s = df[col]
        ctype = column_types.get(col, "categorical")
        non_null = s.notna() & (s.astype(str).str.strip() != "")
        if ctype == "numeric":
            numeric, _ = _try_parse_numbers(s)
            mask[col] |= (non_null & numeric.isna()).fillna(False)
        elif ctype == "date":
            parsed, _ = _try_parse_dates(s)
            full = pd.Series(index=s.index, dtype=bool)
            full.loc[parsed.index] = parsed.isna().values
            mask[col] |= (non_null & full).fillna(False)
    for col, rmask in rule_violation_masks(df, rules).items():
        mask[col] |= rmask.fillna(False)
    return mask


def detect_issues(
    df: pd.DataFrame,
    column_types: dict[str, str] | None = None,
    rules=(),
    key_columns: list[str] | None = None,
    detect_outliers: bool = True,
) -> list[dict]:
    types = column_types or {c: infer_column_type(df[c]) for c in df.columns}
    issues: list[dict] = []
    n = len(df)

    # 1) Missing values ------------------------------------------------------
    for col in df.columns:
        s = df[col]
        missing = int(s.isna().sum())
        if missing:
            pct = 100.0 * missing / max(n, 1)
            rec = (
                "Identifier-like column: review manually — do not impute statistically."
                if is_identifier_like(col)
                else f"Consider imputation (mean/median/mode/constant) or review source records ({pct:.1f}% missing)."
            )
            issues.append(_issue("missing_values", col, _severity_by_pct(pct), missing,
                                 f"{missing:,} missing values ({pct:.1f}% of rows) in '{col}'.", rec,
                                 mask=s.isna()))

    # 2) Exact duplicates ----------------------------------------------------
    dup_mask = df.duplicated(keep="first")
    dup_extra = int(dup_mask.sum())
    if dup_extra:
        pct = 100.0 * dup_extra / max(n, 1)
        issues.append(_issue("duplicate_rows", None, "high" if pct >= 5 else "medium", dup_extra,
                             f"{dup_extra:,} exact duplicate rows beyond the first occurrence.",
                             "Review, then remove duplicates keeping first/last (Phase 4, with approval).",
                             mask=dup_mask))

    # 3) Duplicate business keys ---------------------------------------------
    if key_columns:
        key_columns = [c for c in key_columns if c in df.columns]
        if key_columns:
            dup_key = df.duplicated(subset=key_columns, keep="first")
            cnt = int(dup_key.sum())
            if cnt:
                issues.append(_issue("duplicate_business_keys", ",".join(key_columns),
                                     "high", cnt,
                                     f"{cnt:,} rows duplicate the business key {key_columns}.",
                                     "Investigate source system; deduplicate on this key with approval.",
                                     mask=dup_key))

    # 4-7) Per-column checks ---------------------------------------------------
    rule_masks = rule_violation_masks(df, rules)
    for col in df.columns:
        s = df[col]
        ctype = types.get(col, "categorical")
        non_null_mask = s.notna()

        if ctype in ("categorical", "text"):
            text = s[non_null_mask].astype(str)
            ws_mask = pd.Series(False, index=df.index)
            ws_mask.loc[text.index] = (text != text.str.strip()).values
            ws = int(ws_mask.sum())
            if ws:
                issues.append(_issue("inconsistent_text_whitespace", col, "medium" if ws / max(n, 1) > 0.1 else "low", ws,
                                     f"{ws:,} values in '{col}' have leading/trailing whitespace.",
                                     "Trim whitespace (safe standardization, Phase 4).", mask=ws_mask))
            # capitalization / category variants
            stripped_lower = text.str.strip().str.lower()
            bad_index: list = []
            for _, group in text.groupby(stripped_lower):
                if group.nunique() > 1:
                    bad_index.extend(group.index.tolist())
            if bad_index:
                mask = pd.Series(False, index=df.index)
                mask.loc[bad_index] = True
                cnt = int(mask.sum())
                issues.append(_issue("inconsistent_categories", col, "low", cnt,
                                     f"{cnt:,} values in '{col}' are case/whitespace variants of the same category.",
                                     "Standardize categorical casing with approval (Phase 4).", mask=mask))

        if ctype == "date":
            parsed, _ = _try_parse_dates(s)
            invalid = int(parsed.isna().sum()) if len(parsed) else 0
            if invalid:
                full = pd.Series(False, index=df.index)
                full.loc[parsed.index] = parsed.isna().values
                issues.append(_issue("invalid_dates", col, _severity_by_pct(100.0 * invalid / max(n, 1)), invalid,
                                     f"{invalid:,} values in '{col}' cannot be parsed as dates.",
                                     "Fix source format or parse with the correct format string (Phase 4).", mask=full))
        elif ctype in ("categorical", "text"):
            _, rate = _try_parse_dates(s)
            sample_len = s.dropna().astype(str).head(20).str.len().mean() if s.notna().any() else 0
            if 0.2 <= rate < 0.8 and sample_len >= 6:
                parsed, _ = _try_parse_dates(s)
                full = pd.Series(False, index=df.index)
                full.loc[parsed.index] = parsed.isna().values
                issues.append(_issue("invalid_date_format", col, "medium", int(full.sum()),
                                     f"Column '{col}' looks partly date-like ({rate:.0%} parse) with inconsistent formats.",
                                     "Standardize date format after review.", mask=full))

        # type consistency: mixed python types / mostly-numeric failures
        if ctype == "numeric" and not pd.api.types.is_numeric_dtype(s):
            numeric, rate = _try_parse_numbers(s)
            failed = int((s.notna() & numeric.isna()).sum())
            if failed and rate >= 0.5:
                mask = s.notna() & numeric.isna()
                issues.append(_issue("invalid_type", col, "medium", failed,
                                     f"{failed:,} values in '{col}' are non-numeric in a mostly numeric column.",
                                     "Convert or quarantine these values after review.", mask=mask))
        if s.dtype == object:
            families = s.dropna().map(lambda v: type(v).__name__)
            counts = families.value_counts()
            if len(counts) > 1:
                minority = int(len(families) - counts.iloc[0])
                if minority:
                    dominant = counts.index[0]
                    mask = s.notna() & (families.reindex(s.index).fillna(dominant) != dominant)
                    issues.append(_issue("type_inconsistency", col, "medium", minority,
                                         f"'{col}' mixes Python types {counts.to_dict()}; minority values may be wrong-typed.",
                                         "Coerce minority values to the column type after review.", mask=mask))

        # business-rule violations
        rmask = rule_masks.get(col)
        if rmask is not None and bool(rmask.any()):
            cnt = int(rmask.sum())
            issues.append(_issue("business_rule_violation", col, "high", cnt,
                                 f"{cnt:,} values in '{col}' violate configured business rules.",
                                 "Review the rule definitions and source records before correcting.", mask=rmask))

        # statistical outliers (IQR) — flagged for review, never auto-removed
        if detect_outliers and ctype == "numeric":
            numeric, _ = _try_parse_numbers(s)
            if numeric.notna().sum() >= 4:
                q1, q3 = numeric.quantile(0.25), numeric.quantile(0.75)
                iqr = q3 - q1
                if pd.notna(iqr) and iqr > 0:
                    mask = numeric.notna() & ((numeric < q1 - 1.5 * iqr) | (numeric > q3 + 1.5 * iqr))
                    cnt = int(mask.sum())
                    if cnt:
                        pct = 100.0 * cnt / max(n, 1)
                        sev = "high" if pct >= 5 else "medium" if pct >= 1 else "low"
                        issues.append(_issue("statistical_outlier", col, sev, cnt,
                                             f"{cnt:,} IQR outliers in '{col}' (outside [{q1 - 1.5 * iqr:.4g}, {q3 + 1.5 * iqr:.4g}]).",
                                             "Review; outliers may be genuine. Cap/remove only with approval (Phase 4).",
                                             mask=mask.fillna(False)))
    return issues
