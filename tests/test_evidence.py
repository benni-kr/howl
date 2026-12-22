"""Reject unsupported records even when the displayed winning rank is correct."""

import sqlite3
from contextlib import closing

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.models import Base
from backend.run_record import publish_run, record_fields
from core_engine.submission import verify_submission
from tools.snapshot import digest
from tools.verify_evidence import verify_file


@pytest.fixture
def candidate(tmp_path):
    path = tmp_path / "candidate.db"
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    try:
        for xs in ([0, 1], [1]):
            cuts = [{"t": "c", "v": [[x, 0]]} for x in xs]
            run = verify_submission(3, 1, cuts, claimed_score=1 + len(xs))
            with Session(engine) as db, db.begin():
                publish_run(db, run, record_fields(run, "id", "player", "Name"), "Name")
    finally:
        engine.dispose()
    return path


def test_verified_best_retains_previous_proof_without_archive(candidate):
    before = digest(candidate)
    report = verify_file(candidate)
    assert report["runs"] == 2
    assert report["shape_revisions"] == 3 and report["shape_bests"] == 2
    assert report["sha256"] == digest(candidate) == before


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE verified_runs SET rank=1 WHERE rank=3",
        "UPDATE verified_runs SET fingerprint='other' WHERE rank=3",
        "UPDATE verified_runs SET rules='old' WHERE rank=3",
        "UPDATE verified_runs SET parent_id=id",
        "UPDATE grid_solutions SET rank=3",
        "UPDATE grid_solutions SET cut_sequence='[]'",
        "DELETE FROM grid_solutions",
        "UPDATE shape_revisions SET status='archived' WHERE rank=3",
        "UPDATE shape_revisions SET source='run:missing' WHERE rank=3",
        "UPDATE shape_revisions SET id='other' WHERE rank=3",
        "UPDATE subgraph_dictionary SET is_optimal=0",
        "UPDATE subgraph_dictionary SET best_cut_sequence='[]'",
        "DELETE FROM subgraph_dictionary",
    ],
)
def test_gate_rejects_mutated_copies(candidate, change):
    with closing(sqlite3.connect(candidate)) as db, db:
        assert db.execute(change).rowcount > 0
    before = digest(candidate)
    with pytest.raises(ValueError):
        verify_file(candidate)
    assert digest(candidate) == before


def test_persisted_profile_is_stable_and_uses_the_reviewed_bound_catalog():
    from core_engine.grid_bounds import BOUNDS_VERSION
    from core_engine.profile import PROFILES, RULES

    assert PROFILES["howl-1"] == (1, 2, 1, 1)
    assert PROFILES[RULES].bounds == BOUNDS_VERSION
