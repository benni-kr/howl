"""Exchange checked AlphaWolf bests and standalone shapes with the hosted API database."""

import argparse
import os
import re
from collections import Counter
from pathlib import Path

from sqlalchemy import create_engine, inspect, select
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import Session

from backend.models import Base
from backend.models import SubgraphDictionary as Shape
from backend.models import VerifiedRun as Run
from backend.run_record import begin_write, publish_run, record_fields
from backend.services.subgraph_service import checked_shape, store_shapes
from backend.storage import application_engine
from core_engine.profile import RULES
from core_engine.submission import verify_submission

TABLES = [Base.metadata.tables[t.__tablename__] for t in (Run, Shape)]


def worker_engine(path: Path, *, initialize: bool) -> Engine:
    """A worker file contains no accounts, sessions, API test users or old scores."""
    if initialize:
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        with path.open("xb"):
            pass
    elif not path.is_file():
        raise ValueError("Missing worker database. Initialize it with pull --apply.")
    engine = create_engine(URL.create("sqlite", database=str(path)))
    try:
        if initialize:
            Base.metadata.create_all(engine, tables=TABLES)
        if set(inspect(engine).get_table_names()) != {t.name for t in TABLES}:
            raise ValueError("Use a dedicated AlphaWolf SQLite file")
        return engine
    except Exception:
        engine.dispose()
        raise


def _shapes(source: Session, target: Session, apply: bool, publishing: bool) -> int:
    # Compare small keys first. Transfer proof JSON only for missing or improved shapes.
    ranks = dict(target.execute(select(Shape.hash, Shape.best_rank)).tuples().all())
    keys = sorted(
        key
        for key, rank in source.execute(select(Shape.hash, Shape.best_rank))
        if key not in ranks or rank < ranks[key]
    )
    for start in range(0, len(keys), 250):
        batch = {}
        for row in source.scalars(select(Shape).where(Shape.hash.in_(keys[start : start + 250]))):
            if not apply:
                checked_shape(row.hash, row.shape_str, row.best_rank, row.best_cut_sequence)
                continue
            batch[row.hash] = dict(
                shape_str=row.shape_str,
                rank=row.best_rank,
                sequence=row.best_cut_sequence,
                contributor="computer" if publishing else row.discovered_by,
            )
        if batch:
            store_shapes(target, batch, "computer")
    return len(keys)


def exchange(source: Session, target: Session, *, publishing: bool, apply: bool) -> dict:
    """Call inside a single destination transaction. Never transfer human records."""
    if apply:
        begin_write(target)
    counts = Counter(grids=0, shapes=0)
    if (
        publishing
        and source.scalar(select(Run.id).where(Run.role != "evaluator").limit(1)) is not None
    ):
        raise ValueError("Worker file contains non-evaluator scores")
    counts["shapes"] = _shapes(source, target, apply, publishing)
    ranks = {
        (a, m, n): r
        for a, m, n, r in target.execute(
            select(Run.actor_id, Run.m, Run.n, Run.rank).where(Run.role == "evaluator")
        )
    }
    query = select(Run).where(Run.role == "evaluator")
    if not publishing:
        query = query.where(Run.actor_id.startswith("ai:"))
    for row in source.scalars(query.order_by(Run.actor_id, Run.m, Run.n)).yield_per(20):
        if (
            row.rules != RULES
            or row.m < row.n
            or row.parent_id is not None
            or row.prefix_steps
            or row.parent_alias is not None
            or not re.fullmatch(r"ai:[A-Za-z0-9_.-]{1,64}", row.actor_id)
        ):
            raise ValueError("Invalid worker identity, fork or rules")
        if ranks.get((row.actor_id, row.m, row.n), row.rank + 1) <= row.rank:
            continue
        name = row.actor_id.removeprefix("ai:")
        result = verify_submission(row.m, row.n, row.cut_sequence, claimed_score=row.rank)
        fields = record_fields(result, row.actor_id, "evaluator", "AI · " + name)
        if fields["fingerprint"] != row.fingerprint:
            raise ValueError("Worker replay fingerprint mismatch")
        if apply:
            _, updated = publish_run(target, result, fields, "computer")
            if not updated:
                continue
        counts["grids"] += 1
    return dict(counts)


def transfer(remote: Engine, path: Path, *, publishing: bool, apply: bool) -> dict:
    if not publishing and not path.exists() and not apply:
        local = create_engine("sqlite://")
        Base.metadata.create_all(local, tables=TABLES)
    else:
        local = worker_engine(path, initialize=not publishing and apply and not path.exists())
    src, dst = (local, remote) if publishing else (remote, local)
    try:
        with Session(src) as source, Session(dst) as target, target.begin():
            if src.dialect.name == "postgresql":
                source.connection(
                    execution_options={
                        "isolation_level": "REPEATABLE READ",
                        "postgresql_readonly": True,
                    }
                )
            else:
                source.connection().exec_driver_sql("BEGIN")
            return exchange(source, target, publishing=publishing, apply=apply)
    finally:
        local.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("direction", choices=["pull", "publish"])
    parser.add_argument("file", type=Path)
    parser.add_argument(
        "--apply", action="store_true", help="Commit verified improvements. Default is read-only."
    )
    args = parser.parse_args()
    url = os.getenv("HOWL_POSTGRES_URL", "")
    if not url.startswith(("postgresql://", "postgres://")):
        parser.error("Set HOWL_POSTGRES_URL privately to the hosted PostgreSQL database.")
    try:
        remote = application_engine(url)
        try:
            print(
                "Committed" if args.apply else "Preview",
                transfer(
                    remote, args.file, publishing=args.direction == "publish", apply=args.apply
                ),
            )
        finally:
            remote.dispose()
    except Exception as exc:
        parser.exit(
            1, f"Transfer failed ({type(exc).__name__}). Check schema, connection and proofs.\n"
        )


if __name__ == "__main__":
    main()
