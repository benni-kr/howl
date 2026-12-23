import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from backend import main
from backend.database import get_db
from backend.models import Base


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


@pytest.fixture
def database(tmp_path):
    url = os.getenv("HOWL_TEST_POSTGRES")
    if not url:
        engine = create_engine(f"sqlite:///{tmp_path / 'publication.db'}")
        try:
            Base.metadata.create_all(engine)
            yield engine
        finally:
            engine.dispose()
        return
    # The CI job provisions an empty test server. Isolate each case in a fresh schema.
    schema = "howl_test_" + uuid4().hex
    engine = create_engine(url, execution_options={"schema_translate_map": {None: schema}})
    assert engine.dialect.name == "postgresql"
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        Base.metadata.create_all(engine)
        yield engine
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()
