"""Small exact oracle. Deliberately separate from the graph engine and seed solver."""

from functools import cache
from itertools import combinations

import networkx as nx
import pytest

from alphawolf.bounds import get_bisection_upper_bound, get_lower_bound
from backend.scripts import seed_generator
from core_engine.certificate import check_forest
from core_engine.cut_verifier import verify_grid_cuts, verify_shape_cuts
from core_engine.replay_engine import replay_and_extract_subgraphs
from core_engine.small_rank import connected_rank_floor

Cell = tuple[int, int]
Shape = frozenset[Cell]


def components(shape: Shape) -> list[Shape]:
    """Flood fill using Manhattan distance, without production adjacency helpers."""
    unseen = set(shape)
    result = []
    while unseen:
        start = unseen.pop()
        piece = {start}
        todo = [start]
        while todo:
            x, y = todo.pop()
            neighbors = {(u, v) for u, v in unseen if abs(x - u) + abs(y - v) == 1}
            unseen -= neighbors
            piece.update(neighbors)
            todo.extend(neighbors)
        result.append(frozenset(piece))
    return result


@cache
def exact(shape: Shape) -> int:
    # Each connected component must have a unique highest-labelled vertex.
    # Try every possible choice. Disconnected components can reuse labels.
    if len(shape) <= 1:
        return len(shape)
    pieces = components(shape)
    if len(pieces) > 1:
        return max(exact(piece) for piece in pieces)
    return 1 + min(exact(shape - {cell}) for cell in shape)


def witness(shape: Shape, parent: Cell | None = None) -> dict[Cell, Cell | None]:
    forest = {}
    for piece in components(shape):
        root = min(sorted(piece), key=lambda cell: exact(piece - {cell}))
        forest[root] = parent
        forest.update(witness(piece - {root}, root))
    return forest


@pytest.mark.parametrize("side", [3, 4])
def test_every_induced_shape(side, monkeypatch):
    monkeypatch.setattr(seed_generator, "ROBUST_CACHE", {})
    grid = nx.grid_2d_graph(side, side)
    try:
        for size in range(len(grid) + 1):
            for subset in combinations(grid.nodes, size):
                shape = frozenset(subset)
                rank = exact(shape)
                forest = witness(shape)
                assert check_forest(shape, forest) == rank, subset
                if list(forest.values()).count(None) == 1:
                    assert connected_rank_floor(shape) == min(rank, 4), subset
                if shape:
                    # Preorder visits parents before children. Leaves auto-finish.
                    internal = set(forest.values())
                    moves = [{"t": "c", "v": [list(c)]} for c in forest if c in internal]
                    result = verify_shape_cuts(shape, moves, claimed_score=rank)
                    assert result.parents == forest, subset
                if side == 3:
                    seed_rank = seed_generator.get_vertex_rank(grid.subgraph(subset).copy())
                    assert seed_rank == rank, subset
    finally:
        exact.cache_clear()


def test_small_rectangle_bounds():
    try:
        for width in range(1, 5):
            for height in range(1, 5):
                shape = frozenset((x, y) for x in range(width) for y in range(height))
                rank = exact(shape)
                assert (
                    get_lower_bound(width, height)
                    <= rank
                    <= get_bisection_upper_bound(width, height)
                ), (width, height)
    finally:
        exact.cache_clear()


@pytest.mark.parametrize(("width", "height"), [(2, 3), (3, 2), (3, 3)])
def test_every_legal_first_cut(width, height):
    """Cover simultaneous cuts, including ones whose cells are far apart."""
    grid = nx.grid_2d_graph(width, height)
    for size in range(1, len(grid)):
        for cut in combinations(grid.nodes, size):
            remaining = grid.copy()
            remaining.remove_nodes_from(cut)
            pieces = list(nx.connected_components(remaining))
            moves = [{"t": "c", "v": [list(c) for c in cut]}]
            for piece in pieces:
                # Leave exactly one terminal cell, costing |piece| in total.
                if len(piece) > 1:
                    moves.append({"t": "c", "v": [list(c) for c in sorted(piece)[1:]]})
            expected = size + max(map(len, pieces))
            result = verify_grid_cuts(width, height, moves, claimed_score=expected)
            _, historical = replay_and_extract_subgraphs(width, height, moves)
            assert historical == result.score == expected, cut
