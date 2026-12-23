"""Audit and cleanup preserve unresolved records and work only on isolated fixtures."""

import json
import sqlite3
from contextlib import closing

import pytest
from sqlalchemy import create_engine

from backend.models import Base
from backend.scripts.legacy import LegacyBase
from backend.scripts.sanitize_db import audit
from backend.scripts.sanitize_ghost_ops import sanitize_database
from core_engine.hashing import generate_canonical_data
from core_engine.history import Outcome, classify, historical_grid, historical_shape
from tools.snapshot import digest, read_only

MIDDLE = {"t": "c", "v": [[1, 0]]}
MARKER = {"t": "v", "v": [[2, 0]], "r": 1}


@pytest.mark.parametrize(
    ("moves", "expected"),
    [
        ([], Outcome.INCOMPLETE),
        ([MIDDLE], Outcome.VERIFIED),
        ([MIDDLE, MARKER], Outcome.VERIFIED),
        ([MIDDLE, {**MARKER, "r": 2}], Outcome.INVALID),
        ([{"t": "c", "v": [[0, 0]]}, {"t": "i", "v": [[1, 0], [2, 0]]}], Outcome.UNVERIFIABLE),
        ([{"type": "unknown"}], Outcome.UNVERIFIABLE),
    ],
)
def test_outcomes(moves, expected):
    assert classify(historical_grid, 3, 1, 2, moves) == expected


def test_reframing_requires_exact_coverage():
    data = generate_canonical_data([{"x": 0, "y": i} for i in range(5)])
    actions = [{"t": "c", "v": [[x, 4]]} for x in range(3, 8)]
    args = (data["hash"], data["shape_str"], 5)
    assert classify(historical_shape, *args, actions) == Outcome.VERIFIED
    assert classify(historical_shape, *args, actions[:-1]) == Outcome.UNVERIFIABLE


def test_audit_and_cleanup_are_independent_of_the_default_database(tmp_path):
    path = tmp_path / "history.db"
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    LegacyBase.metadata.create_all(engine)
    engine.dispose()
    valid = [MIDDLE, MARKER]
    bad = [MIDDLE, {**MARKER, "r": 2}]
    with closing(sqlite3.connect(path)) as db, db:
        for i, moves in enumerate([valid, bad]):
            db.execute(
                "INSERT INTO grid_solutions (m,n,rank,solver_name,cut_sequence) VALUES (3,1,2,?,?)",
                (str(i), json.dumps(moves)),
            )
    before = digest(path)
    assert audit(path) == {"grids": {"verified": 1, "invalid": 1}, "shapes": {}}
    sanitize_database(str(path))
    assert digest(path) == before
    sanitize_database(str(path), execute=True)
    with closing(read_only(path)) as db:
        assert [
            json.loads(row[0])
            for row in db.execute("SELECT cut_sequence FROM grid_solutions ORDER BY id")
        ] == [[MIDDLE], bad]
    with closing(read_only(tmp_path / "history.db.bak")) as db:
        assert [
            json.loads(row[0])
            for row in db.execute("SELECT cut_sequence FROM grid_solutions ORDER BY id")
        ] == [valid, bad]
    with pytest.raises(FileExistsError):
        sanitize_database(str(path), execute=True)
