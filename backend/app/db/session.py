"""SQLAlchemy engine and session management.

Database connection failures are raised explicitly; there is NO silent fallback
from PostgreSQL (or a configured DATABASE_URL) to SQLite.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from ..config import get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_configured_url: str | None = None


def _is_sqlite_url(url: str) -> bool:
    return url.lower().startswith("sqlite")


def _is_sqlite_memory_url(url: str) -> bool:
    lowered = url.lower()
    return lowered == "sqlite://" or ":memory:" in lowered or "mode=memory" in lowered


def _ensure_sqlite_parent_dir(url: str) -> None:
    if _is_sqlite_memory_url(url):
        return
    if url.startswith("sqlite:///"):
        raw_path = url[len("sqlite:///") :].split("?", 1)[0]
        if raw_path:
            Path(raw_path).expanduser().parent.mkdir(parents=True, exist_ok=True)


def _attach_sqlite_pragmas(engine: Engine, is_memory: bool) -> None:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            if not is_memory:
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA busy_timeout=5000")
        finally:
            cursor.close()


def _build_engine(database_url: str) -> Engine:
    if _is_sqlite_url(database_url):
        _ensure_sqlite_parent_dir(database_url)
        engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            future=True,
        )
        _attach_sqlite_pragmas(engine, is_memory=_is_sqlite_memory_url(database_url))
        return engine

    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        future=True,
    )


def get_engine() -> Engine:
    global _engine, _session_factory, _configured_url
    settings = get_settings()
    if _engine is None or _configured_url != settings.database_url:
        if _engine is not None:
            _engine.dispose()
        _engine = _build_engine(settings.database_url)
        _session_factory = sessionmaker(
            bind=_engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )
        _configured_url = settings.database_url
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    get_engine()
    assert _session_factory is not None
    return _session_factory


def SessionLocal() -> Session:
    """Create a new database session bound to the currently configured engine."""
    return get_session_factory()()


def configure_engine(database_url: str) -> Engine:
    """Explicitly configure the module engine (intended for tests or CLI scripts)."""
    global _engine, _session_factory, _configured_url
    if _engine is not None:
        _engine.dispose()
    _engine = _build_engine(database_url)
    _session_factory = sessionmaker(
        bind=_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )
    _configured_url = database_url
    return _engine


def dispose_engine() -> None:
    global _engine, _session_factory, _configured_url
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
    _configured_url = None


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
