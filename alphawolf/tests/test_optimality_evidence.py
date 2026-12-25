"""Search and cache behavior on missing, inconsistent and changing records."""

import sqlite3
from contextlib import closing

import pytest

from alphawolf.db import tablebase
from alphawolf.train import _estimate_rank
from core_engine.graph_logic import GridGraph
from core_engine.hashing import generate_canonical_data


def test_cache_refreshes_after_external_changes(isolated_db):
    path = GridGraph(3, 1)
    data = generate_canonical_data([{"x": x, "y": y} for x, y in path.vertices])
    key = data["hash"]
    assert tablebase.lookup_shape(path.vertices) is None
    with closing(sqlite3.connect(isolated_db)) as other:
        other.execute(
            """INSERT INTO subgraph_dictionary
               (hash, shape_str, best_rank, is_optimal, best_cut_sequence)
               VALUES (?, ?, 3, 1, ?)""",
            (key, data["shape_str"], '[{"t":"c","v":[[0,0],[0,1]]}]'),
        )
        other.commit()
        hit = tablebase.query_tablebase([path])[key]
        assert hit == {"best_rank": 3, "is_optimal": False}
        hit["is_optimal"] = True
        assert not tablebase.query_tablebase([key])[key]["is_optimal"]
        other.execute(
            "UPDATE subgraph_dictionary SET best_rank=2, best_cut_sequence=?, is_optimal=0",
            ('[{"t":"c","v":[[0,1]]}]',),
        )
        other.commit()
        assert tablebase.lookup_shape(path.vertices) == {"best_rank": 2, "is_optimal": True}
        other.execute("UPDATE subgraph_dictionary SET best_cut_sequence='bad json', is_optimal=1")
        other.commit()
        assert tablebase.lookup_shape(path.vertices) is None
        other.execute("UPDATE subgraph_dictionary SET shape_str='0,0|0,1', best_cut_sequence='[]'")
        other.commit()
        assert tablebase.lookup_shape(path.vertices) is None
        with pytest.raises(ValueError, match="geometry"):
            tablebase.upsert_subgraph(key, data["shape_str"], 2, [{"t": "c", "v": [[0, 1]]}])


def test_lookup_failure_is_not_a_miss(isolated_db):
    with closing(sqlite3.connect(isolated_db)) as conn:
        conn.execute("ALTER TABLE subgraph_dictionary RENAME COLUMN shape_str TO missing")
    with pytest.raises(sqlite3.OperationalError, match="shape_str"):
        tablebase.lookup_shape(GridGraph(3, 1).vertices)


def test_estimates_do_not_assume_a_complete_seed():
    assert _estimate_rank(0, None, GridGraph(1, 1).vertices) == 1
    assert _estimate_rank(0, None, GridGraph(3, 1).vertices) == 2
    assert _estimate_rank(0, None, GridGraph(2, 2).vertices) == 3
    assert _estimate_rank(0, None, GridGraph(8, 1).vertices) == 4
    assert _estimate_rank(5, {"best_rank": 3}, GridGraph(3, 1).vertices) == 3


def test_larger_hints_need_standalone_evidence(isolated_db):
    shape = GridGraph(5, 1)
    data = generate_canonical_data([{"x": x, "y": y} for x, y in shape.vertices])
    with closing(sqlite3.connect(isolated_db)) as other:
        other.execute(
            """INSERT INTO subgraph_dictionary
            (hash,shape_str,best_rank,is_optimal,best_cut_sequence)
            VALUES (?,?,5,1,'[]')""",
            (data["hash"], data["shape_str"]),
        )
        other.commit()
        assert tablebase.lookup_shape(shape.vertices) is None
        other.execute(
            """UPDATE subgraph_dictionary SET best_cut_sequence='[{"t":"c","v":[[0,0],[0,1],[0,2],[0,3]]}]'"""
        )
        other.commit()
        assert tablebase.lookup_shape(shape.vertices) == {"best_rank": 5, "is_optimal": False}
