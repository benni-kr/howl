"""Reject any candidate with unsupported results. Reads an offline SQLite copy only."""

import argparse
import json
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.models import SubgraphDictionary, VerifiedRun
from backend.run_record import record_fields
from backend.services.subgraph_service import checked_shape
from core_engine.profile import PROFILES, RULES
from core_engine.submission import verify_submission
from tools.snapshot import digest, inventory, read_only


def verify_evidence(db: Session) -> dict:
    """Replay each personal best and require a checked shape at least as good as each discovery."""
    grids = set()
    required = {}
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
                or parent.alias != run.parent_alias
                or parent.id >= run.id
                or (parent.m, parent.n) != (run.m, run.n)
                or not 0 < k < min(len(parent.cut_sequence), len(run.cut_sequence))
                or parent.cut_sequence[:k] != run.cut_sequence[:k]
                or parent.cut_sequence == run.cut_sequence
            ):
                raise ValueError(f"Invalid fork for run {run.id}")
        elif run.prefix_steps or run.parent_alias is not None:
            if not run.parent_alias or not 0 < run.prefix_steps < len(run.cut_sequence):
                raise ValueError(f"Invalid retired parent metadata for run {run.id}")
        key = (run.m, run.n, run.actor_id)
        if key in grids:
            raise ValueError(f"Duplicate personal best for run {run.id}")
        grids.add(key)
        for shape, item in result.discoveries.items():
            identity = (shape, item["shape_str"])
            required[identity] = min(item["rank"], required.get(identity, item["rank"]))

    count = 0
    for entry in db.scalars(select(SubgraphDictionary)).yield_per(100):
        count += 1
        limit = required.pop((entry.hash, entry.shape_str), None)
        if limit is not None and entry.best_rank > limit:
            raise ValueError(f"Missed better discovery for {entry.hash}")
        exact = checked_shape(entry.hash, entry.shape_str, entry.best_rank, entry.best_cut_sequence)
        if entry.is_optimal != exact:
            raise ValueError(f"Inconsistent exactness flag for {entry.hash}")
    if required:
        raise ValueError("Missing discovery from a retained replay")
    return dict(runs=len(grids), shape_bests=count)


def verify_file(path: Path):
    checksum = digest(path)
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-journal")):
        raise ValueError("Use a closed SQLite snapshot without sidecars")
    tables = inventory(path)["rows"]
    if "verified_runs" not in tables or {"grid_solutions", "shape_revisions"} & tables.keys():
        raise ValueError("Expected a clean best-only database")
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
