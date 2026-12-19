"""Reviewed lower bounds for rectangular grids. See docs/GRID_BOUNDS.md."""

from functools import cache

BOUNDS_VERSION = 1
MAX_SIDE = 100


def get_lower_bound(m: int, n: int) -> int:
    """Return a lower bound, never a claim that a particular replay achieves it."""
    if any(type(side) is not int or not 1 <= side <= MAX_SIDE for side in (m, n)):
        raise ValueError(f"Expected integer sides from 1 through {MAX_SIDE}")
    return _lower(min(m, n), max(m, n))


@cache
def _lower(m: int, n: int) -> int:
    # Sorted dimensions. Every proper subrectangle fits in one of these two
    # immediate predecessors, including a transposed copy on a square board.
    if m == 1:
        return n.bit_length()
    best = max(_candidate(m, n), _lower(m - 1, n))
    return max(best, _lower(m, n - 1)) if m < n else best


def _candidate(m: int, n: int) -> int:
    if m >= 5:
        # Chen, Corollary 1, applied to the contained m-by-m square.
        return (15 * m - 25 + 8) // 9
    if m == n:
        return {2: 3, 3: 5, 4: 7}[m]
    if (m, n) == (4, 5):
        return 8

    # Ladder separation, Alpert (width 3), Chen Lemma 4 (width 4, n > 5).
    # Subproblem dimensions can swap when the remaining strip is short.
    length = (n - m + 1) // 2
    return m + _lower(min(m, length), max(m, length))
