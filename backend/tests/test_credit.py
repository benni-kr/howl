"""Credit and session state never alter mathematical evidence."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from backend.tests.test_identity import session

SUBMIT = "/api/submit_solution"
TOP = "/api/leaderboard/top_solvers"
MATRIX = "/api/leaderboard/matrix"
GRID = "/api/leaderboard/grid/1/3"
PATH = {"m": 3, "n": 1, "achieved_rank": 2, "cut_sequence": [{"t": "c", "v": [[1, 0]]}]}
SQUARE = {"m": 1, "n": 1, "achieved_rank": 1, "cut_sequence": []}


@pytest.mark.parametrize("role", ["anonymous", "admin", "evaluator", "player"])
def test_origin_and_privileges(client, role):
    if role == "anonymous":
        assert client.post(SUBMIT, json=PATH).status_code == 401
        return
    headers = session(client, role)
    for extra in (
        {"solver_name": "Other"},
        {"actor_id": "player:1"},
        {"role": "player"},
        {"assisted": False},
    ):
        assert client.post(SUBMIT, json=PATH | extra, headers=headers).status_code == 422
    run = client.post(SUBMIT, json=PATH, headers=headers).json()["solution"]
    assert run["source"] == role and not run["assisted"]
    assert bool(client.get(TOP, headers=headers).json()) == (role in ("player", "evaluator"))
    assert bool(client.get(MATRIX + "?solver_type=ai", headers=headers).json()) == (
        role == "evaluator"
    )
    assert (
        client.post(
            "/api/leaderboard/review/1", headers=headers, json={"held": True, "reason": "appeal"}
        ).status_code
        == 404
    )


@pytest.mark.parametrize("end", ["logout", "expiry"])
def test_player_credit_persists_after_session_ends(client, tmp_path, end):
    alice = session(client, "player")
    observer = session(client, "player", "Observer")
    replay = client.post(SUBMIT, json=PATH, headers=alice).json()["solution"]
    record = client.get(TOP, headers=observer).json()[0]
    assert record["solver_name"] == replay["solver_name"]
    if end == "logout":
        assert client.post("/api/auth/logout", headers=alice).status_code == 204
    else:
        with closing(sqlite3.connect(tmp_path / "api.db")) as db:
            db.execute(
                "UPDATE login_sessions SET expires_at=1 WHERE actor_id IN (SELECT actor_id FROM verified_runs)"
            )
            db.commit()
    assert client.get(TOP, headers=observer).json() == [record]
    assert client.get(TOP, headers=alice).status_code == 401
    assert client.get("/api/solution/1/3", headers=observer).json() == replay
    assert client.get(MATRIX, headers=observer).json()[0]["min_rank"] == 2


def test_ties_and_transpose(client):
    alice = session(client, "player")
    bob = session(client, "player", "PlayerTwo")
    run = client.post(SUBMIT, json=PATH, headers=alice).json()["run_id"]
    transposed = PATH | {"m": 1, "n": 3, "cut_sequence": [{"t": "c", "v": [[0, 1]]}]}
    assert client.post(SUBMIT, json=transposed, headers=alice).json()["run_id"] == run
    assert client.post(SUBMIT, json=PATH, headers=bob).status_code == 200
    assert [s["position"] for s in client.get(TOP, headers=bob).json()] == [1, 1]
    assert client.get(MATRIX, headers=bob).json()[0]["mine"]
    assert client.post(SUBMIT, json=SQUARE, headers=alice).status_code == 200
    alice = session(client, "player")
    assert [s["first_places"] for s in client.get(TOP, headers=alice).json()] == [2, 1]
    assert client.get(TOP + "?square_only=true", headers=alice).json() == [
        {
            "solver_name": "PlayerOne",
            "is_ai": False,
            "position": 1,
            "first_places": 1,
            "total_grids": 1,
        }
    ]
    assert [s["rank_position"] for s in client.get(GRID, headers=bob).json()] == [1, 1]
    assert client.get(MATRIX, headers=bob).json()[-1]["ties"] == 2
    replay = client.get(f"/api/solution/1/3?run_id={run}", headers=bob).json()
    assert replay["solver_name"] == "PlayerOne" and replay["submitted_as"] == "PlayerOne"


def test_alias_links_never_serve_archives_or_inherit_a_new_account(player, tmp_path):
    with closing(sqlite3.connect(tmp_path / "api.db")) as db:
        db.execute("CREATE TABLE grid_solutions(m,n,rank,solver_name,cut_sequence)")
        db.execute(
            "INSERT INTO grid_solutions(m,n,rank,solver_name,cut_sequence) VALUES(3,1,1,'HumanHero','[]')"
        )
        db.commit()
    link = "/api/solution/3/1?solver_name=HumanHero"
    assert player.get(link).json() is None
    assert player.get("/api/solution/3/1").json() is None
    assert player.get(MATRIX).json() == player.get(TOP).json() == []
    assert player.post(SUBMIT, json=PATH).json()["updated"]
    assert player.get(link).json() is None
    assert player.get("/api/solution/1/3?run_id=1").json()["rank"] == 2
    assert player.get(MATRIX).json()[0]["min_rank"] == 2


def test_fork_must_extend_a_real_prefix(client):
    def cut(x):
        return {"t": "c", "v": [[x, 0]]}

    alice = session(client, "player")
    bob = session(client, "player", "PlayerTwo")
    parent = PATH | {"achieved_rank": 3, "cut_sequence": [cut(0), cut(1)]}
    run = client.post(SUBMIT, json=parent, headers=alice).json()["run_id"]
    ancestry = {"parent_id": run, "prefix_steps": 1}
    child = parent | {"cut_sequence": [cut(0), cut(2)]}
    for data in (
        parent | {"fork": ancestry},
        child | {"fork": ancestry | {"parent_id": 999}},
        child | {"fork": ancestry | {"prefix_steps": 2}},
        parent | {"cut_sequence": [cut(2), cut(1)], "fork": ancestry},
    ):
        assert client.post(SUBMIT, json=data, headers=bob).status_code == 400
    result = client.post(SUBMIT, json=child | {"fork": ancestry}, headers=bob).json()["solution"]
    assert result["parent_id"] == run and result["parent_alias"] == "PlayerOne"
    assert client.post(SUBMIT, json=child, headers=bob).status_code == 409
    assert len(client.get(TOP, headers=bob).json()) == 2
    assert len(client.get(GRID, headers=bob).json()) == 2

    assert [r["first_places"] for r in client.get(TOP, headers=bob).json()] == [1, 1]

    # A retired replay must neither redirect to other moves nor remove fork credit.
    replacement = client.post(SUBMIT, json=PATH, headers=alice).json()["run_id"]
    assert replacement != run
    assert client.get(f"/api/solution/3/1?run_id={run}", headers=bob).json() is None
    fork_id = result["id"]
    replay = client.get(f"/api/solution/3/1?run_id={fork_id}", headers=bob).json()
    assert replay["parent_id"] is None and replay["parent_alias"] == "PlayerOne"
    assert replay["prefix_steps"] == 1
    assert client.post(SUBMIT, json=child, headers=bob).status_code == 409
    assert [r["first_places"] for r in client.get(TOP, headers=bob).json()] == [1, 0]


def test_unknown_rules_are_excluded_from_all_public_results(player, tmp_path):
    run_id = player.post(SUBMIT, json=PATH).json()["run_id"]
    with closing(sqlite3.connect(tmp_path / "api.db")) as db, db:
        db.execute("UPDATE verified_runs SET rules='unknown'")
    assert player.get(f"/api/solution/3/1?run_id={run_id}").json() is None
    assert player.get("/api/solution/1/3").json() is None
    for url in (TOP, MATRIX, GRID, "/api/leaderboard"):
        assert player.get(url).json() == []
    assert player.post(SUBMIT, json=PATH).status_code == 409


def test_returning_player_improves_same_best_and_cannot_lower_it(client):
    def play(name):
        token = client.post("/api/auth/player", json={"username": name}).json()["token"]
        return {"Authorization": "Bearer " + token}

    first = play("Blue Fox")
    weaker = PATH | {
        "achieved_rank": 3,
        "cut_sequence": [{"t": "c", "v": [[i, 0]]} for i in [0, 1]],
    }
    assert client.post(SUBMIT, json=weaker, headers=first).json()["updated"]
    assert client.post("/api/auth/logout", headers=first).status_code == 204
    again = play("blue fox")
    assert client.get(MATRIX, headers=again).json()[0]["mine"]
    assert client.post(SUBMIT, json=PATH, headers=again).json()["updated"]
    assert not client.post(SUBMIT, json=weaker, headers=again).json()["updated"]
    assert [r["solver_name"] for r in client.get(TOP, headers=again).json()] == ["Blue Fox"]
    assert [r["achieved_rank"] for r in client.get(GRID, headers=again).json()] == [2]


def test_solver_filters_apply_before_ranking(client):
    alice = session(client, "player")
    ai = session(client, "evaluator")
    admin = session(client, "admin")
    weaker = PATH | {
        "achieved_rank": 3,
        "cut_sequence": [{"t": "c", "v": [[i, 0]]} for i in [0, 1]],
    }
    for payload, headers in ((weaker, alice), (PATH, ai), (SQUARE, admin)):
        assert client.post(SUBMIT, json=payload, headers=headers).status_code == 200
    both = client.get(TOP, headers=alice).json()
    assert [(r["solver_name"], r["first_places"], r["is_ai"]) for r in both] == [
        ("Evaluator", 1, True),
        ("PlayerOne", 0, False),
    ]
    for kind, name in (("humans", "PlayerOne"), ("ai", "Evaluator")):
        rows = client.get(TOP + "?solver_type=" + kind, headers=alice).json()
        assert [(r["solver_name"], r["first_places"], r["total_grids"]) for r in rows] == [
            (name, 1, 1),
        ]
    assert client.get(TOP + "?square_only=true", headers=alice).json() == []
    assert client.get(TOP + "?solver_type=invalid", headers=alice).status_code == 422


def test_fork_with_shared_replay_fixture_preserves_all_evidence(client):
    fixture = json.loads(
        (Path(__file__).resolve().parents[2] / "fixtures" / "replay_fork.json").read_text()
    )
    alice = session(client, "player")
    bob = session(client, "player", "PlayerTwo")
    parent = {
        "m": fixture["m"],
        "n": fixture["n"],
        "achieved_rank": fixture["rank"],
        "cut_sequence": fixture["moves"],
    }
    receipt = client.post(SUBMIT, json=parent, headers=alice)
    assert receipt.status_code == 200, receipt.text
    parent_id = receipt.json()["run_id"]
    replay = client.get(
        f"/api/solution/{parent['n']}/{parent['m']}?run_id={parent_id}", headers=bob
    ).json()
    assert replay["cut_sequence"] == fixture["moves"]
    prefix = fixture["prefix_steps"]
    child = parent | {
        "achieved_rank": fixture["continued_rank"],
        "cut_sequence": replay["cut_sequence"][:prefix] + fixture["continuation"],
        "fork": {"parent_id": parent_id, "prefix_steps": prefix},
    }
    receipt = client.post(SUBMIT, json=child, headers=bob)
    assert receipt.status_code == 200, receipt.text
    solution = receipt.json()["solution"]
    assert solution["rank"] == fixture["continued_rank"]
    assert solution["cut_sequence"] == child["cut_sequence"]
    assert solution["parent_id"] == parent_id and solution["prefix_steps"] == prefix
