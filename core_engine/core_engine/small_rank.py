"""Find a plain cut construction of height up to three on a connected grid."""

from collections.abc import Set

from core_engine.certificate import Cell


def _star_centers(cells: Set[Cell], edges: dict[Cell, set[Cell]]) -> list[Cell] | None:
    """Return one center per nonsingleton component, or None for a nonstar."""
    unseen = set(cells)
    centers = []
    while unseen:
        start = min(unseen)
        unseen.remove(start)
        piece = {start}
        todo = [start]
        while todo:
            new = edges[todo.pop()] & unseen
            unseen.difference_update(new)
            piece.update(new)
            todo.extend(new)
        if len(piece) == 1:
            continue
        # The neighbors of a center are independent in a triangle-free grid.
        center = min((c for c in piece if len(edges[c] & piece) == len(piece) - 1), default=None)
        if center is None:
            return None
        centers.append(center)
    return centers


def small_construction(cells: Set[Cell]) -> tuple[int, list[Cell]] | None:
    """Return the minimum height and single-cell cuts, or None if height exceeds 3.

    Precondition: one connected component. Removing its unique highest cell
    must leave a star forest. Each star has at most five cells and one deletion
    leaves at most four pieces, so the search has a constant size limit.
    """
    if len(cells) <= 1:
        return len(cells), []
    if len(cells) > 1 + 4 * 5:
        return None
    edges = {(x, y): {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & cells for x, y in cells}
    centers = _star_centers(cells, edges)
    if centers is not None:
        return 2, centers
    for highest in sorted(cells):
        centers = _star_centers(cells - {highest}, edges)
        if centers is not None:
            return 3, [highest, *centers]
    return None


def connected_rank_floor(cells: Set[Cell]) -> int:
    """Return min(exact rank, 4) without consulting a dictionary."""
    solution = small_construction(cells)
    return solution[0] if solution is not None else 4
