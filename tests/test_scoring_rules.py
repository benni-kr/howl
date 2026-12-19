"""Concrete constructions for docs/SCORING_RULES.md, independent of stored ranks."""

import pytest

from core_engine.cut_verifier import verify_grid_cuts
from core_engine.replay_engine import replay_and_extract_subgraphs


@pytest.mark.parametrize(
    ("width", "cuts", "expected"),
    [
        (1, [], 1),
        (3, [[1]], 2),
        (3, [[0], [1]], 3),
        (3, [[0, 1, 2]], 3),  # Historical construction, outside the UI's move set.
    ],
)
def test_path_constructions(width, cuts, expected):
    moves = [{"t": "c", "v": [[x, 0] for x in cut]} for cut in cuts]
    _, score = replay_and_extract_subgraphs(width, 1, moves)
    assert score == expected
    assert (
        verify_grid_cuts(width, 1, moves, claimed_score=expected, allow_full_cut=True).score
        == expected
    )


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [
        ([0, 1, 2], [7, 8, 9, 10, 11], 9),  # 3 + max(4, 6)
        ([1, 2], [7, 8, 9, 10, 11], 9),  # 3 + max(3, 6)
        ([0, 1, 2], [8, 9, 10, 11], 8),  # 3 + max(4, 5)
    ],
)
@pytest.mark.parametrize("transpose", [False, True])
@pytest.mark.parametrize("right_first", [False, True])
def test_cost_of_parallel_pieces(left, right, expected, transpose, right_first):
    # Removing positions 4..6 from a thirteen-cell path leaves 0..3 and 7..12.
    # Cutting from the end costs one per cell. Starting one cell in saves a level.
    first, second = (right, left) if right_first else (left, right)
    cuts = [[4, 5, 6], *[[x] for x in first + second]]
    moves = [{"t": "c", "v": [[0, x] if transpose else [x, 0] for x in cut]} for cut in cuts]
    m, n = (1, 13) if transpose else (13, 1)
    _, score = replay_and_extract_subgraphs(m, n, moves)
    assert score == expected
    assert verify_grid_cuts(m, n, moves, claimed_score=expected).score == expected
