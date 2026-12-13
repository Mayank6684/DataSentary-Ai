"""Application settings loaded from environment / .env.

Defaults target a local PostgreSQL instance (Homebrew on macOS uses the
OS user with peer/trust auth, so POSTGRES_USER defaults sensibly below).
Override every value via .env — never hardcode credentials.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv
def _config_value(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value:
        return value

    try:
        import streamlit as st
        return str(st.secrets.get(name, default))
    except Exception:
        return default

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _int_env(name: str, default: int) -> int:
    try:
        return int(_config_value(name, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    app_name: str = field(default_factory=lambda: _config_value("APP_NAME", "CleanData AI"))
    app_env: str = field(default_factory=lambda: _config_value("APP_ENV", "development"))
    log_level: str = field(default_factory=lambda: _config_value("LOG_LEVEL", "INFO"))
    project_root: Path = PROJECT_ROOT

    postgres_host: str = field(default_factory=lambda: _config_value("POSTGRES_HOST", "localhost"))
    postgres_port: int = field(default_factory=lambda: _int_env("POSTGRES_PORT", 5432))
    postgres_db: str = field(default_factory=lambda: _config_value("POSTGRES_DB", "cleandata_db"))
    postgres_user: str = field(default_factory=lambda: _config_value("POSTGRES_USER", "postgres"))
    postgres_password: str = field(default_factory=lambda: _config_value("POSTGRES_PASSWORD", ""))
    database_url_override: str = field(
    default_factory=lambda: _config_value("DATABASE_URL", "")
)

    max_upload_mb: int = field(default_factory=lambda: _int_env("MAX_UPLOAD_MB", 50))

    @property
    def data_dir(self) -> Path:
        raw = os.getenv("DATA_DIR", "data")
        p = Path(raw)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def staging_dir(self) -> Path:
        return self.data_dir / "staging"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"

    @property
    def database_url(self) -> str:
        """SQLAlchemy URL for PostgreSQL via psycopg v3.

        Normalizes Supabase-style URLs (postgres://, postgresql://) and forces
        sslmode=require for *.supabase.com hosts when not already specified.
        """
        if self.database_url_override:
            url = self.database_url_override.strip().strip('"').strip("'")
            if url.upper().startswith("DATABASE_URL="):  # pasted whole .env line into secrets
                url = url.split("=", 1)[1].strip().strip('"').strip("'")
            if url.startswith("postgres://"):
                url = "postgresql+psycopg://" + url[len("postgres://"):]
            elif url.startswith("postgresql://"):
                url = "postgresql+psycopg://" + url[len("postgresql://"):]
        else:
            auth = self.postgres_user
            if self.postgres_password:
                auth = f"{self.postgres_user}:{self.postgres_password}"
            url = (
                f"postgresql+psycopg://{auth}@{self.postgres_host}:"
                f"{self.postgres_port}/{self.postgres_db}"
            )
        if "supabase.com" in url and "sslmode=" not in url:
            url += ("&" if "?" in url else "?") + "sslmode=require"
        return url

    @property
    def is_pgbouncer_pooler(self) -> bool:
        """Transaction-mode pooling (e.g. Supabase port 6543) forbids prepared statements."""
        url = self.database_url
        return ":6543" in url or "pgbouncer=true" in url

    def ensure_data_dirs(self) -> None:
        for d in (self.raw_dir, self.staging_dir, self.processed_dir, self.models_dir, self.reports_dir):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
