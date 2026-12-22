"""One revision and best-score policy for both writers. The caller owns the transaction."""

import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import ShapeRevision, SubgraphDictionary
from core_engine.cut_verifier import verify_shape_cuts
from core_engine.hashing import generate_canonical_data
from core_engine.optimality import Evidence, assess_stored
from core_engine.profile import RULES
from core_engine.small_rank import connected_rank_floor
from core_engine.submission import derive_submission


def update_subgraph_dictionary(
    db: Session, m: int, n: int, cut_sequence: list, solver_name: str
) -> int:
    """Standalone extraction for callers without a claimed root score."""
    result = derive_submission(m, n, cut_sequence, claimed_score=None)
    store_shapes(db, result.discoveries, solver_name, "extraction:" + solver_name)
    return result.score


def checked_shape(key: str, geometry: str, rank: int, cuts: object) -> bool:
    """Reject unsupported constructions at every rank. Return proven optimality only."""
    if not isinstance(geometry, str) or len(geometry) > 60_000:
        raise ValueError("Invalid shape geometry")
    cells = frozenset(
        (int(x), int(y)) for x, y in (pair.split(",") for pair in geometry.split("|"))
    )
    proof = verify_shape_cuts(cells, cuts, claimed_score=rank)
    data = generate_canonical_data([{"x": x, "y": y} for x, y in cells])
    if (key, geometry) != (data["hash"], data["shape_str"]) or sum(
        p is None for p in proof.parents.values()
    ) != 1:
        raise ValueError("Invalid standalone geometry")
    return rank <= 4 and rank == connected_rank_floor(cells)


def revision(key, geometry, rank, cuts, source, contributor, *, archived=False):
    rules = "unknown" if archived else RULES
    encoded = json.dumps(
        [rules, key, geometry, rank, cuts, source], sort_keys=True, separators=(",", ":")
    )
    return ShapeRevision(
        id=hashlib.sha256(encoded.encode()).hexdigest(),
        shape_hash=key,
        geometry=geometry,
        rank=rank,
        cuts=cuts,
        source=source,
        contributor=contributor,
        rules=rules,
        status="archived" if archived else "verified",
    )


def store_shapes(db: Session, discoveries: dict[str, dict], name: str, source: str) -> None:
    """Keep every independently verified construction, even when it loses or ties."""
    if not discoveries:
        return
    current = {
        r.hash: r
        for r in db.scalars(
            select(SubgraphDictionary)
            .where(SubgraphDictionary.hash.in_(discoveries.keys()))
            .order_by(SubgraphDictionary.hash)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    revisions = []
    for key in sorted(discoveries):
        data = discoveries[key]
        geometry, rank, cuts = data["shape_str"], data["rank"], data["sequence"]
        optimal = checked_shape(key, geometry, rank, cuts)
        revisions.append(revision(key, geometry, rank, cuts, source, name))
        row = current.get(key)
        if row is None:
            db.add(
                SubgraphDictionary(
                    hash=key,
                    shape_str=geometry,
                    best_rank=rank,
                    best_cut_sequence=cuts,
                    is_optimal=optimal,
                    discovered_by=name,
                )
            )
            continue
        if row.shape_str not in (None, geometry):
            raise ValueError("Stored geometry does not match the requested shape")
        if row.best_rank <= rank:
            stored, _ = assess_stored(key, row.shape_str, row.best_rank, row.best_cut_sequence)
            if stored is not Evidence.UNVERIFIED:
                row.is_optimal = stored.proves_optimum
                continue
        # A lower number with no reproducible witness must not block a verified best.
        # Existing verified revisions already preserve displaced bests. Only a
        # previously untracked legacy value needs a separate archive record.
        prior = select(ShapeRevision.cuts).filter_by(
            shape_hash=key,
            geometry=row.shape_str,
            rank=row.best_rank,
            status="verified",
            rules=RULES,
            contributor=row.discovered_by,
        )
        if not any(
            json.dumps(c, sort_keys=True) == json.dumps(row.best_cut_sequence, sort_keys=True)
            for c in db.scalars(prior)
        ):
            revisions.append(
                revision(
                    key,
                    row.shape_str,
                    row.best_rank,
                    row.best_cut_sequence,
                    "cache:" + str(row.last_updated) + ":" + str(row.discovered_by),
                    row.discovered_by,
                    archived=True,
                )
            )
        if rank != row.best_rank:
            row.discovered_by = name
        row.shape_str = geometry
        row.best_rank = rank
        row.is_optimal = optimal
        row.best_cut_sequence = cuts
        row.last_updated = datetime.now(timezone.utc)
    ids = [r.id for r in revisions]
    existing = set(db.scalars(select(ShapeRevision.id).where(ShapeRevision.id.in_(ids))))
    db.add_all(r for r in revisions if r.id not in existing)
    db.flush()
