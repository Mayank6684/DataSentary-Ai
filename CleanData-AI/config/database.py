"""Database engine/session management and health check."""
from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from config.settings import settings

log = logging.getLogger(__name__)


def get_engine(echo: bool = False) -> Engine:
    connect_args = {}
    if settings.is_pgbouncer_pooler:
        # PgBouncer in transaction mode cannot reuse server-side prepared statements.
        connect_args["prepare_threshold"] = None
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        echo=echo,
        connect_args=connect_args,
    )


engine: Engine = get_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional session: commit on success, rollback on error."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database() -> dict:
    """Run SELECT 1 and report Postgres version. Used by UI + tests."""
    try:
        with engine.connect() as conn:
            version = conn.execute(text("SELECT version()")).scalar_one()
            ping = conn.execute(text("SELECT 1")).scalar_one()
        return {"ok": ping == 1, "version": version, "url": _redact(settings.database_url)}
    except Exception as exc:  # connection refused, auth, missing db...
        log.warning("Database health check failed: %s", exc)
        return {"ok": False, "error": str(exc), "url": _redact(settings.database_url)}


def _redact(url: str) -> str:
    if "@" in url and "://" in url:
        scheme, rest = url.split("://", 1)
        creds, _, host = rest.partition("@")
        if ":" in creds:
            creds = creds.split(":", 1)[0] + ":***"
        return f"{scheme}://{creds}@{host}"
    return url
