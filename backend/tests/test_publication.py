"""Race real writer sessions against a disposable database, never the configured app DB."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, local

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import SubgraphDictionary, VerifiedRun
from backend.routes.game import submit_solution
from backend.run_record import begin_write
from backend.schemas import SolutionCreate
from backend.services.identity import Actor
from backend.services.subgraph_service import checked_shape, store_shapes
from core_engine.hashing import generate_canonical_hash
from core_engine.submission import verify_submission

KEY = generate_canonical_hash([{"x": x, "y": 0} for x in range(3)])
MOVES = {2: [{"t": "c", "v": [[1, 0]]}], 3: [{"t": "c", "v": [[x, 0]]} for x in (0, 1)]}
ACTOR = Actor("player:fixture", "player", "Player")


def publish(engine, rank, actor=ACTOR):
    with Session(engine, autoflush=False) as db:
        return submit_solution(
            SolutionCreate(m=3, n=1, achieved_rank=rank, cut_sequence=MOVES[rank]), actor, db
        )


@pytest.mark.parametrize("separate", [True, False])
def test_simultaneous_first_writes_and_retries(database, separate):
    start = Barrier(6)

    def race(i):
        actor = Actor(f"player:{i}", "player", f"Player{i}") if separate else ACTOR
        start.wait(timeout=15)
        return publish(database, 2 + i % 2, actor).run_id

    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = list(pool.map(race, range(6)))
    with Session(database) as db:
        runs = db.scalars(select(VerifiedRun)).all()
        assert len(runs) == (6 if separate else 1)
        assert len(set(ids)) == 6 if separate else len(set(ids)) <= 2
        assert sorted(r.rank for r in runs) == ([2, 2, 2, 3, 3, 3] if separate else [2])
        row = db.get_one(SubgraphDictionary, KEY)
        assert row.best_rank == 2 and row.is_optimal
        assert checked_shape(KEY, row.shape_str, row.best_rank, row.best_cut_sequence)
        for run in runs:
            verify_submission(run.m, run.n, run.cut_sequence, claimed_score=run.rank)


def test_concurrent_first_shape_discoveries_need_no_retry(database, monkeypatch):
    """Competing valid proofs reconcile inside the caller's original transaction."""
    start = Barrier(6)
    if database.dialect.name == "postgresql":
        from backend.services import subgraph_service

        validation = Barrier(6)
        thread = local()

        def synchronized_check(*args):
            if not getattr(thread, "ready", False):
                thread.ready = True
                validation.wait(timeout=15)
            return checked_shape(*args)

        # Force every writer to reach its first proof check before any can insert.
        # The old select-then-insert path had already read the same missing rows.
        monkeypatch.setattr(subgraph_service, "checked_shape", synchronized_check)

    def discover(i):
        rank = 2 + i % 2
        result = verify_submission(3, 1, MOVES[rank], claimed_score=rank)
        with Session(database) as db, db.begin():
            start.wait(timeout=15)
            begin_write(db)
            store_shapes(db, result.discoveries, f"Player{i}")

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(discover, range(6)))
    with Session(database) as db:
        row = db.get_one(SubgraphDictionary, KEY)
        assert row.best_rank == 2 and row.is_optimal
        assert row.discovered_by in {"Player0", "Player2", "Player4"}
        assert sorted(db.scalars(select(SubgraphDictionary.best_rank))) == [2, 2]
        assert checked_shape(KEY, row.shape_str, row.best_rank, row.best_cut_sequence)


def test_unproven_lower_number_is_replaced_by_a_checked_witness(database):
    with Session(database) as db, db.begin():
        db.add(
            SubgraphDictionary(
                hash=KEY,
                shape_str="0,0|0,1|0,2",
                best_rank=1,
                best_cut_sequence=[],
                discovered_by="original",
                is_optimal=True,
            )
        )
    publish(database, 3)
    publish(database, 2)
    publish(database, 3)
    with Session(database) as db:
        row = db.get_one(SubgraphDictionary, KEY)
        assert row.best_rank == 2 and row.discovered_by == ACTOR.alias
        assert checked_shape(KEY, row.shape_str, row.best_rank, row.best_cut_sequence)
        assert db.scalars(select(VerifiedRun)).one().rank == 2


