"""New runs are checked before either table changes."""

import json
import sqlite3
from contextlib import closing

import pytest

from core_engine.submission import verify_submission


def post(client, route, payload):
    if "Authorization" not in client.headers:
        client.headers["Authorization"] = (
            "Bearer "
            + client.post("/api/auth/player", json={"username": "TestPlayer"}).json()["token"]
        )
    return client.post(
        f"/api/{route}",
        json=payload,
    )


def coords(*xs):
    return [[x, 0] for x in xs]


def submit(client, **changes):
    payload = dict(m=3, n=1, achieved_rank=2, cut_sequence=[{"t": "c", "v": coords(1)}])
    return post(client, "submit_solution", payload | changes)


def inventory(tmp_path):
    with closing(sqlite3.connect(tmp_path / "api.db")) as db:
        return [
            db.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
            for table in ("subgraph_dictionary", "verified_runs")
        ]


@pytest.mark.parametrize(
    "changes",
    [
        {"m": True},
        {"n": 1.0},
        {"m": 101},
        {"achieved_rank": "2"},
        {"achieved_rank": True},
        {"achieved_rank": 1},
        {"cut_sequence": [{"t": "c", "v": coords(True)}]},
        {"cut_sequence": [{"t": "c", "v": coords(1, 1)}]},
        {"cut_sequence": [{"t": "c", "v": coords(0, 1, 2)}], "achieved_rank": 3},
        {"cut_sequence": [None, {"t": "c", "v": coords(1)}], "m": 1, "n": 3},
        {"cut_sequence": [{"t": "v", "v": coords(0, 1, 2), "r": 2}]},
        {
            "cut_sequence": [{"t": "c", "v": coords(0)}, {"t": "i", "v": coords(1, 2)}],
            "achieved_rank": 1,
        },
        {"cut_sequence": [{"t": "c", "v": coords(0)}, {"t": "v", "v": coords(1, 2), "r": 1}]},
    ],
)
def test_bad_submission_is_atomic(client, tmp_path, changes):
    before = inventory(tmp_path)
    assert submit(client, **changes).status_code in (400, 422)
    assert inventory(tmp_path) == before


def test_reuse_survives_removal_of_the_source_record(client, tmp_path):
    assert submit(client).status_code == 200
    vertices = [{"x": x, "y": 0} for x in [4, 5, 6]]
    lookup = post(
        client, "check_shapes", {"subgraphs": [{"index": 0, "vertices": vertices}]}
    ).json()["results"][0]
    assert lookup["proof"] == [{"t": "c", "v": coords(5)}]
    with closing(sqlite3.connect(tmp_path / "api.db")) as db:
        db.execute("DELETE FROM subgraph_dictionary WHERE hash=?", (lookup["hash"],))
        db.commit()
    moves = [
        {"t": "c", "v": coords(3)},
        {"t": "i", "v": coords(0, 1, 2), "image": coords(6, 5, 4)},
        {"t": "v", "v": coords(4, 5, 6), "r": 2, "proof": lookup["proof"]},
    ]
    result = submit(client, m=7, achieved_rank=3, cut_sequence=moves)
    assert result.status_code == 200
    assert result.json()["solution"]["cut_sequence"] == moves
    assert result.json()["solution"]["assisted"] is True
    with closing(sqlite3.connect(tmp_path / "api.db")) as db:
        stored = db.execute("SELECT cut_sequence FROM verified_runs WHERE m=7").fetchone()[0]
    assert verify_submission(7, 1, json.loads(stored), claimed_score=3).score == 3


def test_failure_after_dictionary_flush_rolls_everything_back(client, tmp_path):
    with closing(sqlite3.connect(tmp_path / "api.db")) as db:
        db.execute(
            "CREATE TRIGGER reject_grid BEFORE INSERT ON verified_runs BEGIN SELECT RAISE(ABORT, 'internal failure'); END"
        )
    before = inventory(tmp_path)
    response = submit(client)
    assert response.status_code == 503 and "internal failure" not in response.text
    assert inventory(tmp_path) == before


def test_singleton_requires_no_actions(client):
    assert submit(client, m=1, achieved_rank=1, cut_sequence=[]).status_code == 200


def test_new_shape_survives_unchanged_personal_best(client, tmp_path):
    assert submit(client).json()["updated"]
    moves = [{"t": "c", "v": coords(0)}, {"t": "c", "v": coords(1)}]
    response = submit(client, achieved_rank=3, cut_sequence=moves)
    assert response.status_code == 200
    assert response.json()["updated"] is False
    assert response.json()["solution"]["rank"] == 2
    assert response.json()["run_id"] == response.json()["solution"]["id"]
    with closing(sqlite3.connect(tmp_path / "api.db")) as db:
        assert db.execute(
            "SELECT best_rank FROM subgraph_dictionary WHERE shape_str='0,0|0,1'"
        ).fetchone() == (2,)
        assert db.execute("SELECT rank FROM verified_runs").fetchall() == [(2,)]
