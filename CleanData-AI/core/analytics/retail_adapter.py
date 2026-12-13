"""Online Retail II adapter: maps a dataset's real columns to canonical names.

Matching is case/space-insensitive (``Unit Price`` ≡ ``UnitPrice``). The generic
engines never assume these names — only this adapter and the retail queries do.
Required: InvoiceNo, Quantity, InvoiceDate, UnitPrice. Optional: StockCode,
Description, CustomerID, Country.
"""
from __future__ import annotations

import re

import pandas as pd

_CANONICAL = {
    "invoice": "invoiceno",
    "stock_code": "stockcode",
    "description": "description",
    "quantity": "quantity",
    "date": "invoicedate",
    "price": "unitprice",
    "customer": "customerid",
    "country": "country",
}
_REQUIRED = ("invoice", "quantity", "date", "price")


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def detect_retail_columns(df: pd.DataFrame) -> dict[str, str] | None:
    """Return {canonical: actual_column_name} or None if required columns are absent."""
    by_norm = {_norm(c): c for c in df.columns}
    mapping: dict[str, str] = {}
    for canonical, norm_name in _CANONICAL.items():
        if norm_name in by_norm:
            mapping[canonical] = by_norm[norm_name]
    if all(req in mapping for req in _REQUIRED):
        return mapping
    return None
