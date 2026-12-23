import sqlite3
from contextlib import closing

import pytest

from alphawolf.checkpoint import checkpoint_dir
from alphawolf.db import tablebase
from alphawolf.logger import TrainingLogger
from core_engine.hashing import generate_canonical_hash


def test_tablebase_switch_and_read_only_snapshot(isolated_db, tmp_path, monkeypatch):
    key = generate_canonical_hash([{"x": 0, "y": 0}])
    tablebase.upsert_subgraph(key, "0,0", 1, [])
    assert tablebase.query_tablebase([key])[key]["best_rank"] == 1
    monkeypatch.setenv("HOWL_TABLEBASE", str(tmp_path / "empty.db"))
    assert tablebase.query_tablebase([key]) == {}
    monkeypatch.setenv("HOWL_TABLEBASE", isolated_db)
    monkeypatch.setenv("HOWL_TABLEBASE_READONLY", "1")
    assert tablebase.query_tablebase([key])[key]["best_rank"] == 1
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        tablebase.upsert_subgraph(key, "0,0", 1, [])
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        tablebase.upsert_grid_solution(1, 1, 1, [])
    assert tablebase.query_tablebase([key])[key]["best_rank"] == 1


def test_run_outputs_are_local(tmp_path):
    assert checkpoint_dir() == str(tmp_path / "checkpoints")
    assert TrainingLogger().log_dir == str(tmp_path / "logs")


def test_default_worker_is_separate_from_api(tmp_path, monkeypatch):
    path = tmp_path / "private" / "worker.db"
    monkeypatch.delenv("HOWL_TABLEBASE")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'api.db'}")
    monkeypatch.setattr(tablebase, "_DEFAULT_DB_PATH", path)
    tablebase.upsert_grid_solution(3, 1, 2, [{"t": "c", "v": [[1, 0]]}], "alphawolf2.3")
    assert path.is_file() and not (tmp_path / "api.db").exists()
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT actor_id FROM verified_runs").fetchone() == ("ai:alphawolf2.3",)
        assert db.execute("SELECT discovered_by FROM subgraph_dictionary").fetchone() == (
            "computer",
        )
