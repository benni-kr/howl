"""A result summary cannot substitute for a verified playthrough."""

import json
from pathlib import Path

import pytest

from alphawolf import benchmark


def cuts(*xs):
    return [{"t": "c", "v": [[x, 0]]} for x in xs]


@pytest.mark.parametrize(
    ("left", "right", "rank"),
    [
        ([0, 1, 2], [7, 8, 9, 10, 11], 9),
        ([1, 2], [7, 8, 9, 10, 11], 9),
        ([0, 1, 2], [8, 9, 10, 11], 8),
    ],
)
def test_three_cell_cut_plus_largest_child(left, right, rank):
    moves = [{"t": "c", "v": [[4, 0], [5, 0], [6, 0]]}, *cuts(*left, *right)]
    boards = [{"m": 13, "n": 1, "missing": []}]
    assert benchmark.checked_totals(boards, [dict(rank=rank, actions=moves)]) == (rank, len(moves))


def test_cache_requires_board_specific_proof(tmp_path):
    model = str(tmp_path / "test.pt")
    Path(model).write_bytes(b"fixture")
    boards = [{"m": 7, "n": 1, "missing": [(3, 0)]}]
    results = [dict(rank=2, actions=cuts(1, 5))]
    meta = Path(benchmark.save_benchmark_cache(model, boards, results, 1.0))
    assert benchmark.load_benchmark_cache(model, boards) == (2, 2, 1.0)
    saved = json.loads(meta.read_text())
    for change in (
        {"results": []},
        {"cumulative_rank": 1},
        {"trajectory_nodes": 0},
        {"results": [dict(rank=2, actions=cuts(3, 5))]},
        {"results": [dict(rank=2, actions=cuts(1))]},
    ):
        meta.write_text(json.dumps(saved | change))
        assert benchmark.load_benchmark_cache(model, boards) is None
    del saved["results"]
    meta.write_text(json.dumps(saved))
    assert benchmark.load_benchmark_cache(model, boards) is None


def test_fractured_grid_reuses_levels():
    # The missing middle cell separates two edges. Each has rank two.
    rank, _, _ = benchmark.evaluate_model(
        benchmark._DEFAULT_BEST_MODEL_PATH,
        [{"m": 5, "n": 1, "missing": [(2, 0)]}],
        num_workers=1,
        num_simulations=10,
        use_cache=False,
    )
    assert rank == 2


def test_promotion_needs_fresh_games_before_copying(tmp_path, monkeypatch):
    winner = tmp_path / "best.pt"
    challenger = tmp_path / "candidate.pt"
    challenger.write_bytes(b"challenger")

    def measure(path, *args, **kwargs):
        assert kwargs["use_cache"] is False
        return float("inf"), float("inf"), 0

    monkeypatch.setattr(benchmark, "evaluate_model", measure)
    with pytest.raises(ValueError, match="unavailable"):
        benchmark.promote_model(str(challenger), str(winner))
    assert not winner.exists()
    winner.write_bytes(b"incumbent")
    with pytest.raises(ValueError, match="unavailable"):
        benchmark.promote_model(str(challenger), str(winner))
    assert winner.read_bytes() == b"incumbent"
