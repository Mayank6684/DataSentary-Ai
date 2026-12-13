"""Dataset ingestion: load CSV / Excel / Parquet bytes into a DataFrame.

Handles encoding detection, delimiter sniffing, Excel sheet selection,
missing/duplicate headers, and clear errors for empty/corrupt files.
Original bytes are never modified here; storage is the service layer's job.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

import pandas as pd

SUPPORTED_FORMATS = {".csv", ".xlsx", ".xls", ".parquet"}
_DELIMITER_CANDIDATES = [",", ";", "\t", "|"]


class IngestionError(ValueError):
    """Raised for any user-facing ingestion problem (empty, corrupt, unsupported)."""


def file_format(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_FORMATS:
        raise IngestionError(
            f"Unsupported file type '{ext or '(none)'}'. Allowed: {', '.join(sorted(SUPPORTED_FORMATS))}"
        )
    return ext.lstrip(".")


def detect_encoding(data: bytes) -> str:
    """Best-effort encoding detection via charset-normalizer."""
    try:
        from charset_normalizer import from_bytes

        result = from_bytes(data[:200_000]).best()
        if result is not None and result.encoding:
            return result.encoding
    except Exception:
        pass
    return "utf-8"


def decode_text(data: bytes, encoding: str | None = None) -> tuple[str, str]:
    """Decode trying utf-8-sig, then the requested/detected encoding."""
    if encoding:
        try:
            return data.decode(encoding), encoding
        except (UnicodeDecodeError, LookupError) as exc:
            raise IngestionError(f"Could not decode CSV with encoding '{encoding}': {exc}") from exc
    try:
        return data.decode("utf-8-sig"), "utf-8-sig"
    except UnicodeDecodeError:
        detected = detect_encoding(data)
        try:
            return data.decode(detected), detected
        except (UnicodeDecodeError, LookupError) as exc:
            raise IngestionError(f"Could not detect/decode CSV encoding: {exc}") from exc


def sniff_delimiter(text: str) -> str:
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters="".join(_DELIMITER_CANDIDATES))
        return dialect.delimiter
    except csv.Error:
        first_line = sample.splitlines()[0] if sample.splitlines() else ""
        counts = {d: first_line.count(d) for d in _DELIMITER_CANDIDATES}
        best = max(counts, key=counts.get)
        return best if counts[best] > 0 else ","


def list_excel_sheets(data: bytes) -> list[str]:
    try:
        with pd.ExcelFile(io.BytesIO(data)) as xls:
            return list(xls.sheet_names)
    except Exception as exc:
        raise IngestionError(f"Could not read Excel workbook: {exc}") from exc


def normalize_columns(df: pd.DataFrame, has_header: bool = True) -> tuple[pd.DataFrame, dict]:
    """Strip names, replace empty/Unnamed with col_i, de-duplicate with _2 suffixes."""
    mapping: dict[str, str] = {}
    seen: dict[str, int] = {}
    new_names: list[str] = []
    for i, col in enumerate(df.columns):
        name = str(col).strip()
        if not name or name.lower().startswith("unnamed"):
            name = f"col_{i + 1}"
        # pandas mangles duplicate headers to "a.1" — map back to our a_2 scheme
        import re as _re

        m = _re.match(r"^(.*)\.(\d+)$", name)
        if m and m.group(1) in seen and name not in seen:
            base = m.group(1)
            seen[base] += 1
            name = f"{base}_{seen[base]}"
            while name in seen:
                seen[base] += 1
                name = f"{base}_{seen[base]}"
            seen[name] = 1
            new_names.append(name)
            continue
        if name in seen:
            seen[name] += 1
            unique = f"{name}_{seen[name]}"
            while unique in seen:
                seen[name] += 1
                unique = f"{name}_{seen[name]}"
            mapping[name] = unique
            name = unique
        else:
            seen[name] = 1
        new_names.append(name)
    df = df.copy()
    df.columns = new_names
    meta = {"has_header": has_header, "renamed_columns": mapping}
    return df, meta


def validate_dataframe(df: pd.DataFrame) -> None:
    if df is None or len(df.columns) == 0:
        raise IngestionError("Dataset has no columns. Check the header row / delimiter.")
    if len(df) == 0:
        raise IngestionError("Dataset has no data rows (file is empty or headers only).")


def load_dataframe(
    data: bytes,
    filename: str,
    sheet_name: str | int | None = None,
    has_header: bool = True,
    encoding: str | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Load bytes into a DataFrame. Returns (df, metadata). Raises IngestionError."""
    if not data:
        raise IngestionError("Uploaded file is empty (0 bytes).")
    fmt = file_format(filename)
    meta: dict = {"file_format": fmt}
    try:
        if fmt == "csv":
            text, used_encoding = decode_text(data, encoding)
            delimiter = sniff_delimiter(text)
            meta.update(encoding=used_encoding, delimiter=delimiter)
            df = pd.read_csv(
                io.StringIO(text),
                sep=delimiter,
                header=0 if has_header else None,
                engine="python",
                dtype=object if not has_header else None,
                keep_default_na=True,
            )
            if not has_header:
                df = df.rename(columns={i: f"col_{i + 1}" for i in df.columns})
        elif fmt in ("xlsx", "xls"):
            sheets = list_excel_sheets(data)
            chosen = 0 if sheet_name is None else sheet_name
            if not has_header:
                df = pd.read_excel(io.BytesIO(data), sheet_name=chosen, header=None)
                df = df.rename(columns={i: f"col_{i + 1}" for i in df.columns})
            else:
                df = pd.read_excel(io.BytesIO(data), sheet_name=chosen)
            if isinstance(chosen, int) and 0 <= chosen < len(sheets):
                meta["sheet_name"] = sheets[chosen]
            elif isinstance(chosen, str):
                meta["sheet_name"] = chosen
            meta["available_sheets"] = sheets
        else:  # parquet
            df = pd.read_parquet(io.BytesIO(data))
    except IngestionError:
        raise
    except Exception as exc:
        raise IngestionError(f"Failed to parse {filename} as {fmt.upper()}: {exc}") from exc

    df, col_meta = normalize_columns(df, has_header=has_header)
    meta.update(col_meta)
    validate_dataframe(df)
    return df, meta
