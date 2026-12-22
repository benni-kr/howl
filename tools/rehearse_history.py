"""Rebuild a research preview from a pre-account SQLite snapshot. No live apply mode."""

import argparse
import json
import sqlite3
from collections import Counter
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from backend.models import Base, ShapeRevision, SubgraphDictionary, VerifiedRun
from backend.run_record import publish_run, record_fields
from backend.services.standings import best_runs
from backend.services.subgraph_service import RULES, checked_shape, store_shapes
from core_engine.cut_verifier import BudgetExceeded, IncompleteReplay, MissingEvidence
from core_engine.history import classify, historical_grid, historical_shape
from core_engine.optimality import decode_sequence
from core_engine.recovery import Library, Witness, recover_grid, recover_shape
from core_engine.submission import verify_submission
from tools.snapshot import digest, inventory, read_only, restore

SEED = Path(__file__).resolve().parents[1] / "backend/scripts/seed.sql"
SHAPES = """SELECT hash,shape_str,best_rank,best_cut_sequence FROM subgraph_dictionary
ORDER BY length(shape_str)-length(replace(shape_str,'|','')),hash"""
GRIDS = """SELECT id,m,n,rank,cut_sequence FROM grid_solutions
ORDER BY max(m,n),min(m,n),rank,id"""


