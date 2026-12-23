"""One-time load of reviewed scores and reports into a NEW PostgreSQL schema."""

import argparse
import os
import re
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from backend import storage
from backend.models import Base, Issue, Player, SubgraphDictionary, VerifiedRun
from backend.names import player_name
from backend.run_record import uses_shortcuts
from backend.schemas import IssueCreate, IssueResponse, PlayerRequest
from tools.snapshot import digest, read_only
from tools.verify_evidence import verify_evidence, verify_file


def check_attribution(db: Session) -> int:
    """This input is a reviewed launch dataset, never a general account backup."""
    names = {}
    for player in db.scalars(select(Player)):
        alias = player_name(PlayerRequest(username=player.alias).username)
        if (
            alias != player.alias
            or player.login != alias.lower()
            or not re.fullmatch("player:[a-f0-9]{32}", player.id)
        ):
            raise ValueError("Invalid player")
        names[player.id] = alias
    used = set()
    for run in db.scalars(select(VerifiedRun)).yield_per(25):
        if run.assisted != uses_shortcuts(run.cut_sequence):
            raise ValueError("Inconsistent shortcut label")
        if run.parent_id is not None or run.parent_alias is not None or run.prefix_steps:
            raise ValueError("Unexpected fork in initial scores")
        if run.role == "player" and names.get(run.actor_id) == run.alias:
            used.add(run.actor_id)
        elif run.role == "evaluator" and re.fullmatch(r"ai:alphawolf[0-9.]*", run.actor_id):
            if run.alias != "AI · " + run.actor_id[3:]:
                raise ValueError("Mismatched AlphaWolf version")
        elif (run.role, run.actor_id, run.alias, run.m, run.n, run.rank) != (
            "system",
            "system:god",
            "god",
            1,
            1,
            1,
        ):
            raise ValueError("Unexpected score attribution")
    if not used or used != names.keys():
        raise ValueError("Expected reviewed players with scores")
    allowed = {*names.values(), "computer", None}
    if any(
        alias not in allowed
        for alias in db.scalars(select(SubgraphDictionary.discovered_by).distinct())
    ):
        raise ValueError("Unexpected shape attribution")
    return len(used)


def check_issues(db: Session) -> int:
    """Only carry forward individually reviewed, unresolved community reports."""
    count = 0
    for issue in db.scalars(select(Issue)):
        IssueResponse.model_validate(issue)
        IssueCreate.model_validate(
            dict(
                type=issue.type,
                description=issue.description,
                influenced_runs=issue.influenced_runs,
            )
        )
        if issue.status not in {"open", "in_progress"} or not issue.created_by.strip():
            raise ValueError("Expected reviewed unresolved issue")
        # Replay IDs change during migration. The operator must resolve old references
        # before including a report in this snapshot.
        if issue.influenced_runs:
            raise ValueError("Resolve legacy replay references before importing issues")
        count += 1
    return count


def stage(path: Path, expected: str, target: Engine) -> dict:
    """Allocate new replay IDs in source order so the PostgreSQL sequence stays valid."""
    # SQLAlchemy may add an internal alias for the default schema on first use.
    # A retry is safe only when every mapping still resolves to our private schema.
    mapping = target.get_execution_options().get("schema_translate_map") or {}
    if (
        target.dialect.name != "postgresql"
        or mapping.get(None) != storage.APP_SCHEMA
        or any(schema != storage.APP_SCHEMA for schema in mapping.values())
    ):
        raise ValueError("Expected an isolated PostgreSQL application schema")
    if digest(path) != expected or any(
        Path(str(path) + ext).exists() for ext in ("-wal", "-journal")
    ):
        raise ValueError("Expected a closed, reviewed snapshot")
    source = create_engine("sqlite://", creator=lambda: read_only(path))
    try:
        with source.connect() as src, target.begin() as dst:
            src.exec_driver_sql("BEGIN")
            dst.execute(CreateSchema(storage.APP_SCHEMA))
            Base.metadata.create_all(dst, checkfirst=False)
            for model in (Player, VerifiedRun, SubgraphDictionary, Issue):
                table = Base.metadata.tables[model.__tablename__]
                columns = [
                    c
                    for c in table.columns
                    if not (model in (VerifiedRun, Issue) and c.name == "id")
                ]
                query = select(*columns).order_by(*table.primary_key.columns)
                for batch in src.execute(query).mappings().partitions(100):
                    dst.execute(table.insert(), [dict(row) for row in batch])
            with Session(bind=dst) as db:
                counts = dict(
                    players=check_attribution(db), issues=check_issues(db), **verify_evidence(db)
                )
            if digest(path) != expected:
                raise ValueError("Snapshot changed")
            return counts
    finally:
        source.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument(
        "--apply",
        metavar="REVIEWED_SHA256",
        help="Require the exact preview digest. Default is offline verification.",
    )
    args = parser.parse_args()
    if args.apply is None:
        report = verify_file(args.snapshot)
        source = create_engine("sqlite://", creator=lambda: read_only(args.snapshot))
        try:
            with Session(source) as db:
                print(dict(players=check_attribution(db), issues=check_issues(db), **report))
        finally:
            source.dispose()
        return
    try:
        target = storage.application_engine(os.environ["HOWL_POSTGRES_URL"])
        try:
            print(stage(args.snapshot, args.apply, target))
        finally:
            target.dispose()
    except Exception as exc:
        parser.exit(
            1,
            f"Staging failed ({type(exc).__name__}). Check the snapshot, connection and schema.\n",
        )


if __name__ == "__main__":
    main()
