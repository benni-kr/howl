"""Persist independently checked shape discoveries in the caller's transaction."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from backend.models import SubgraphDictionary
from core_engine.optimality import Evidence, assess_stored, assess_subgraph
from core_engine.submission import VerifiedSubmission, derive_submission


def update_subgraph_dictionary(
    db: Session, m: int, n: int, cut_sequence: list, solver_name: str
) -> int:
    """Standalone extraction for callers without a claimed root score."""
    result = derive_submission(m, n, cut_sequence, claimed_score=None)
    store_discoveries(db, result, solver_name)
    return result.score


def store_discoveries(db: Session, result: VerifiedSubmission, solver_name: str) -> None:
    ranks_dict = result.discoveries
    if not ranks_dict:
        return
    # Bulk query all existing hashes to avoid N+1 SELECT queries
    hashes = list(ranks_dict.keys())
    existing_entries = (
        db.query(SubgraphDictionary)
        .filter(SubgraphDictionary.hash.in_(hashes))
        .order_by(SubgraphDictionary.hash)
        .with_for_update()
        .all()
    )
    existing_map = {e.hash: e for e in existing_entries}

    for canonical_hash, data in ranks_dict.items():
        rank = data["rank"]
        sequence = data["sequence"]
        shape_str = data["shape_str"]
        evidence = assess_subgraph(canonical_hash, shape_str, rank, sequence)
        if evidence is Evidence.UNVERIFIED:
            raise ValueError("Invalid derived discovery")
        optimal = evidence.proves_optimum
        sub_entry = existing_map.get(canonical_hash)

        if sub_entry is None:
            sub_entry = SubgraphDictionary(
                hash=canonical_hash,
                shape_str=shape_str,
                best_rank=rank,
                best_cut_sequence=sequence,
                is_optimal=optimal,
                discovered_by=solver_name,
                last_updated=datetime.now(timezone.utc),
            )
            db.add(sub_entry)
            continue

        if sub_entry.shape_str not in (None, shape_str):
            raise ValueError("Stored geometry does not match the requested shape")
        if rank < sub_entry.best_rank:
            sub_entry.shape_str = shape_str
            sub_entry.best_rank = rank
            sub_entry.is_optimal = optimal
            sub_entry.best_cut_sequence = sequence
            sub_entry.discovered_by = solver_name
            sub_entry.last_updated = datetime.now(timezone.utc)
        elif rank == sub_entry.best_rank:
            stored, _ = assess_stored(
                canonical_hash, sub_entry.shape_str, rank, sub_entry.best_cut_sequence
            )
            if sub_entry.best_cut_sequence is None or stored is Evidence.UNVERIFIED:
                sub_entry.shape_str = shape_str
                sub_entry.best_cut_sequence = sequence
            # A tied witness can restore evidence without changing credit.
            sub_entry.is_optimal = optimal

    db.flush()
