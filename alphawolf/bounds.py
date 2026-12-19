"""
Mathematical Reference Bounds for HOWL Grid Graphs.

Provides analytical lower bounds, recursive balanced bisection upper bounds,
and triangulated reference targets for supported rectangles.
"""

from __future__ import annotations

import functools

from core_engine.grid_bounds import BOUNDS_VERSION, get_lower_bound


@functools.lru_cache(maxsize=1024)
def get_bisection_upper_bound(m: int, n: int) -> int:
    """
    Computes the recursive balanced bisection constructive upper bound.
    Bisects the larger dimension along the center line at each step.
    """
    if m <= 0 or n <= 0:
        return 0
    if m == 1 and n == 1:
        return 1
    if min(m, n) == 1:
        return max(m, n).bit_length()

    # Exact small grid base cases
    min_d, max_d = min(m, n), max(m, n)
    if min_d == 2 and max_d == 2:
        return 3
    if min_d == 2 and max_d == 3:
        return 4
    if min_d == 3 and max_d == 3:
        return 5

    if m >= n:
        # Cut horizontally through middle separator (n vertices)
        f1_m = (m - 1) // 2
        f2_m = m - 1 - f1_m
        sub_rank = max(get_bisection_upper_bound(f1_m, n), get_bisection_upper_bound(f2_m, n))
        return n + sub_rank
    else:
        # Cut vertically through middle separator (m vertices)
        f1_n = (n - 1) // 2
        f2_n = n - 1 - f1_n
        sub_rank = max(get_bisection_upper_bound(m, f1_n), get_bisection_upper_bound(m, f2_n))
        return m + sub_rank


def get_effective_target(m: int, n: int, db_record: int | float | None = None) -> dict:
    """Use plausible records as training targets only, never as proof."""
    lb = get_lower_bound(m, n)
    ub_bisect = get_bisection_upper_bound(m, n)

    target = ub_bisect
    if db_record is None:
        source = "bisection_fallback"
    elif not plausible_score(db_record, lb, m * n):
        source = "invalid_record_fallback"
    elif db_record > ub_bisect:
        source = "bisection_cap"
    else:
        target = int(db_record)
        source = "db_record"

    return {
        "m": m,
        "n": n,
        "bounds_version": BOUNDS_VERSION,
        "lower_bound": lb,
        "bisection_bound": ub_bisect,
        "db_record": db_record,
        "target_rank": target,
        "source": source,
    }


def plausible_score(rank: int | float, lower: int, upper: int) -> bool:
    """Check the numeric range only. A replay still needs separate evidence."""
    return (
        type(rank) is int or (type(rank) is float and rank.is_integer())
    ) and lower <= rank <= upper
