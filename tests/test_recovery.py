"""Reconstruction can demonstrate a score but cannot change a historical attempt."""

import copy
import json
import sqlite3
from contextlib import closing

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.models import Base
from backend.scripts.legacy import LegacyBase
from core_engine.cut_verifier import InvalidReplay, MissingEvidence
from core_engine.hashing import generate_canonical_data
from core_engine.recovery import Witness, recover_grid, recover_shape
from core_engine.submission import verify_submission
from tools.rehearse_history import recheck, rehearse
from tools.snapshot import backup, digest, read_only, restore


def coords(*xs):
    return [[x, 0] for x in xs]


def cut(*xs):
    return {"t": "c", "v": coords(*xs)}


def path_data(n):
    return generate_canonical_data([{"x": x, "y": 0} for x in range(n)])


def test_same_rank_and_geometry_required_even_when_root_score_is_unchanged():
    data = path_data(3)
    key, text = data["hash"], data["shape_str"]
    source = Witness("shape:" + key, [{"t": "c", "v": [[0, 1]]}])
    moves = [cut(3), {"t": "v", "v": coords(0, 1, 2), "r": 2}, cut(4), cut(5)]
    original = copy.deepcopy(moves)
    deps = []
    cuts = recover_grid(7, 1, 4, moves, {(key, text, 2): source}, deps)
    assert deps[0]["source"] == "shape:" + key
    assert moves == original
    assert verify_submission(7, 1, cuts, claimed_score=4).score == 4
    with pytest.raises(MissingEvidence):
        verify_submission(7, 1, moves, claimed_score=4)
    for wrong in (True, 1, 3):
        changed = copy.deepcopy(moves)
        changed[1]["r"] = wrong
        with pytest.raises(ValueError):
            recover_grid(7, 1, 4, changed, {(key, text, 2): source}, [])
    with pytest.raises(MissingEvidence):
        recover_grid(7, 1, 4, moves, {(key, text, 2): Witness("bad", [])}, [])
    # An unrelated geometry must never be treated as the requested proof.
    deps = []
    recover_grid(7, 1, 4, moves, {(key, "0,0", 2): source}, deps)
    assert deps[0]["source"] == "new-construction"


@pytest.mark.parametrize("kind,size", [("i", 7), ("s", 8)])
def test_generated_images_are_checked_and_never_used_for_new_runs(kind, size):
    moves = [cut(3), {"t": kind, "v": coords(0, 1, 2)}, cut(5)]
    if size == 8:
        moves.append(cut(6))
    deps = []
    score = 3 if size == 7 else 4
    cuts = recover_grid(size, 1, score, moves, {}, deps)
    assert len(deps[0]["image"]) == 3
    assert verify_submission(size, 1, cuts, claimed_score=score).score == score
    with pytest.raises(MissingEvidence):
        verify_submission(size, 1, moves, claimed_score=score)
    with pytest.raises(InvalidReplay):
        recover_grid(
            size, 1, score, [moves[0], dict(moves[1], image=coords(0, 1, 2)), *moves[2:]], {}, []
        )


def test_absent_representative_and_full_cuts():
    with pytest.raises(MissingEvidence):
        recover_grid(3, 1, 2, [cut(0), {"t": "i", "v": coords(1, 2)}], {}, [])
    deps = []
    assert recover_grid(3, 1, 3, [cut(0, 1, 2)], {}, deps) == [cut(0, 1)]
    assert deps == [{"kind": "whole-cut", "leaf": [2, 0]}]
    with pytest.raises(InvalidReplay):
        recover_grid(True, 1, 1, [], {}, [])
    data = path_data(3)
    with pytest.raises(MissingEvidence):
        recover_shape(data["hash"], None, 2, [cut(1)], {}, [])


