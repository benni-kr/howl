import logging
import traceback as _tb
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.models import SubgraphDictionary
from core_engine.optimality import Evidence, assess_stored, assess_subgraph
from core_engine.replay_engine import replay_and_extract_subgraphs

logger = logging.getLogger("howl.submit")


def update_subgraph_dictionary(
    db: Session, m: int, n: int, cut_sequence: list, solver_name: str
) -> int:
    """Replay *cut_sequence* on an m×n grid and upsert discovered subgraph ranks.

    Root scoring still follows historical replay semantics. Individual small
    dictionary entries need standalone evidence before becoming reusable.
    """
    try:
        ranks_dict, root_rank = replay_and_extract_subgraphs(m, n, cut_sequence)
        if root_rank >= 999999:
            raise ValueError("Incomplete sequence: The root graph was not fully solved.")
        if not ranks_dict:
            return root_rank

        logger.info("Replay produced %d subgraph entries for %dx%d", len(ranks_dict), m, n)

        # Bulk query all existing hashes to avoid N+1 SELECT queries
        hashes = list(ranks_dict.keys())
        existing_entries = (
            db.query(SubgraphDictionary).filter(SubgraphDictionary.hash.in_(hashes)).all()
        )
        existing_map = {e.hash: e for e in existing_entries}

        for canonical_hash, data in ranks_dict.items():
            rank = data["rank"]
            sequence = data["sequence"]
            shape_str = data["shape_str"]
            evidence = assess_subgraph(canonical_hash, shape_str, rank, sequence)
            if evidence is Evidence.UNVERIFIED:
                continue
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

        # Flush within the current transaction. The caller must replay after rollback.
        db.flush()

        return root_rank

    except Exception as e:
        # Replay failed: meaning the run is mathematically invalid or corrupted.
        db.rollback()
        logger.error("Subgraph validation failed for %dx%d:\n%s", m, n, _tb.format_exc())
        raise HTTPException(
            status_code=400,
            detail=f"Invalid cut sequence: the replay engine failed to reconstruct the run. ({str(e)})",
        ) from e
