"""The launch importer must fail closed on unknown identities, damage or existing schemas."""

import os
from datetime import datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, select, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session
from sqlalchemy.schema import DropSchema

from backend import storage
from backend.models import Base, Issue, Player, VerifiedRun
from backend.routes.auth import player_for_name
from backend.run_record import publish_run, record_fields
from core_engine.submission import verify_submission
from tools.snapshot import digest
from tools.stage_scores import check_attribution, check_issues, stage


def report(**fields):
    return Issue(
        type="Feature Request",
        description="A synthetic request",
        status="open",
        created_by="010101",
        created_at=datetime(2026, 6, 1),
        **fields,
    )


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
            db.add(report(id=8))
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


def test_staging_accepts_only_reviewed_unresolved_issues(snapshot):
    _, engine = snapshot
    with Session(engine) as db, db.begin():
        assert check_issues(db) == 1
        issue = db.get_one(Issue, 8)
        issue.status = "closed"
        with pytest.raises(ValueError, match="unresolved"):
            check_issues(db)
        issue.status = "open"
        issue.influenced_runs = "old run 7"
        with pytest.raises(ValueError, match="legacy replay references"):
            check_issues(db)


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
        with source.begin() as conn:
            conn.execute(update(Issue).values(status="closed"))
        with pytest.raises(ValueError, match="unresolved"):
            stage(path, digest(path), pg)
        assert not inspect(pg).has_schema(schema)
        with source.begin() as conn:
            conn.execute(update(Issue).values(status="open"))
        assert stage(path, digest(path), pg) == dict(players=1, runs=1, shape_bests=0, issues=1)
        storage.prepare_application(pg)
        with pytest.raises(ProgrammingError):
            stage(path, digest(path), pg)
        with Session(pg) as db, db.begin():
            saved = db.scalars(select(Issue)).one()
            assert saved.id == 1 and saved.created_at == datetime(2026, 6, 1)
            assert saved.description == "A synthetic request"
            assert saved.created_by == "010101" and saved.status == "open"
            new_report = report()
            db.add(new_report)
            db.flush()
            assert new_report.id > saved.id
            assert not add_score(db).updated
            player = player_for_name(db, "Blue Fox")
            result = verify_submission(1, 1, [], claimed_score=1)
            publication = publish_run(
                db, result, record_fields(result, player.id, "player", player.alias), player.alias
            )
            assert publication.run.id > 1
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
