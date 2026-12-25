"""One best-score policy for both writers. The caller owns the transaction."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from backend.models import SubgraphDictionary
from core_engine.cut_verifier import verify_shape_cuts
from core_engine.hashing import generate_canonical_data
from core_engine.optimality import Evidence, assess_stored
from core_engine.small_rank import connected_rank_floor
from core_engine.submission import derive_submission


def update_subgraph_dictionary(
    db: Session, m: int, n: int, cut_sequence: list, solver_name: str
) -> int:
    """Standalone extraction for callers without a claimed root score."""
    result = derive_submission(m, n, cut_sequence, claimed_score=None)
    store_shapes(db, result.discoveries, solver_name)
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


def store_shapes(db: Session, discoveries: dict[str, dict], name: str) -> None:
    """Check all submitted discoveries. Keep the first verified proof at the lowest rank."""
    if not discoveries:
        return
    candidates = {}
    for key in sorted(discoveries):
        data = discoveries[key]
        geometry, rank, cuts = data["shape_str"], data["rank"], data["sequence"]
        candidates[key] = dict(
            hash=key,
            shape_str=geometry,
            best_rank=rank,
            best_cut_sequence=cuts,
            is_optimal=checked_shape(key, geometry, rank, cuts),
            discovered_by=data.get("contributor", name),
        )

    # A row lock cannot lock a shape that does not exist yet. Insert candidate
    # proofs in hash order and let the unique key arbitrate concurrent first
    # discoveries. Then lock the resulting rows and compare verified evidence.
    # PostgreSQL waits for competing inserts here without aborting the transaction.
    known = set(
        db.scalars(select(SubgraphDictionary.hash).where(SubgraphDictionary.hash.in_(candidates)))
    )
    missing = [row for key, row in candidates.items() if key not in known]
    inserted = set()
    if missing:
        dialect = sqlite if db.get_bind().dialect.name == "sqlite" else postgresql
        statement = (
            dialect.insert(SubgraphDictionary)
            .on_conflict_do_nothing(index_elements=[SubgraphDictionary.hash])
            .returning(SubgraphDictionary.hash)
        )
        inserted = set(db.scalars(statement, missing, execution_options={"render_nulls": True}))

    current = {
        r.hash: r
        for r in db.scalars(
            select(SubgraphDictionary)
            .where(SubgraphDictionary.hash.in_(candidates))
            .order_by(SubgraphDictionary.hash)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    for key, candidate in candidates.items():
        if key in inserted:
            continue
        row = current[key]
        geometry, rank, cuts = (
            candidate["shape_str"],
            candidate["best_rank"],
            candidate["best_cut_sequence"],
        )
        if row.shape_str not in (None, geometry):
            raise ValueError("Stored geometry does not match the requested shape")
        if row.best_rank <= rank:
            stored, _ = assess_stored(key, row.shape_str, row.best_rank, row.best_cut_sequence)
            if stored is not Evidence.UNVERIFIED:
                row.is_optimal = stored.proves_optimum
                continue
        if rank != row.best_rank:
            row.discovered_by = candidate["discovered_by"]
        row.shape_str = geometry
        row.best_rank = rank
        row.is_optimal = candidate["is_optimal"]
        row.best_cut_sequence = cuts
        row.last_updated = datetime.now(timezone.utc)
    db.flush()
