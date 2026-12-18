"""Exercise both a real WAL backup and a replay with a saved dependency."""

import json
import sqlite3
from contextlib import closing

import pytest
from sqlalchemy import create_engine

from backend.models import Base
from core_engine.hashing import generate_canonical_data
from core_engine.replay_engine import replay_and_extract_subgraphs
from tools.snapshot import backup, read_only, restore


def test_recover_run_and_dependency(tmp_path):
    source = tmp_path / "source.db"
    folder = tmp_path / "snapshot"
    dest = tmp_path / "recovered.db"
    engine = create_engine(f"sqlite:///{source}")
    Base.metadata.create_all(engine)
    engine.dispose()
    coords = [[0, 0], [1, 0], [2, 0]]
    shape = generate_canonical_data([{"x": x, "y": y} for x, y in coords])
    stored = [{"t": "c", "v": [[0, 1]]}]
    solution = [{"t": "c", "v": [[3, 0]]}, {"t": "v", "v": coords, "r": 2}]
    with closing(sqlite3.connect(source)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute(
            "INSERT INTO grid_solutions (m,n,rank,solver_name,cut_sequence) VALUES (5,1,3,'fixture',?)",
            (json.dumps(solution),),
        )
        db.execute(
            """INSERT INTO subgraph_dictionary
                   (hash,shape_str,best_rank,best_cut_sequence,is_optimal) VALUES (?,?,2,?,1)""",
            (shape["hash"], shape["shape_str"], json.dumps(stored)),
        )
        db.commit()
        backup(source, folder)
        db.execute("DELETE FROM subgraph_dictionary")
        db.commit()
    with pytest.raises(FileExistsError):
        backup(source, folder)
    with pytest.raises(FileExistsError):
        restore(folder, source)
    restore(folder, dest)
    with closing(read_only(dest)) as db:
        m, n, rank, seq = db.execute("SELECT m,n,rank,cut_sequence FROM grid_solutions").fetchone()
        moves = json.loads(seq)
        dep = generate_canonical_data([{"x": x, "y": y} for x, y in moves[1]["v"]])
        saved_rank, saved_seq = db.execute(
            "SELECT best_rank,best_cut_sequence FROM subgraph_dictionary WHERE hash=?",
            (dep["hash"],),
        ).fetchone()
        assert (
            replay_and_extract_subgraphs(1, 3, json.loads(saved_seq))[1]
            == saved_rank
            == moves[1]["r"]
        )
        assert replay_and_extract_subgraphs(m, n, moves)[1] == rank == 3
    manifest = folder / "manifest.json"
    manifest.write_text(json.dumps({**json.loads(manifest.read_text()), "sha256": "wrong"}))
    with pytest.raises(ValueError, match="checksum"):
        restore(folder, tmp_path / "invalid.db")
    assert not (tmp_path / "invalid.db").exists()