def test_rehearsal_preserves_sources_and_rechecks_independent_preview(tmp_path):
    source = tmp_path / "fixture.db"
    engine = create_engine(f"sqlite:///{source}")
    Base.metadata.create_all(engine)
    LegacyBase.metadata.create_all(engine)
    engine.dispose()
    data = path_data(3)
    with closing(sqlite3.connect(source)) as db, db:
        db.execute(
            """INSERT INTO subgraph_dictionary(hash,shape_str,best_rank,best_cut_sequence,is_optimal)
            VALUES(?,?,2,?,0)""",
            (data["hash"], data["shape_str"], json.dumps([{"t": "c", "v": [[0, 1]]}])),
        )
        for i, (m, rank, moves) in enumerate(
            [
                (3, 2, [cut(1)]),
                (3, 1, [cut(1)]),
                (4, 2, []),
                (5, 3, [cut(3), {"t": "v", "v": coords(0, 1, 2), "r": 2}]),
            ]
        ):
            db.execute(
                "INSERT INTO grid_solutions(m,n,rank,solver_name,cut_sequence) VALUES(?,1,?,?,?)",
                (m, rank, "Legacy" + str(i), json.dumps(moves)),
            )
    snapshot = tmp_path / "snapshot"
    backup(source, snapshot)
    before = digest(snapshot / "howl.db")
    out = tmp_path / "review"
    result = rehearse(snapshot, out)
    assert result["grids"] == dict(verified=1, invalid=1, unresolved=1, recovered=1)
    assert result["boards"] == dict(changed=1, withheld=1, same=1)
    assert result["seed_proofs"] == 2221
    assert digest(out / "original.db") == digest(out / "rollback.db")
    assert digest(snapshot / "howl.db") == before
    assert "Legacy" not in (out / "records.jsonl").read_text()
    with closing(read_only(out / "preview.db")) as db:
        assert db.execute("SELECT role FROM verified_runs ORDER BY id").fetchall() == [
            ("import",),
            ("reconstruction",),
        ]
    with pytest.raises(FileExistsError):
        rehearse(snapshot, out)
    # Mutating a separate copy of the preview must fail independent verification.
    mutated = tmp_path / "mutant.db"
    mutated.write_bytes((out / "preview.db").read_bytes())
    with closing(sqlite3.connect(mutated)) as db, db:
        db.execute("UPDATE verified_runs SET rank=1")
    engine = create_engine(f"sqlite:///{mutated}")
    with Session(engine) as session, pytest.raises(InvalidReplay):
        recheck(session)
    engine.dispose()


def test_later_grid_unlocks_earlier_replay_without_self_reference(tmp_path, monkeypatch):
    source = tmp_path / "fixture.db"
    engine = create_engine(f"sqlite:///{source}")
    Base.metadata.create_all(engine)
    LegacyBase.metadata.create_all(engine)
    engine.dispose()

    # The earlier replay needs a rank-3 path, even though a rank-2 witness
    # already exists. The later grid constructs exactly that rank-3 path.
    # Simulate another SQLite build writing its version in the backup header.
    def restore_with_version(folder, destination):
        result = restore(folder, destination)
        with destination.open("r+b") as output:
            output.seek(96)
            output.write((3030000).to_bytes(4, "big"))
        return result

    monkeypatch.setattr("tools.rehearse_history.restore", restore_with_version)
    earlier = [cut(3), {"t": "v", "v": coords(0, 1, 2), "r": 3}]
    later = [cut(3), cut(0), cut(1), cut(4)]
    with closing(sqlite3.connect(source)) as db, db:
        for m, moves in [(5, earlier), (6, later)]:
            db.execute(
                "INSERT INTO grid_solutions(m,n,rank,solver_name,cut_sequence) VALUES(?,1,4,'old',?)",
                (m, json.dumps(moves)),
            )
    snapshot = tmp_path / "snapshot"
    backup(source, snapshot)
    out = tmp_path / "review"
    result = rehearse(snapshot, out)
    assert result["snapshot_sha256"] != result["restored_sha256"]
    with closing(read_only(out / "preview.db")) as db:
        source_id = db.execute("SELECT actor_id FROM verified_runs ORDER BY id LIMIT 1").fetchone()[
            0
        ]
        assert source_id == f"snapshot:{digest(snapshot / 'howl.db')}:player:1"
    assert result["grids"] == dict(verified=1, recovered=1)
    rows = {
        r["source"]: r for r in map(json.loads, (out / "records.jsonl").read_text().splitlines())
    }
    assert rows["grid:1"]["pass"] == 2
    assert rows["grid:1"]["dependencies"][0]["source"] == "grid:2"
    assert rows["grid:2"]["dependencies"] == []
