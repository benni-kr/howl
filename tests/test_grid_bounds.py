"""Cross-check published rectangle bounds independently of the production recurrence."""

import json

import pytest

from core_engine.cut_verifier import verify_grid_cuts
from core_engine.grid_bounds import get_lower_bound
from tools.grid_bounds import OUTPUT, catalog


def test_catalog_is_current_and_monotone():
    data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    assert data == catalog()
    assert data["version"] == 1 and data["maxSide"] == 100
    for m in range(1, 101):
        for n in range(m, 101):
            bound = data["rows"][m - 1][n - m]
            assert get_lower_bound(m, n) == get_lower_bound(n, m) == bound
            # Immediate containment in both directions implies full containment.
            if m > 1:
                assert bound >= get_lower_bound(m - 1, n)
            if n > 1:
                assert bound >= get_lower_bound(m, n - 1)


@pytest.mark.parametrize("side", [False, True, 1.0, 0, -1, 101])
def test_bad_dimensions(side):
    with pytest.raises(ValueError):
        get_lower_bound(1, side)
    with pytest.raises(ValueError):
        get_lower_bound(side, 1)


def test_four_by_five_benchmark_construction():
    # Fixed-seed AlphaWolf run with both saved children replaced by plain cuts.
    order = [(3, 3), (2, 2), (0, 2), (1, 1), (2, 0), (0, 0), (3, 1), (1, 3), (0, 4), (2, 4)]
    moves = [{"t": "c", "v": [list(cell)]} for cell in order]
    assert verify_grid_cuts(4, 5, moves, claimed_score=8).score == get_lower_bound(4, 5)


def test_exact_four_by_five_and_six():
    # Represent a 4-wide board by rows of four bits. This makes exhaustive
    # single-vertex elimination practical beyond the general 4x4 tests.
    left_column = 0x111111
    right_column = 0x888888

    # A rank fits in one byte. Zero means unseen except on the empty board.
    ranks = bytearray(1 << 24)

    def exact(mask: int) -> int:
        if not mask or ranks[mask]:
            return ranks[mask]
        component = mask & -mask
        while True:
            neighbors = (component << 4) | (component >> 4)
            neighbors |= ((component & ~left_column) >> 1) | ((component & ~right_column) << 1)
            larger = component | (neighbors & mask)
            if larger == component:
                break
            component = larger
        if component != mask:
            ranks[mask] = max(exact(component), exact(mask ^ component))
            return ranks[mask]

        choices = mask
        best = mask.bit_count()
        while choices:
            vertex = choices & -choices
            choices ^= vertex
            best = min(best, 1 + exact(mask ^ vertex))
        ranks[mask] = best
        return best

    for length in (5, 6):
        assert exact((1 << (4 * length)) - 1) == get_lower_bound(4, length) == 8
