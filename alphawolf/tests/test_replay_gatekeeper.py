"""
Unit Tests for the Replay Engine Validation Gatekeeper.
"""

import sqlite3

import alphawolf.db.tablebase as tb
from alphawolf.envs.howl_env import HowlEnv
from alphawolf.models.net import AlphaWolfNet
from alphawolf.train import play_episode


def test_gatekeeper_accepts_valid_solution(isolated_db):
    """A mathematically valid 1x3 cut sequence must be validated, canonicalized (to 3x1), and saved."""
    valid_seq_1x3 = [
        {"t": "c", "v": [[0, 1]]},
        {"t": "i", "v": [[0, 2]]},
        {"t": "c", "v": [[0, 0]]},
    ]
    success = tb.validate_and_upsert_solution(1, 3, 2, valid_seq_1x3, solver_name="alphawolf")
    assert success is True

    conn = sqlite3.connect(isolated_db)
    cursor = conn.cursor()
    cursor.execute("SELECT m, n, rank, actor_id FROM verified_runs WHERE m = 3 AND n = 1")
    row = cursor.fetchone()
    assert row == (3, 1, 2, "ai:alphawolf")
    assert cursor.execute("SELECT role,actor_id,rank FROM verified_runs").fetchall() == [
        ("evaluator", "ai:alphawolf", 2)
    ]

    cursor.execute("SELECT COUNT(*) FROM subgraph_dictionary")
    count = cursor.fetchone()[0]
    assert count > 0
    conn.close()


def test_gatekeeper_rejects_rank_mismatch(isolated_db):
    """If an agent falsely claims a lower rank than the cut sequence achieves, reject immediately."""
    valid_seq_2x2 = [
        {"t": "c", "v": [[0, 0]]},
        {"t": "c", "v": [[1, 1]]},
        {"t": "i", "v": [[1, 0]]},
        {"t": "c", "v": [[0, 1]]},
    ]
    # Sequence achieves rank 3, but falsely claims rank 2
    success = tb.validate_and_upsert_solution(2, 2, 2, valid_seq_2x2, solver_name="rogue_agent")
    assert success is False

    conn = sqlite3.connect(isolated_db)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM verified_runs")
    assert cursor.fetchone()[0] == 0
    cursor.execute("SELECT COUNT(*) FROM subgraph_dictionary")
    assert cursor.fetchone()[0] == 0
    conn.close()


def test_gatekeeper_rejects_corrupted_sequence(isolated_db):
    """If a sequence has invalid cut targets or doesn't solve the board, reject immediately."""
    corrupted_seq = [{"t": "c", "v": [[99, 99]]}]
    success = tb.validate_and_upsert_solution(3, 3, 4, corrupted_seq, solver_name="alphawolf")
    assert success is False

    incomplete_seq = [{"t": "c", "v": [[0, 0]]}]
    success2 = tb.validate_and_upsert_solution(3, 3, 4, incomplete_seq, solver_name="alphawolf")
    assert success2 is False

    conn = sqlite3.connect(isolated_db)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM verified_runs")
    assert cursor.fetchone()[0] == 0
    conn.close()


def test_gatekeeper_end_to_end_selfplay_integration(isolated_db):
    """
    Simulate self-play episodes across multiple grid sizes and verify that
    100% of generated discoveries pass the replay validation gatekeeper.
    """
    net = AlphaWolfNet()
    net.eval()

    for m, n in [(2, 2), (2, 3), (3, 3)]:
        env = HowlEnv(m, n)
        obs, _ = env.reset()
        traj, final_rank, discoveries = play_episode(
            net, env, obs, num_simulations=40, add_exploration_noise=False, batch_size=4
        )
        assert len(discoveries) > 0
        final_sequence = discoveries[0][2]

        saved = tb.validate_and_upsert_solution(
            m, n, final_rank, final_sequence, solver_name="alphawolf"
        )
        assert saved is True

    conn = sqlite3.connect(isolated_db)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM verified_runs")
    assert cursor.fetchone()[0] == 3
    conn.close()


def test_alpha_rejects_unsupported_shortcuts_and_partial_writes(isolated_db):
    from contextlib import closing

    import pytest

    for kind in ("i", "s", "v"):
        moves = [{"t": "c", "v": [[0, 0]]}, {"t": kind, "v": [[1, 0], [2, 0]]}]
        if kind == "v":
            moves[-1]["r"] = 1
        assert not tb.validate_and_upsert_solution(3, 1, 2, moves)
        assert not tb.verify_training_result(3, 1, 2, [(None, 2, moves)], "alpha")
        with pytest.raises(ValueError):
            tb.upsert_grid_solution(3, 1, 2, moves)

    with closing(sqlite3.connect(isolated_db)) as db:
        db.execute(
            "CREATE TRIGGER reject_grid BEFORE INSERT ON verified_runs BEGIN SELECT RAISE(ABORT, 'no'); END"
        )
        assert not tb.validate_and_upsert_solution(3, 1, 2, [{"t": "c", "v": [[1, 0]]}])
        for table in ["subgraph_dictionary", "verified_runs"]:
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)


def test_pinned_shape_survives_tablebase_change(isolated_db, monkeypatch):
    from contextlib import closing

    assert tb.validate_and_upsert_solution(3, 1, 2, [{"t": "c", "v": [[1, 0]]}])
    cells = [(4, 0), (5, 0), (6, 0)]
    hit = tb.lookup_shape(cells, with_proof=True)
    assert hit and hit["proof"] == [{"t": "c", "v": [[5, 0]]}]
    with closing(sqlite3.connect(isolated_db)) as db, db:
        db.execute("DELETE FROM subgraph_dictionary")
    moves = [
        {"t": "c", "v": [[3, 0]]},
        {"t": "i", "v": [[0, 0], [1, 0], [2, 0]], "image": [[4, 0], [5, 0], [6, 0]]},
        {"t": "v", "v": [list(c) for c in cells], "r": 2, "proof": hit["proof"]},
    ]
    assert tb.validate_and_upsert_solution(7, 1, 3, moves)
    monkeypatch.setenv("HOWL_TABLEBASE_READONLY", "1")
    assert tb.verify_training_result(7, 1, 3, [(None, 3, moves)], "other")
    with closing(sqlite3.connect(isolated_db)) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM verified_runs WHERE actor_id='ai:other'"
        ).fetchone() == (0,)


def test_standalone_upgrade_preserves_legacy_alias(isolated_db):
    from contextlib import closing

    with closing(sqlite3.connect(isolated_db)) as db, db:
        db.execute("DROP TABLE verified_runs")
        db.execute("CREATE TABLE grid_solutions(m,n,rank,solver_name,cut_sequence)")
        db.execute(
            "INSERT INTO grid_solutions(m,n,rank,solver_name,cut_sequence) VALUES(3,1,3,'old','[]')"
        )
    for _ in range(2):
        tb.upsert_grid_solution(3, 1, 2, [{"t": "c", "v": [[1, 0]]}], "old")
    with closing(sqlite3.connect(isolated_db)) as db:
        assert db.execute("SELECT actor_id,role,rank FROM verified_runs").fetchall() == [
            ("ai:old", "evaluator", 2)
        ]
        assert db.execute("SELECT rank FROM grid_solutions WHERE solver_name='old'").fetchone() == (
            3,
        )
