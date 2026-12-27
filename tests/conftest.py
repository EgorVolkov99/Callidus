from __future__ import annotations

import pytest
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session

from app.core.config import settings
from app.db.base import Base
import app.db.models  # noqa: F401 — регистрирует все ORM-таблицы


@pytest.fixture()
def tmp_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Перенаправляет STORAGE_DIR в изолированный временный каталог на время теста."""
    monkeypatch.setattr(settings, "BASE_DIR", tmp_path)
    settings.ensure_directories()
    return tmp_path / "storage"


@pytest.fixture()
def db_session(tmp_path: Path) -> Session:
    """Чистая SQLite БД (WAL + foreign_keys) для каждого теста."""
    db_file = tmp_path / "test_callidus.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(conn, _rec):
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionTesting = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = SessionTesting()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
