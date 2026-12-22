"""Both writers must use evidence, regardless of seed coverage or insertion order."""

from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from alphawolf.db import tablebase
from backend.models import Base, SubgraphDictionary
from backend.services.subgraph_service import update_subgraph_dictionary
from core_engine.hashing import generate_canonical_hash

SEED = Path(__file__).parents[1] / "backend/scripts/seed.sql"
PATH_KEY = generate_canonical_hash([{"x": i, "y": 0} for i in range(3)])
MOVES = {
    2: [{"t": "c", "v": [[1, 0]]}],
    3: [{"t": "c", "v": [[i, 0]]} for i in (0, 1)],
}


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "tablebase.db"
    monkeypatch.setenv("HOWL_TABLEBASE", str(path))
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        tablebase.reset_cache()
        engine.dispose()


def submit(engine, writer, rank, name):
    if writer == "alphawolf":
        assert tablebase.validate_and_upsert_solution(3, 1, rank, MOVES[rank], name)
    else:
        with Session(engine) as db:
            assert update_subgraph_dictionary(db, 3, 1, MOVES[rank], name) == rank
            db.commit()


@pytest.mark.parametrize("writer", ["api", "alphawolf"])
@pytest.mark.parametrize("initial", ["empty", "partial", "seeded"])
@pytest.mark.parametrize("order", [(3, 2), (2, 3)])
def test_three_cell_path(database, writer, initial, order):
    if initial != "empty":
        with closing(database.raw_connection()) as conn:
            sql = SEED.read_text().replace("::json", "")
            conn.driver_connection.executescript(f"BEGIN;\n{sql}\nCOMMIT;")
        if initial == "partial":
            with Session(database) as db:
                db.query(SubgraphDictionary).filter_by(hash=PATH_KEY).delete()
                db.commit()

    best = 2 if initial == "seeded" else 4
    credit = "computer"
    for rank in order:
        name = f"player-{rank}"
        submit(database, writer, rank, name)
        if rank < best:
            best, credit = rank, name
        with Session(database) as db:
            row = db.get(SubgraphDictionary, PATH_KEY)
            assert row and row.best_rank == best
            assert row.is_optimal == (best == 2)
            assert row.discovered_by == credit
        assert tablebase.query_tablebase([PATH_KEY])[PATH_KEY] == {
            "best_rank": best,
            "is_optimal": best == 2,
        }


@pytest.mark.parametrize("writer", ["api", "alphawolf"])
def test_tie_restores_missing_evidence_and_preserves_credit(database, writer):
    with Session(database) as db:
        db.add(SubgraphDictionary(hash=PATH_KEY, best_rank=2, discovered_by="original"))
        db.commit()
    assert tablebase.query_tablebase([PATH_KEY]) == {}
    submit(database, writer, 2, "later")
    with Session(database) as db:
        row = db.get(SubgraphDictionary, PATH_KEY)
        assert row and row.is_optimal and row.best_cut_sequence
        assert row.discovered_by == "original"


@pytest.mark.parametrize("writer", ["api", "alphawolf"])
def test_improvement_does_not_inherit_a_stale_flag(database, writer):
    with Session(database) as db:
        db.add(SubgraphDictionary(hash=PATH_KEY, best_rank=4, is_optimal=True))
        db.commit()
    submit(database, writer, 3, "new")
    with Session(database) as db:
        row = db.get(SubgraphDictionary, PATH_KEY)
        assert row and row.best_rank == 3 and not row.is_optimal


@pytest.mark.parametrize("writer", ["api", "alphawolf"])
def test_rank_four_requires_an_actual_construction(database, writer):
    moves = [{"t": "c", "v": [[x, 0]]} for x in (3, 1, 5, 6)]
    if writer == "alphawolf":
        assert tablebase.validate_and_upsert_solution(8, 1, 4, moves)
    else:
        with Session(database) as db:
            assert update_subgraph_dictionary(db, 8, 1, moves, "player") == 4
            db.commit()
    key = generate_canonical_hash([{"x": i, "y": 0} for i in range(8)])
    with Session(database) as db:
        row = db.get(SubgraphDictionary, key)
        assert row and row.best_rank == 4 and row.is_optimal
    assert tablebase.query_tablebase([key])[key]["is_optimal"]


@pytest.mark.parametrize("writer", ["api", "alphawolf"])
def test_tied_witness_keeps_recoverable_original_history(database, writer):
    original = [
        {"t": "c", "v": [[6, 2]]},
        {"t": "v", "v": [[5, 2]], "r": 1},
        {"t": "v", "v": [[7, 2]], "r": 1},
    ]
    with Session(database) as db:
        db.add(
            SubgraphDictionary(
                hash=PATH_KEY,
                shape_str="0,0|0,1|0,2",
                best_rank=2,
                best_cut_sequence=original,
                discovered_by="original",
            )
        )
        db.commit()
    assert tablebase.query_tablebase([PATH_KEY])[PATH_KEY]["is_optimal"]
    submit(database, writer, 2, "later")
    with Session(database) as db:
        row = db.get(SubgraphDictionary, PATH_KEY)
        assert row and row.is_optimal
        assert row.discovered_by == "original" and row.best_cut_sequence == original


def test_api_and_offline_writer_contend_for_the_same_discoveries(database):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from backend.models import ShapeRevision
    from backend.tests.test_publication import publish

    start = Barrier(4)

    def race(i):
        start.wait(timeout=10)
        rank = 2 + i // 2
        if i % 2:
            tablebase.upsert_grid_solution(3, 1, rank, MOVES[rank])
        else:
            publish(database, rank)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(race, range(4)))
    with Session(database) as db:
        assert db.get_one(SubgraphDictionary, PATH_KEY).best_rank == 2
        revisions = db.query(ShapeRevision).filter_by(shape_hash=PATH_KEY, status="verified").all()
        assert sorted(r.rank for r in revisions) == [2, 2, 3, 3]
    assert tablebase.query_tablebase([PATH_KEY])[PATH_KEY]["best_rank"] == 2
