"""Excel workbook export with openpyxl via pandas (Phase 7). Returns bytes."""
from __future__ import annotations

import io

import pandas as pd


def _safe(df: pd.DataFrame | None) -> pd.DataFrame:
    return df if df is not None and len(df) else pd.DataFrame({"note": ["(no rows)"]})


def export_workbook(sheets: dict[str, pd.DataFrame]) -> bytes:
    """Write named sheets (order preserved). Sheet names are sanitized to Excel rules."""
    buf = io.BytesIO()
    used: set[str] = set()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, df in sheets.items():
            clean = str(name)[:31].strip("[]:*?/\\") or "sheet"
            base, n = clean, 2
            while clean in used:
                clean = f"{base[:28]}_{n}"
                n += 1
            used.add(clean)
            _safe(df).to_excel(writer, sheet_name=clean, index=False)
    return buf.getvalue()
