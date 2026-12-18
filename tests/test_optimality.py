"""MATH-01 in docs/BACKLOG.md. Both writers should respect a better known witness."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from alphawolf.db import tablebase
from backend.models import Base, SubgraphDictionary
from backend.services.subgraph_service import update_subgraph_dictionary
from core_engine.hashing import generate_canonical_hash
from core_engine.replay_engine import replay_and_extract_subgraphs


@pytest.mark.parametrize("writer", ["api", "alphawolf"])
def test_worse_three_cell_path_is_not_optimal(writer, tmp_path, monkeypatch):
    center = [{"t": "c", "v": [[1, 0]]}]
    from_end = [{"t": "c", "v": [[i, 0]]} for i in [0, 1]]
    assert replay_and_extract_subgraphs(3, 1, center)[1] == 2
    assert replay_and_extract_subgraphs(3, 1, from_end)[1] == 3
    key = generate_canonical_hash([{"x": i, "y": 0} for i in range(3)])

    path = tmp_path / "empty.db"
    monkeypatch.setenv("HOWL_TABLEBASE", str(path))
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    try:
        if writer == "alphawolf":
            assert tablebase.validate_and_upsert_solution(3, 1, 3, from_end)
        else:
            with Session(engine) as db:
                assert update_subgraph_dictionary(db, 3, 1, from_end, "fixture") == 3
                db.commit()

        with Session(engine) as db:
            row = db.get(SubgraphDictionary, key)
            assert row is not None
            # Only the observed defect is expected. Other failures must still fail CI.
            if writer == "alphawolf" and row.best_rank == 3 and row.is_optimal:
                pytest.xfail("MATH-01: AlphaWolf certifies rank 3 despite the rank-2 witness")
            assert row.best_rank == 2 or (row.best_rank == 3 and not row.is_optimal)
    finally:
        tablebase.reset_cache()
        engine.dispose()
