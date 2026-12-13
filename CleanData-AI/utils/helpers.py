"""Small shared helpers."""
from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path


def new_uuid() -> str:
    return str(uuid.uuid4())


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_filename(filename: str) -> str:
    """Strip paths and unsafe characters; keep extension."""
    name = Path(filename).name
    name = re.sub(r"[^\w.\-]+", "_", name, flags=re.UNICODE).strip("._")
    return name or "dataset"
