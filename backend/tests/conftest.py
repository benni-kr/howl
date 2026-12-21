"""Use the real API lifecycle against a fresh per-test SQLite file."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import main
from backend.database import get_db


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'api.db'}", connect_args={"check_same_thread": False}
    )
    sessions = sessionmaker(bind=engine, autoflush=False)

    def test_db():
        with sessions() as session:
            yield session

    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main.app, "middleware_stack", None)
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "")
    monkeypatch.setenv("AUTH_SECRET", "test-admin-session-password")
    monkeypatch.setenv("EVALUATOR_SECRET", "test-evaluator-session-password")
    monkeypatch.setitem(main.app.dependency_overrides, get_db, test_db)
    try:
        with TestClient(main.app) as test_client:
            yield test_client
    finally:
        engine.dispose()


@pytest.fixture
def player(client):
    issued = client.post(
        "/api/auth/register", json={"username": "HumanHero", "password": "testing player account"}
    )
    assert issued.status_code == 200
    client.headers["Authorization"] = "Bearer " + issued.json()["token"]
    return client
