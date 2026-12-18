"""Isolate self-play, SQLite connections, caches and training outputs per test."""

import pytest
from sqlalchemy import create_engine

from alphawolf.db import tablebase
from backend.models import Base


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    path = tmp_path / "tablebase.db"
    monkeypatch.setenv("HOWL_TABLEBASE", str(path))
    monkeypatch.setenv("HOWL_RUN_DIR", str(tmp_path))
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    engine.dispose()
    tablebase.reset_cache()
    try:
        yield str(path)
    finally:
        tablebase.reset_cache()
