"""Contract tests for compact cut histories. No writes or lookup services."""

import json
from pathlib import Path

import pytest

from core_engine.cut_verifier import (
    IncompleteReplay,
    InvalidReplay,
    MissingEvidence,
    verify_grid_cuts,
    verify_shape_cuts,
)

CASES = json.loads((Path(__file__).parents[1] / "fixtures/replays.json").read_text())


def cut(*xs):
    return {"t": "c", "v": [[x, 0] for x in xs]}


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_shared_replays(case):
    errors = {
        "legacy-singletons": InvalidReplay,  # verbose conversion belongs to the legacy adapter
        "unfinished": IncompleteReplay,
        "absent-vertex": InvalidReplay,
        "mirror": MissingEvidence,
        "subset": MissingEvidence,
        "saved-path": MissingEvidence,
    }
    width, height = case["grid"]
    error = errors.get(case["id"])
    if error:
        with pytest.raises(error):
            verify_grid_cuts(width, height, case["moves"], claimed_score=case.get("score", 1))
    else:
        result = verify_grid_cuts(width, height, case["moves"], claimed_score=case["score"])
        assert result.score == case["score"]


def test_singleton_and_whole_piece_policy():
    assert verify_grid_cuts(1, 1, [], claimed_score=1).score == 1
    with pytest.raises(InvalidReplay, match="Step 1"):
        verify_grid_cuts(1, 1, [cut(0)], claimed_score=1)
    with pytest.raises(InvalidReplay, match="Step 2"):
        verify_grid_cuts(5, 1, [cut(2), cut(0, 1), cut(3)], claimed_score=3)
    result = verify_grid_cuts(3, 1, [cut(2, 0, 1)], claimed_score=3, allow_full_cut=True)
    assert result.parents == {(0, 0): None, (1, 0): (0, 0), (2, 0): (1, 0)}


@pytest.mark.parametrize(
    "move",
    [
        None,
        [],
        {},
        {"v": [[1, 0]]},
        {"t": "unknown", "v": [[1, 0]]},
        {**cut(1), "r": 2},
        {"t": "c", "v": None},
        cut(),
        cut(1, 1),
        cut(-1),
        cut(3),
        cut(True),
        cut(1.0),
        cut("1"),
        {"t": "c", "v": [[1]]},
        {"t": "c", "v": [[1, 0, 0]]},
        {"t": "c", "v": [{"x": 1, "y": 0}]},
    ],
)
def test_malformed_moves_do_not_become_valid_cuts(move):
    with pytest.raises(InvalidReplay, match="Step 1"):
        verify_grid_cuts(3, 1, [move], claimed_score=2)


@pytest.mark.parametrize("dimension", [False, 1.0, "1", 0, -1, 101])
def test_invalid_board(dimension):
    with pytest.raises(InvalidReplay):
        verify_grid_cuts(dimension, 1, [], claimed_score=1)


@pytest.mark.parametrize("score", [False, 0, 1, 2.0, "2", 3, 4, None])
def test_score_must_match_exactly(score):
    with pytest.raises(InvalidReplay):
        verify_grid_cuts(3, 1, [cut(1)], claimed_score=score)


def test_separate_pieces_and_incomplete_siblings():
    with pytest.raises(InvalidReplay, match="Step 2"):
        verify_grid_cuts(5, 1, [cut(2), cut(0, 3)], claimed_score=3)
    with pytest.raises(IncompleteReplay):
        verify_grid_cuts(5, 1, [cut(2), cut(0)], claimed_score=3)
    with pytest.raises(InvalidReplay, match="Step 3"):
        verify_grid_cuts(5, 1, [cut(2), cut(0), cut(1)], claimed_score=3)


def test_sparse_shape_keeps_its_coordinates_and_reuses_levels():
    cells = frozenset({(4, 0), (5, 0), (7, 0), (8, 0)})
    result = verify_shape_cuts(cells, [cut(7), cut(4)], claimed_score=2)
    assert result.parents == {(4, 0): None, (5, 0): (4, 0), (7, 0): None, (8, 0): (7, 0)}
    with pytest.raises(InvalidReplay):
        verify_shape_cuts(cells, [cut(6)], claimed_score=2)


def test_claimed_coverage_is_independent_of_board_generation(monkeypatch):
    from core_engine.certificate import InvalidCertificate
    from core_engine.graph_logic import GridGraph

    # Simulate a future board-construction bug that loses a vertex.
    monkeypatch.setattr(GridGraph, "_generate_grid", lambda graph: graph._add_vertex((0, 0)))
    with pytest.raises(InvalidCertificate, match="cover"):
        verify_grid_cuts(2, 1, [], claimed_score=1)


def test_cut_order_within_one_move_does_not_change_the_certificate():
    a = verify_grid_cuts(3, 1, [cut(0, 2)], claimed_score=3)
    b = verify_grid_cuts(3, 1, [cut(2, 0)], claimed_score=3)
    assert a == b
