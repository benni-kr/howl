"""Independent checks for the proof format, without replay or database setup."""

import pytest

from core_engine.certificate import InvalidCertificate, check_forest

LEFT, CENTER, RIGHT = (0, 0), (1, 0), (2, 0)
PATH = frozenset({LEFT, CENTER, RIGHT})


def test_valid_forests_need_not_be_optimal_or_follow_grid_edges():
    assert check_forest(frozenset(), {}) == 0
    assert check_forest(PATH, {CENTER: None, LEFT: CENTER, RIGHT: CENTER}) == 2
    assert check_forest(PATH, {LEFT: None, RIGHT: LEFT, CENTER: RIGHT}) == 3
    diagonal = frozenset({LEFT, (1, 1)})
    assert check_forest(diagonal, {cell: None for cell in diagonal}) == 1


@pytest.mark.parametrize(
    ("parents", "reason"),
    [
        ({LEFT: None, RIGHT: LEFT}, "cover"),
        ({LEFT: None, RIGHT: LEFT, CENTER: RIGHT, (3, 0): None}, "cover"),
        ({LEFT: None, RIGHT: LEFT, CENTER: (0, 1)}, "parent"),
        ({LEFT: None, RIGHT: LEFT, (True, 0): RIGHT}, "cover"),
        ({LEFT: None, RIGHT: (1.0, 0), CENTER: LEFT}, "parent"),
        ({LEFT: LEFT, CENTER: LEFT, RIGHT: CENTER}, "cycle"),
        ({LEFT: None, CENTER: RIGHT, RIGHT: CENTER}, "cycle"),
        ({LEFT: None, CENTER: None, RIGHT: CENTER}, "crosses"),
        ({LEFT: None, CENTER: LEFT, RIGHT: LEFT}, "crosses"),
    ],
)
def test_incomplete_or_inconsistent_forest(parents, reason):
    with pytest.raises(InvalidCertificate, match=reason):
        check_forest(PATH, parents)


def test_vertical_edge_is_required():
    cells = frozenset({(0, 0), (0, 1)})
    with pytest.raises(InvalidCertificate, match="crosses"):
        check_forest(cells, {cell: None for cell in cells})


def test_full_size_chain_does_not_depend_on_python_recursion_limit():
    cells = [(x, y) for x in range(100) for y in range(100)]
    parents = {cell: cells[i - 1] if i else None for i, cell in enumerate(cells)}
    assert check_forest(frozenset(cells), parents) == 10_000
