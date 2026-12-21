"""Historical compatibility on explicit copies. Never promote or repair records here."""

from enum import StrEnum

from core_engine.cut_verifier import (
    IncompleteReplay,
    InvalidReplay,
    MissingEvidence,
    VerifiedCuts,
    verify_shape_cuts,
)
from core_engine.hashing import generate_canonical_data
from core_engine.optimality import reframe_history
from core_engine.submission import derive_submission


class Outcome(StrEnum):
    VERIFIED = "verified"
    INCOMPLETE = "incomplete"
    INVALID = "invalid"
    UNVERIFIABLE = "unverifiable"


def _compact(moves: object) -> list:
    if not isinstance(moves, list) or any(isinstance(a, dict) and "type" in a for a in moves):
        raise MissingEvidence("Missing or unsupported historical recording")
    return moves


def historical_grid(m: int, n: int, rank: int, moves: object) -> VerifiedCuts:
    if type(rank) is not int:
        raise InvalidReplay("Invalid historical rank")
    return derive_submission(
        m, n, _compact(moves), claimed_score=rank, legacy_singletons=True, historical=True
    ).certificate


def historical_shape(key: str, geometry: str | None, rank: int, moves: object) -> VerifiedCuts:
    if not geometry or not isinstance(geometry, str):
        raise MissingEvidence("Missing geometry")
    if len(geometry) > 60_000:
        raise InvalidReplay("Invalid geometry length")
    cells = frozenset(
        (int(x), int(y)) for x, y in (pair.split(",") for pair in geometry.split("|"))
    )
    if any(not (0 <= x < 100 and 0 <= y < 100) for x, y in cells):
        raise InvalidReplay("Invalid stored coordinate")
    data = generate_canonical_data([{"x": x, "y": y} for x, y in cells])
    if (data["hash"], data["shape_str"]) != (key, geometry):
        raise MissingEvidence("Could not establish canonical geometry")
    actions = _compact(moves)
    outside = any(
        tuple(pair) not in cells
        for action in actions
        if isinstance(action, dict) and isinstance(action.get("v"), list)
        for pair in action["v"]
        if isinstance(pair, list) and len(pair) == 2 and all(type(i) is int for i in pair)
    )
    if outside:
        recovered = reframe_history(key, geometry, actions, len(cells))
        if recovered is None:
            raise MissingEvidence("Could not establish one frame for the whole recording")
        actions = recovered
    proof = verify_shape_cuts(
        cells,
        actions,
        claimed_score=rank,
        allow_full_cut=True,
        allow_legacy_singletons=True,
        reconstruct_small_children=True,
    )
    if sum(parent is None for parent in proof.parents.values()) != 1:
        raise InvalidReplay("Expected a single connected shape")
    return proof


def classify(check, *args) -> Outcome:
    """Report the first decisive result under this historical profile."""
    try:
        check(*args)
    except IncompleteReplay:
        return Outcome.INCOMPLETE
    except MissingEvidence:
        return Outcome.UNVERIFIABLE
    except ValueError:
        return Outcome.INVALID
    return Outcome.VERIFIED