def test_larger_discoveries_need_replayable_evidence(database):
    with Session(database) as db, pytest.raises(ValueError):
        store_shapes(db, {KEY: {"rank": 5, "shape_str": "0,0|0,1|0,2", "sequence": []}}, "name")
    with Session(database) as db:
        assert db.scalar(select(SubgraphDictionary)) is None


@pytest.mark.parametrize("operation", ["edit", "delete"])
def test_cannot_rewrite_evidence_through_orm(database, operation):
    publish(database, 2)
    with Session(database) as db, pytest.raises(ValueError, match="verified publication"):
        evidence = db.scalars(select(VerifiedRun)).one()
        if operation == "delete":
            db.delete(evidence)
        else:
            evidence.rank = 1
        db.commit()
    with Session(database) as db:
        assert db.scalars(select(VerifiedRun)).one().rank == 2


def test_replacement_expires_old_id_and_preserves_a_discovery(database):
    old = publish(database, 3)
    new = publish(database, 2)
    assert old.run_id != new.run_id
    assert publish(database, 3).run_id == new.run_id
    with Session(database) as db:
        assert db.get(VerifiedRun, old.run_id) is None
        assert db.scalars(select(VerifiedRun)).one().rank == 2
        assert sorted(db.scalars(select(SubgraphDictionary.best_rank))) == [2, 2]


def test_different_equal_replay_keeps_the_first_best(database):
    first = publish(database, 3)
    with Session(database) as db:
        other = submit_solution(
            SolutionCreate(
                m=1, n=3, achieved_rank=3, cut_sequence=[{"t": "c", "v": [[0, y]]} for y in (2, 1)]
            ),
            ACTOR,
            db,
        )
        assert not other.updated
        assert first.run_id == other.run_id == other.solution.id
        assert other.solution.cut_sequence == first.solution.cut_sequence
        assert db.scalars(select(VerifiedRun)).one().cut_sequence == first.solution.cut_sequence


def test_concurrent_first_visit_reuses_one_player(database):
    from backend.routes.auth import player_for_name

    start = Barrier(4)

    def visit(i):
        with Session(database) as db, db.begin():
            start.wait(timeout=10)
            player = player_for_name(db, "Blue Fox" if i % 2 else "blue  fox")
            return player.id, player.alias

    with ThreadPoolExecutor(max_workers=4) as pool:
        identities = set(pool.map(visit, range(4)))
    assert len(identities) == 1


def test_verified_record_outcomes(database):
    """Report the actual attempted rank, not the retained personal best."""
    actors = [Actor(f"player:{i}", "player", f"Player{i}") for i in range(3)]
    moves = {
        3: [2, 0, 3],
        4: [0, 2, 3],
        5: [0, 1, 2, 3],
    }
    for i, rank, outcome, updated in (
        (0, 5, "first_solution", True),
        (0, 4, "own_record_improved", True),
        (1, 3, "grid_record", True),
        (2, 5, "personal_best", True),
        (2, 4, "personal_best", True),
        (2, 4, "personal_best_tied", False),
        (2, 5, "personal_best_kept", False),
        (2, 3, "grid_record_tied", True),
        (2, 3, "own_record_tied", False),
    ):
        with Session(database) as db:
            response = submit_solution(
                SolutionCreate(
                    m=5,
                    n=1,
                    achieved_rank=rank,
                    cut_sequence=[{"t": "c", "v": [[x, 0]]} for x in moves[rank]],
                ),
                actors[i],
                db,
            )
        assert (response.outcome, response.updated) == (outcome, updated)


@pytest.mark.parametrize("singleton", [False, True])
def test_concurrent_first_records_report_one_first_solution(database, singleton):
    start = Barrier(6)

    def race(i):
        actor = Actor(f"player:{i}", "player", f"Player{i}")
        start.wait(timeout=15)
        if not singleton:
            return publish(database, 2, actor).outcome
        with Session(database) as db:
            return submit_solution(
                SolutionCreate(m=1, n=1, achieved_rank=1, cut_sequence=[]), actor, db
            ).outcome

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(race, range(6)))
    assert sorted(outcomes) == ["first_solution"] + ["grid_record_tied"] * 5
