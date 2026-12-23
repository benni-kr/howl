"""Credit and session state never alter mathematical evidence."""

import sqlite3
from contextlib import closing

import pytest

from backend.tests.test_identity import session

SUBMIT = "/api/submit_solution"
TOP = "/api/leaderboard/top_solvers"
MATRIX = "/api/leaderboard/matrix"
GRID = "/api/leaderboard/grid/1/3"
PATH = {"m": 3, "n": 1, "achieved_rank": 2, "cut_sequence": [{"t": "c", "v": [[1, 0]]}]}
SQUARE = {"m": 1, "n": 1, "achieved_rank": 1, "cut_sequence": []}


@pytest.mark.parametrize("role", ["anonymous", "admin", "evaluator", "guest", "player"])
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
    assert bool(client.get(TOP, headers=headers).json()) == (role in ("player", "guest"))
    assert bool(client.get(MATRIX + "?solver_type=ai", headers=headers).json()) == (
        role == "evaluator"
    )
    assert client.post(
        "/api/leaderboard/review/1", headers=headers, json={"held": True, "reason": "appeal"}
    ).status_code == (404 if role == "admin" else 403)


@pytest.mark.parametrize("end", ["logout", "expiry"])
def test_guest_credit_ends_without_losing_replay(client, tmp_path, end):
    guest = session(client, "guest")
    observer = session(client, "guest")
    replay = client.post(SUBMIT, json=PATH, headers=guest).json()["solution"]
    record = client.get(TOP, headers=observer).json()[0]
    assert record["temporary"] and record["solver_name"].startswith("Guest-")
    assert record["solver_name"] == replay["solver_name"]
    if end == "logout":
        assert client.post("/api/auth/logout", headers=guest).status_code == 204
    else:
        with closing(sqlite3.connect(tmp_path / "api.db")) as db:
            db.execute(
                "UPDATE login_sessions SET expires_at=1 WHERE actor_id IN (SELECT actor_id FROM verified_runs)"
            )
            db.commit()
    assert client.get(TOP, headers=observer).json() == []
    assert client.get("/api/solution/1/3", headers=observer).json() == replay
    assert client.get(MATRIX, headers=observer).json()[0]["min_rank"] == 2


def test_ties_transpose_and_review(client):
    alice = session(client, "player")
    bob = session(client, "guest")
    admin = session(client, "admin")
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
            "position": 1,
            "temporary": False,
            "first_places": 1,
            "total_grids": 1,
        }
    ]
    assert [s["rank_position"] for s in client.get(GRID, headers=bob).json()] == [1, 1]
    assert client.get(MATRIX, headers=bob).json()[-1]["ties"] == 2
    replay = client.get(f"/api/solution/1/3?run_id={run}", headers=bob).json()
    assert replay["solver_name"] == "PlayerOne" and replay["submitted_as"] == "PlayerOne"
    for held in (True, False):
        assert (
            client.post(
                f"/api/leaderboard/review/{run}",
                headers=admin,
                json={"held": held, "reason": "review 1"},
            ).status_code
            == 204
        )
        assert len(client.get(TOP, headers=bob).json()) == (1 if held else 2)
        assert len(client.get(GRID, headers=bob).json()) == 2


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
    bob = session(client, "guest")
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
    assert len(client.get(TOP, headers=bob).json()) == 1
    assert len(client.get(GRID, headers=bob).json()) == 2

    # A retired replay must neither redirect to other moves nor promote its forks.
    replacement = client.post(SUBMIT, json=PATH, headers=alice).json()["run_id"]
    assert replacement != run
    assert client.get(f"/api/solution/3/1?run_id={run}", headers=bob).json() is None
    fork_id = result["id"]
    replay = client.get(f"/api/solution/3/1?run_id={fork_id}", headers=bob).json()
    assert replay["parent_id"] is None and replay["parent_alias"] == "PlayerOne"
    assert replay["prefix_steps"] == 1
    assert client.post(SUBMIT, json=child, headers=bob).status_code == 409
    assert len(client.get(TOP, headers=bob).json()) == 1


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
