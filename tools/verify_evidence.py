"""Reject any candidate with unsupported results. Reads an offline SQLite copy only."""

import argparse
import hashlib
import json
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.models import GridSolution, ShapeRevision, SubgraphDictionary, VerifiedRun
from backend.run_record import record_fields
from backend.services.subgraph_service import checked_shape, revision
from core_engine.profile import PROFILES, RULES
from core_engine.submission import verify_submission
from tools.snapshot import digest, inventory, read_only


def _identity(actions: object) -> bytes:
    # Preserve JSON types (Python considers True equal to 1). Bound memory per proof.
    return hashlib.sha256(json.dumps(actions, sort_keys=True).encode()).digest()


def _remember(bests: dict, key, rank: int, actions: object):
    if key not in bests or rank < bests[key][0]:
        bests[key] = (rank, set())
    if rank == bests[key][0]:
        bests[key][1].add(_identity(actions))


def _match(bests: dict, key, rank: int, actions: object):
    best = bests.pop(key, None)
    if not best or rank != best[0] or _identity(actions) not in best[1]:
        raise ValueError("Cache has no matching verified best")


def verify_evidence(db: Session) -> dict:
    """Check all rows, including losing runs, displaced revisions and both caches."""
    grids: dict = {}
    sources = set()
    for run in db.scalars(select(VerifiedRun)).yield_per(25):
        if run.rules != RULES or run.m < run.n:
            raise ValueError(f"Unknown rules or noncanonical board for run {run.id}")
        result = verify_submission(run.m, run.n, run.cut_sequence, claimed_score=run.rank)
        fields = record_fields(result, run.actor_id, run.role, run.alias)
        if run.fingerprint != fields["fingerprint"]:
            raise ValueError(f"Run fingerprint mismatch for run {run.id}")
        if run.parent_id is not None:
            parent = db.get(VerifiedRun, run.parent_id)
            k = run.prefix_steps
            if (
                not parent
                or parent.id >= run.id
                or (parent.m, parent.n) != (run.m, run.n)
                or not 0 < k < min(len(parent.cut_sequence), len(run.cut_sequence))
                or parent.cut_sequence[:k] != run.cut_sequence[:k]
                or parent.cut_sequence == run.cut_sequence
            ):
                raise ValueError(f"Invalid fork for run {run.id}")
        elif run.prefix_steps:
            raise ValueError(f"Prefix without parent for run {run.id}")
        sources.add("run:" + run.fingerprint)
        _remember(grids, (run.m, run.n, run.actor_id), run.rank, run.cut_sequence)
    for grid in db.scalars(select(GridSolution)).yield_per(25):
        _match(grids, (grid.m, grid.n, grid.solver_name), grid.rank, grid.cut_sequence)
    if grids:
        raise ValueError("Missing personal best")

    shapes: dict = {}
    count = 0
    for row in db.scalars(select(ShapeRevision)).yield_per(100):
        if row.status != "verified" or row.rules != RULES or row.geometry is None:
            raise ValueError(f"Unverified or archived revision {row.id}")
        if row.source.startswith("run:") and row.source not in sources:
            raise ValueError(f"Missing source run for revision {row.id}")
        checked_shape(row.shape_hash, row.geometry, row.rank, row.cuts)
        if (
            row.id
            != revision(
                row.shape_hash, row.geometry, row.rank, row.cuts, row.source, row.contributor
            ).id
        ):
            raise ValueError(f"Revision ID mismatch for {row.id}")
        _remember(shapes, (row.shape_hash, row.geometry), row.rank, row.cuts)
        count += 1
    total = len(shapes)
    for entry in db.scalars(select(SubgraphDictionary)).yield_per(100):
        _match(shapes, (entry.hash, entry.shape_str), entry.best_rank, entry.best_cut_sequence)
        exact = checked_shape(entry.hash, entry.shape_str, entry.best_rank, entry.best_cut_sequence)
        if entry.is_optimal != exact:
            raise ValueError(f"Inconsistent exactness flag for {entry.hash}")
    if shapes:
        raise ValueError("Missing shape best")
    return dict(runs=len(sources), shape_revisions=count, shape_bests=total)


def verify_file(path: Path):
    checksum = digest(path)
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-journal")):
        raise ValueError("Use a closed SQLite snapshot without sidecars")
    tables = inventory(path)["rows"]
    if not {"verified_runs", "shape_revisions"} <= tables.keys():
        raise ValueError("Missing evidence tables")
    engine = create_engine("sqlite://", creator=lambda: read_only(path))
    try:
        with Session(engine) as db:
            counts = verify_evidence(db)
    finally:
        engine.dispose()
    if digest(path) != checksum:
        raise ValueError("File changed during verification")
    return dict(sha256=checksum, rules=RULES, profile=PROFILES[RULES]._asdict(), **counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    print(json.dumps(verify_file(parser.parse_args().snapshot), indent=2))
