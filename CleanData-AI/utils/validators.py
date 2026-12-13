"""Input validators (Phase 1: extension/size; deeper checks in later phases)."""
from __future__ import annotations

from pathlib import Path

from utils.constants import SUPPORTED_EXTENSIONS


def validate_upload_filename(filename: str, max_bytes: int) -> tuple[bool, str]:
    name = Path(filename).name  # strips any directory traversal
    ext = Path(name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        return False, f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
    if not name or name in {".", ".."}:
        return False, "Invalid filename."
    _ = max_bytes  # size checked against actual bytes in ingestion (Phase 2)
    return True, ""
