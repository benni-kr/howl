"""Run against per-test SQLite files and the isolated PostgreSQL CI service."""

import sqlite3
from contextlib import closing

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import Base, SubgraphDictionary, VerifiedRun
from backend.run_record import publish_run, record_fields
from core_engine.submission import verify_submission
from tools.tablebase import transfer, worker_engine


def submit(engine, rank, actor_id="ai:alphawolf"):
    cuts = [{"t": "c", "v": [[x, 0]]} for x in ([1] if rank == 2 else [0, 1])]
    result = verify_submission(3, 1, cuts, claimed_score=rank)
    role = "evaluator" if actor_id.startswith("ai:") else "player"
    with Session(engine) as db, db.begin():
        publish_run(db, result, record_fields(result, actor_id, role, "Test"), "Test")


def test_offline_improvement_and_human_isolation(database, tmp_path):
    path = tmp_path / "wolf.db"
    submit(database, 3)
    submit(database, 2, "player:friend")
    plan = transfer(database, path, publishing=False, apply=False)
    assert plan == dict(grids=1, shapes=2) and not path.exists()
    assert transfer(database, path, publishing=False, apply=True) == plan
    with closing(sqlite3.connect(path)) as local:
        assert {
            n
            for (n,) in local.execute(
                "select name from sqlite_master where type='table' and name not like 'sqlite_%'"
            )
        } == {"verified_runs", "subgraph_dictionary"}
        assert local.execute("select actor_id,rank from verified_runs").fetchall() == [
            ("ai:alphawolf", 3)
        ]
    worker = worker_engine(path, initialize=False)
    try:
        submit(worker, 2)
    finally:
        worker.dispose()
    assert transfer(database, path, publishing=False, apply=True) == dict(grids=0, shapes=0)
    assert transfer(database, path, publishing=True, apply=False) == dict(grids=1, shapes=0)
    with Session(database) as db:
        assert db.query(VerifiedRun).filter_by(actor_id="ai:alphawolf").one().rank == 3
    assert transfer(database, path, publishing=True, apply=True) == dict(grids=1, shapes=0)
    assert transfer(database, path, publishing=True, apply=True) == dict(grids=0, shapes=0)
    with Session(database) as db:
        assert sorted(db.scalars(select(VerifiedRun.rank))) == [2, 2]


@pytest.mark.parametrize(
    "damage",
    [
        "update verified_runs set role='player'",
        "update verified_runs set actor_id='player:friend'",
        "update verified_runs set fingerprint='bad'",
        "update verified_runs set rank=1",
        "update subgraph_dictionary set best_rank=1",
    ],
)
def test_bad_proof_or_wrong_identity_rolls_back(database, tmp_path, damage):
    path = tmp_path / "bad.db"
    worker = worker_engine(path, initialize=True)
    try:
        submit(worker, 2)
    finally:
        worker.dispose()
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(damage)
    with pytest.raises(ValueError):
        transfer(database, path, publishing=True, apply=True)
    with Session(database) as db:
        assert db.scalar(select(VerifiedRun)) is None
        assert db.scalar(select(SubgraphDictionary)) is None


def test_application_file_cannot_be_a_worker(database, tmp_path):
    path = tmp_path / "app.db"
    worker = worker_engine(path, initialize=True)
    Base.metadata.create_all(worker)
    worker.dispose()
    with pytest.raises(ValueError, match="dedicated"):
        transfer(database, path, publishing=True, apply=True)
