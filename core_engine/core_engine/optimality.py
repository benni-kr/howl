"""Small connected shape proofs independent of dictionary or seed availability."""

import json
from enum import Enum, auto

from core_engine.certificate import InvalidCertificate
from core_engine.cut_verifier import (
    IncompleteReplay,
    InvalidReplay,
    MissingEvidence,
    verify_shape_cuts,
)
from core_engine.hashing import generate_canonical_data
from core_engine.history import historical_shape, reframe_history
from core_engine.small_rank import connected_rank_floor


class Evidence(Enum):
    EXACT = auto()
    RECONSTRUCTED = auto()
    UPPER_BOUND = auto()
    UNVERIFIED = auto()
    # The small-rank classifier alone cannot establish larger constructions.
    PROVISIONAL = auto()

    @property
    def proves_optimum(self) -> bool:
        return self in (Evidence.EXACT, Evidence.RECONSTRUCTED)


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
    if not isinstance(geometry, str) or not geometry or type(rank) is not int or rank < 1:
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
            cells,
            sequence,
            claimed_score=rank,
            allow_full_cut=True,
            allow_legacy_singletons=True,
            reconstruct_small_children=True,
        )
    except (InvalidReplay, IncompleteReplay, MissingEvidence, InvalidCertificate):
        return Evidence.UNVERIFIED

    # The producer starts one tree per connected component. Dictionary
    # induction is defined only for one component, including the singleton.
    if sum(parent is None for parent in proof.parents.values()) != 1:
        return Evidence.UNVERIFIED
    if rank != connected_rank_floor(cells):
        return Evidence.UPPER_BOUND
    return Evidence.RECONSTRUCTED if proof.reconstructed else Evidence.EXACT


def assess_stored(
    key: str, geometry: str | None, rank: int, sequence: object
) -> tuple[Evidence, list | None]:
    """Read compatibility only. Never infer a frame for a new submission.

    Some old rows have canonical geometry but moves in original coordinates.
    Recover only when all action cells together describe that exact shape.
    One transform must explain the whole log, including all saved children.
    """
    evidence = assess_subgraph(key, geometry, rank, sequence)
    if evidence is Evidence.PROVISIONAL:
        try:
            proof = historical_shape(key, geometry, rank, sequence)
        except ValueError:
            return Evidence.UNVERIFIED, None
        return Evidence.UPPER_BOUND, proof.plain_actions()
    if evidence is not Evidence.UNVERIFIED:
        return evidence, sequence if isinstance(sequence, list) else None

    if not geometry or type(rank) is not int or not 1 <= rank <= 4:
        return Evidence.UNVERIFIED, None
    canonical = reframe_history(key, geometry, sequence, 85)
    if canonical is None:
        return Evidence.UNVERIFIED, None
    evidence = assess_subgraph(key, geometry, rank, canonical)
    if evidence.proves_optimum:
        return Evidence.RECONSTRUCTED, canonical
    return Evidence.UNVERIFIED, None
