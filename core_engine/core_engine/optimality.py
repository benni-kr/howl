"""Small connected shape proofs independent of dictionary or seed availability."""

import json
from collections.abc import Set
from enum import Enum, auto

from core_engine.certificate import Cell, InvalidCertificate
from core_engine.cut_verifier import (
    IncompleteReplay,
    InvalidReplay,
    MissingEvidence,
    verify_shape_cuts,
)
from core_engine.hashing import generate_canonical_data


class Evidence(Enum):
    EXACT = auto()
    UPPER_BOUND = auto()
    UNVERIFIED = auto()
    # Existing larger records still follow the historical replay policy.
    PROVISIONAL = auto()


def _star_forest(cells: Set[Cell], edges: dict[Cell, set[Cell]]) -> bool:
    """Rank <= 2 exactly when every component is a star or an isolated cell."""
    unseen = set(cells)
    while unseen:
        start = unseen.pop()
        piece = {start}
        todo = [start]
        while todo:
            new = edges[todo.pop()] & unseen
            unseen.difference_update(new)
            piece.update(new)
            todo.extend(new)
        # In a triangle-free grid the neighbors of a center are independent.
        if not any(len(edges[c] & piece) == len(piece) - 1 for c in piece):
            return False
    return True


def connected_rank_floor(cells: Set[Cell]) -> int:
    """Return min(exact rank, 4) for a nonempty connected grid shape.

    Removing the unique highest cell of a rank-3 solution leaves a star forest.
    Conversely any such removal constructs a ranking with at most three levels.
    A star has at most five cells and one deletion leaves at most four pieces.
    """
    if len(cells) <= 1:
        return len(cells)
    if len(cells) > 1 + 4 * 5:
        return 4
    edges = {(x, y): {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & cells for x, y in cells}
    if _star_forest(cells, edges):
        return 2
    if any(_star_forest(cells - {highest}, edges) for highest in cells):
        return 3
    return 4


def decode_sequence(raw: str | bytes | None) -> object:
    """Read historical SQLite JSON. Malformed data cannot support a proof."""
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None


def assess_subgraph(key: str, geometry: str | None, rank: int, sequence: object) -> Evidence:
    """Check the stored construction and rule out smaller ranks on the same cells.

    The stored optimality bit is deliberately absent from the inputs. Callers
    matching a requested shape must also compare its geometry with the row.
    """
    if not geometry or type(rank) is not int or rank < 1:
        return Evidence.UNVERIFIED
    if rank > 4:
        return Evidence.PROVISIONAL

    # A connected rank-4 grid has <= 1 + 4 * 21 cells. Each canonical pair
    # takes at most six characters including its separator on a 100x100 board.
    if len(geometry) > 6 * 85 or geometry.count("|") >= 85:
        return Evidence.UNVERIFIED
    try:
        cells = frozenset(
            (int(x), int(y)) for x, y in (pair.split(",") for pair in geometry.split("|"))
        )
    except ValueError:
        return Evidence.UNVERIFIED
    if any(not (0 <= x < 100 and 0 <= y < 100) for x, y in cells):
        return Evidence.UNVERIFIED
    canonical = generate_canonical_data([{"x": x, "y": y} for x, y in cells])
    if (canonical["hash"], canonical["shape_str"]) != (key, geometry):
        return Evidence.UNVERIFIED
    try:
        proof = verify_shape_cuts(
            cells, sequence, claimed_score=rank, allow_full_cut=True, allow_legacy_singletons=True
        )
    except (InvalidReplay, IncompleteReplay, MissingEvidence, InvalidCertificate):
        return Evidence.UNVERIFIED

    # The producer starts one tree per connected component. Dictionary
    # induction is defined only for one component, including the singleton.
    if sum(parent is None for parent in proof.parents.values()) != 1:
        return Evidence.UNVERIFIED
    return Evidence.EXACT if rank == connected_rank_floor(cells) else Evidence.UPPER_BOUND
