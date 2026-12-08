from __future__ import annotations

import logging
from collections.abc import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


def _make_engine(database_url: str):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    eng = create_engine(database_url, connect_args=connect_args, future=True)
    if database_url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return eng


logger = logging.getLogger(__name__)
engine = _make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_sqlite_columns() -> None:
    if not settings.database_url.startswith("sqlite"):
        return
    migrations = [
        ("agent_definitions", "preferred_provider", "VARCHAR(40) NOT NULL DEFAULT ''"),
        ("agent_definitions", "preferred_model", "VARCHAR(120) NOT NULL DEFAULT ''"),
        ("ceo_runs", "execution_mode", "VARCHAR(32) NOT NULL DEFAULT 'local_fallback'"),
        ("ceo_runs", "fallback_available", "BOOLEAN NOT NULL DEFAULT 1"),
        ("provider_configs", "region", "VARCHAR(40) NOT NULL DEFAULT ''"),
        ("workspaces", "execution_settings_json", "JSON NOT NULL DEFAULT '{}'"),
    ]
    with engine.begin() as conn:
        for table, col, ddl in migrations:
            rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
            existing = {r[1] for r in rows}
            if existing and col not in existing:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))
    # Task codes are unique per workspace. Older databases may already hold duplicates; leave those alone.
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_tasks_workspace_code ON tasks (workspace_id, code)"))
    except IntegrityError:
        logger.warning("tasks has duplicate (workspace_id, code) rows; unique task-code index not created.")


def init_db() -> None:
    from app.db import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _ensure_sqlite_columns()
