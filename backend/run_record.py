"""Common fields for the API and offline AlphaWolf writer. No API startup side effects."""

import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.models import GridSolution, VerifiedRun
from backend.services.subgraph_service import store_shapes
from core_engine.profile import RULES
from core_engine.submission import VerifiedSubmission


def record_fields(
    result: VerifiedSubmission,
    actor_id: str,
    role: str,
    alias: str,
    parent_id: int | None = None,
    prefix_steps: int = 0,
) -> dict:
    # Parent metadata cannot be stripped on retry to claim a fork as an original.
    key = json.dumps(
        [actor_id, result.m, result.n, result.actions], sort_keys=True, separators=(",", ":")
    )
    return dict(
        actor_id=actor_id,
        role=role,
        alias=alias,
        m=result.m,
        n=result.n,
        rank=result.score,
        fingerprint=hashlib.sha256(key.encode()).hexdigest(),
        rules=RULES,
        cut_sequence=result.actions,
        assisted=any(action["t"] != "c" for action in result.actions),
        parent_id=parent_id,
        prefix_steps=prefix_steps,
    )


def begin_write(db: Session) -> None:
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))


def publish_run(
    db: Session, result: VerifiedSubmission, fields: dict, contributor: str
) -> tuple[VerifiedRun, bool]:
    """Stage a run, its independent discoveries and compatibility best in one transaction."""
    actor_id = fields["actor_id"]
    existing = (
        db.query(GridSolution)
        .filter_by(m=result.m, n=result.n, solver_name=actor_id)
        .with_for_update()
        .first()
    )
    run = db.query(VerifiedRun).filter_by(fingerprint=fields["fingerprint"]).first()
    if run is None:
        run = VerifiedRun(**fields)
        db.add(run)
        db.flush()
    elif run.rules != RULES or run.rank != result.score:
        raise ValueError("Conflicting verification profile or rank")
    elif (run.parent_id, run.prefix_steps) != (fields["parent_id"], fields["prefix_steps"]):
        raise ValueError("Conflicting attribution")
    store_shapes(db, result.discoveries, contributor, "run:" + run.fingerprint)
    updated = existing is None or result.score < existing.rank
    if existing is None:
        db.add(
            GridSolution(
                m=result.m,
                n=result.n,
                rank=result.score,
                solver_name=actor_id,
                cut_sequence=result.actions,
            )
        )
    elif updated:
        existing.rank = result.score
        existing.cut_sequence = result.actions
        existing.created_at = datetime.now(timezone.utc)
    db.flush()
    return run, updated