def seed_library() -> Library:
    """Only execute the tracked seed. Each witness must pass current rules."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("""CREATE TABLE subgraph_dictionary(hash TEXT PRIMARY KEY,shape_str TEXT,
            best_rank INTEGER,best_cut_sequence JSON,is_optimal INTEGER,discovered_by TEXT,last_updated TEXT)""")
        db.executescript(SEED.read_text().replace("::json", ""))
        result = {}
        for key, text, rank, raw in db.execute(SHAPES):
            cuts = json.loads(raw)
            if not checked_shape(key, text, rank, cuts):
                raise ValueError(f"Unproven seed optimality for {key}")
            result[key, text, rank] = Witness("seed:" + key, cuts)
        return result


def inspect_row(
    record: dict, args: tuple[object, object, object, object], library: Library
) -> list | None:
    grid = record["kind"] == "grid"
    record["before"] = classify(historical_grid if grid else historical_shape, *args)
    deps: list[dict] = []
    record["dependencies"] = deps
    try:
        cuts = (recover_grid if grid else recover_shape)(*args, library, deps)
    except ValueError as exc:
        record["reason"] = str(exc)
        # Missing inputs and resource limits cannot establish that the rank is false.
        pending = isinstance(exc, (MissingEvidence, IncompleteReplay, BudgetExceeded))
        record["status"] = "unresolved" if pending else "invalid"
        return None
    record["status"] = "recovered" if deps else "verified"
    return cuts


def _inputs(
    original: sqlite3.Connection, old_best: dict
) -> Iterator[tuple[dict, tuple[object, object, object, object]]]:
    for key, text, rank, raw in original.execute(SHAPES):
        yield (
            dict(kind="shape", source="shape:" + key, rank=rank),
            (key, text, rank, decode_sequence(raw)),
        )

    for index, m, n, rank, raw in original.execute(GRIDS):
        board = (max(m, n), min(m, n))
        best = old_best.setdefault(board, rank)
        yield (
            dict(
                kind="grid", source=f"grid:{index}", rank=rank, board=board, held_best=best == rank
            ),
            (m, n, rank, decode_sequence(raw)),
        )


def _publish(db: Session, row: dict, args: tuple, cuts: list, source: str, library: Library):
    identifier = row["source"]
    first, second, rank, moves = args
    if row["kind"] == "shape":
        data = {"rank": rank, "shape_str": second, "sequence": cuts}
        store_shapes(db, {first: data}, "History · " + row["status"], source + identifier)
        library.setdefault((first, second, rank), Witness(identifier, cuts))
        return
    result = verify_submission(first, second, cuts, claimed_score=rank)
    role = "reconstruction" if row["status"] == "recovered" else "import"
    name = f"{role.capitalize()} #{identifier.split(':')[1]}"
    fields = record_fields(result, source + identifier, role, name)
    fields["assisted"] = any(a.get("t") != "c" for a in moves)
    run, _ = publish_run(db, result, fields, name)
    row["run_id"] = run.id
    # Only independently checked, already published discoveries can unblock
    # another record. An unresolved row cannot support itself or form a cycle.
    for key, data in result.discoveries.items():
        library.setdefault(
            (key, data["shape_str"], data["rank"]), Witness(identifier, data["sequence"])
        )


def stage(db: Session, original: sqlite3.Connection, library: Library, source: str, report):
    stats = {"shapes": Counter(), "grids": Counter()}
    old_best = {}

    def write(row):
        stats[row["kind"] + "s"][row["status"]] += 1
        report.write(json.dumps(row, sort_keys=True) + "\n")

    # Wait only for a currently missing proof. Retry once a newly checked
    # witness matches its exact geometry and score, even from a later grid.
    pending = {}
    queue = _inputs(original, old_best)
    attempt = 0
    while True:
        attempt += 1
        for row, args in queue:
            row["pass"] = attempt
            row.pop("reason", None)
            cuts = inspect_row(row, args, library)
            if cuts is not None:
                _publish(db, row, args, cuts, source, library)
            elif row["dependencies"] and "waiting_for" in row["dependencies"][-1]:
                missing = row["dependencies"][-1]
                identity = (missing["shape"], missing["waiting_for"], missing["rank"])
                pending.setdefault(identity, []).append((row, args))
                continue
            write(row)
        ready = [key for key in pending if key in library]
        if not ready:
            break
        queue = iter([item for key in ready for item in pending.pop(key)])
    for group in pending.values():
        for row, _ in group:
            write(row)
    return stats, old_best


def recheck(db: Session) -> dict:
    """Reopen persisted evidence without the historical dictionary or recovery search."""
    counts = Counter()
    for row in db.scalars(select(ShapeRevision).filter_by(status="verified")).yield_per(100):
        if row.rules != RULES or row.geometry is None:
            raise ValueError("Unknown evidence profile")
        checked_shape(row.shape_hash, row.geometry, row.rank, row.cuts)
        counts["shape_revisions"] += 1
    for entry in db.scalars(select(SubgraphDictionary)).yield_per(100):
        exact = checked_shape(entry.hash, entry.shape_str, entry.best_rank, entry.best_cut_sequence)
        if entry.is_optimal != exact:
            raise ValueError("Inconsistent exactness flag")
        counts["shape_bests"] += 1
    for run in db.scalars(select(VerifiedRun)).yield_per(25):
        if run.rules != RULES:
            raise ValueError("Unknown replay profile")
        verify_submission(run.m, run.n, run.cut_sequence, claimed_score=run.rank)
        counts["runs"] += 1
    if best_runs(db, competition=True).first():
        raise ValueError("Historical credit entered competition")
    return dict(counts)


def rehearse(folder: Path, output: Path) -> dict:
    """Require a manifest and an unused directory. Write completion metadata last."""
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    # SQLite backup may update its version bytes. Source identities belong
    # to the manifest-verified snapshot, not the local SQLite implementation.
    snapshot_checksum = digest(folder / "howl.db")
    before = output / "original.db"
    meta = restore(folder, before)
    before.chmod(0o400)
    if any(
        meta["rows"].get(table, 0)
        for table in (
            "verified_runs",
            "shape_revisions",
            "players",
            "login_sessions",
            "credit_decisions",
            "reserved_aliases",
        )
    ):
        raise ValueError("Expected a pre-account snapshot, never re-import a live cache")
    checksum = digest(before)
    preview = output / "preview.db"
    engine = create_engine(URL.create("sqlite", database=str(preview)))
    try:
        Base.metadata.create_all(engine)
        library = seed_library()
        seeds = len(library)
        with (
            closing(read_only(before)) as original,
            Session(engine) as db,
            db.begin(),
            (output / "records.jsonl").open("x") as report,
        ):
            stats, old = stage(db, original, library, "snapshot:" + snapshot_checksum + ":", report)
        with Session(engine) as db:
            checks = recheck(db)
            new = {}
            for run, _ in best_runs(db):
                new.setdefault((run.m, run.n), run.rank)
    finally:
        engine.dispose()
    preview.chmod(0o400)
    inventory(preview)
    changes = Counter()
    with (output / "boards.jsonl").open("x") as report:
        for board, previous in sorted(old.items()):
            current = new.get(board)
            result = "withheld" if current is None else "same" if current == previous else "changed"
            changes[result] += 1
            report.write(
                json.dumps(dict(board=board, before=previous, after=current, status=result)) + "\n"
            )
    rollback = output / "rollback.db"
    restore(folder, rollback)
    rollback.chmod(0o400)
    if (
        digest(folder / "howl.db") != snapshot_checksum
        or digest(before) != checksum
        or digest(rollback) != checksum
    ):
        raise ValueError("Restore or original changed during rehearsal")
    summary = dict(
        rules=RULES,
        seed_sha256=digest(SEED),
        records_sha256=digest(output / "records.jsonl"),
        boards_sha256=digest(output / "boards.jsonl"),
        restored_sha256=checksum,
        preview_sha256=digest(preview),
        snapshot_sha256=snapshot_checksum,
        seed_proofs=seeds,
        **stats,
        boards=changes,
        rechecked=checks,
    )
    (output / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(rehearse(args.snapshot, args.output), indent=2, sort_keys=True))
