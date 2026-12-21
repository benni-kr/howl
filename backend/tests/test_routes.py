def test_leaderboard_empty(player):
    response = player.get("/api/leaderboard")
    assert response.status_code == 200
    assert response.json() == []


def test_submit_solution_success(player):
    response = player.post(
        "/api/submit_solution",
        json={
            "m": 2,
            "n": 2,
            "achieved_rank": 3,
            "solver_name": "HumanHero",
            "cut_sequence": [{"t": "c", "v": [[0, 0], [1, 1]]}],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["updated"] is True
    assert data["solution"]["solver_name"] == "HumanHero"
    assert data["solution"]["rank"] == 3

    # Check leaderboard
    lb_response = player.get("/api/leaderboard")
    lb_data = lb_response.json()
    assert len(lb_data) == 1
    assert lb_data[0]["solver_name"] == "HumanHero"


def test_submit_solution_mismatch(player):
    # Submitting a true rank 3 solution but claiming rank 1
    response = player.post(
        "/api/submit_solution",
        json={
            "m": 2,
            "n": 2,
            "achieved_rank": 1,
            "solver_name": "Cheater",
            "cut_sequence": [{"t": "c", "v": [[0, 0], [1, 1]]}],
        },
    )
    assert response.status_code == 400
    assert "Rank mismatch" in response.json()["detail"]


def test_submit_solution_incomplete(player):
    # Submitting a 2x2 with no cuts at all -> mathematically incomplete (rank 999999)
    response = player.post(
        "/api/submit_solution",
        json={
            "m": 2,
            "n": 2,
            "achieved_rank": 4,
            "solver_name": "IncompleteUser",
            "cut_sequence": [],
        },
    )
    assert response.status_code == 400
    assert "Incomplete sequence" in response.json()["detail"]


def test_matrix_leaderboard_solver_type_filtering(player):
    # Submit a human solution for 2x2 (rank 3)
    res_human = player.post(
        "/api/submit_solution",
        json={
            "m": 2,
            "n": 2,
            "achieved_rank": 3,
            "solver_name": "HumanHero",
            "cut_sequence": [{"t": "c", "v": [[0, 0], [1, 1]]}],
        },
    )
    assert res_human.status_code == 200

    # Test solver_type=all
    res_all = player.get(
        "/api/leaderboard/matrix?solver_type=all",
    )
    assert res_all.status_code == 200
    all_data = res_all.json()
    assert len(all_data) >= 1
    cell = next(c for c in all_data if c["m"] == 2 and c["n"] == 2)
    assert cell["solver_name"] == "HumanHero"
    assert cell["is_ai"] is False

    # Test solver_type=humans
    res_humans = player.get(
        "/api/leaderboard/matrix?solver_type=humans",
    )
    assert res_humans.status_code == 200
    humans_data = res_humans.json()
    cell_h = next(c for c in humans_data if c["m"] == 2 and c["n"] == 2)
    assert cell_h["solver_name"] == "HumanHero"
    assert cell_h["is_ai"] is False

    # Test solver_type=ai (no AI submitted 2x2 yet, so should be empty for 2x2)
    res_ai = player.get("/api/leaderboard/matrix?solver_type=ai")
    assert res_ai.status_code == 200
    ai_data = res_ai.json()
    assert not any(c["m"] == 2 and c["n"] == 2 for c in ai_data)


def test_shape_lookup_rechecks_stored_evidence_and_geometry(player, tmp_path):
    import json
    from contextlib import closing
    from sqlite3 import connect

    from core_engine.hashing import generate_canonical_data

    vertices = [{"x": i + 2, "y": 1} for i in range(3)]
    data = generate_canonical_data(vertices)
    key, text = data["hash"], data["shape_str"]

    def lookup():
        response = player.post(
            "/api/check_shapes",
            json={"subgraphs": [{"index": 0, "vertices": vertices}]},
        )
        assert response.status_code == 200
        return response.json()["results"][0]

    with closing(connect(tmp_path / "api.db")) as db:

        def save(rank, optimal, geometry, moves):
            db.execute(
                """INSERT OR REPLACE INTO subgraph_dictionary
                   (hash, shape_str, best_rank, is_optimal, best_cut_sequence)
                   VALUES (?, ?, ?, ?, ?)""",
                (key, geometry, rank, optimal, json.dumps(moves)),
            )
            db.commit()

        center = [{"t": "c", "v": [[0, 1]]}]
        save(3, True, text, [{"t": "c", "v": [[0, 0], [0, 1]]}])
        result = lookup()
        assert result["found"] and not result["is_optimal"]
        save(2, False, text, center)
        assert lookup()["is_optimal"]
        save(2, True, text, [{"t": "v", "v": [[0, 0]], "r": 2}])
        assert not lookup()["found"]
        save(2, True, "0,0|0,1", center)
        assert not lookup()["found"]
        save(2, True, None, center)
        assert not lookup()["found"]
