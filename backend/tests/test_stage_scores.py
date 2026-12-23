"""The launch importer must fail closed on unknown identities, damage or existing schemas."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, select, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session
from sqlalchemy.schema import DropSchema

from backend import storage
from backend.models import Base, Player, VerifiedRun
from backend.routes.auth import player_for_name
from backend.run_record import publish_run, record_fields
from core_engine.submission import verify_submission
from tools.snapshot import digest
from tools.stage_scores import check_attribution, stage


def add_score(db):
    result = verify_submission(1, 1, [], claimed_score=1)
    player = player_for_name(db, "010101")
    return publish_run(
        db, result, record_fields(result, player.id, "player", player.alias), player.alias
    )


@pytest.fixture
def snapshot(tmp_path):
    path = tmp_path / "launch.db"
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db, db.begin():
            add_score(db)
        yield path, engine
    finally:
        engine.dispose()


def test_staging_rejects_misleading_replay_label(snapshot):
    _, engine = snapshot
    with Session(engine) as db, db.begin():
        db.execute(update(VerifiedRun).values(assisted=True))
        with pytest.raises(ValueError, match="shortcut label"):
            check_attribution(db)


def test_reject_account_mismatch_and_non_postgres_target(snapshot):
    path, engine = snapshot
    with Session(engine) as db, db.begin():
        assert check_attribution(db) == 1
        db.execute(update(Player).values(alias="god", login="god"))
        with pytest.raises(ValueError):
            check_attribution(db)
    with pytest.raises(ValueError, match="PostgreSQL"):
        stage(path, digest(path), engine)


@pytest.mark.skipif(not os.getenv("HOWL_TEST_POSTGRES"), reason="PostgreSQL CI service only")
def test_stage_postgres(snapshot, monkeypatch):
    path, source = snapshot
    schema = "howl_stage_" + uuid4().hex
    monkeypatch.setattr(storage, "APP_SCHEMA", schema)
    pg = storage.application_engine(os.environ["HOWL_TEST_POSTGRES"])
    try:
        original = digest(path)
        for mapping in ({None: "public"}, {None: schema, "extra": "public"}):
            unsafe = pg.execution_options(schema_translate_map=mapping)
            with pytest.raises(ValueError, match="isolated PostgreSQL"):
                stage(path, original, unsafe)
        with source.begin() as conn:
            conn.execute(update(VerifiedRun).values(rank=2))
        with pytest.raises(ValueError, match="reviewed snapshot"):
            stage(path, original, pg)
        with pytest.raises(ValueError):
            stage(path, digest(path), pg)
        assert not inspect(pg).has_schema(schema)
        with source.begin() as conn:
            conn.execute(update(VerifiedRun).values(rank=1))
        assert stage(path, digest(path), pg) == dict(players=1, runs=1, shape_bests=0)
        storage.prepare_application(pg)
        with pytest.raises(ProgrammingError):
            stage(path, digest(path), pg)
        with Session(pg) as db, db.begin():
            assert not add_score(db)[1]
            player = player_for_name(db, "Blue Fox")
            result = verify_submission(1, 1, [], claimed_score=1)
            run, _ = publish_run(
                db, result, record_fields(result, player.id, "player", player.alias), player.alias
            )
            assert run.id > 1
            assert db.scalars(select(VerifiedRun)).all()
    finally:
        with pg.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True, if_exists=True))
        pg.dispose()


def test_api_bootstraps_empty_sqlite_and_rejects_mixed_storage(tmp_path):
    api = storage.application_engine(f"sqlite:///{tmp_path / 'api.db'}")
    try:
        storage.prepare_application(api)
        storage.prepare_application(api)
        with api.begin() as conn:
            conn.exec_driver_sql("CREATE TABLE grid_solutions (id INTEGER)")
        with pytest.raises(RuntimeError, match="fresh API"):
            storage.prepare_application(api)
    finally:
        api.dispose()
