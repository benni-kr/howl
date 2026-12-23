"""Common fields for the API and offline AlphaWolf writer. No API startup side effects."""

import hashlib
import json

from sqlalchemy import delete, text, update
from sqlalchemy.orm import Session

from backend.models import VerifiedRun
from backend.services.subgraph_service import store_shapes
from core_engine.profile import RULES
from core_engine.submission import VerifiedSubmission


def uses_shortcuts(actions: list) -> bool:
    """Describe the replay, without inferring how the author found the solution."""
    return any(action["t"] != "c" for action in actions)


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
        assisted=uses_shortcuts(result.actions),
        parent_id=parent_id,
        prefix_steps=prefix_steps,
    )


def begin_write(db: Session) -> None:
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))


def publish_run(
    db: Session, result: VerifiedSubmission, fields: dict, contributor: str
) -> tuple[VerifiedRun, bool]:
    """Save discoveries even on a tie or loss. Replace only on strict improvement."""
    # Lock shared shapes in hash order before the grid. Even losing plays can improve a shape.
    store_shapes(db, result.discoveries, contributor)
    current = (
        db.query(VerifiedRun)
        .filter_by(m=result.m, n=result.n, actor_id=fields["actor_id"])
        .with_for_update()
        .populate_existing()
        .one_or_none()
    )
    if current is not None:
        if current.rules != RULES:
            raise ValueError("Conflicting verification profile")
        if current.fingerprint == fields["fingerprint"] and (
            current.rank != result.score
            or (current.parent_id, current.prefix_steps)
            != (fields["parent_id"], fields["prefix_steps"])
        ):
            raise ValueError("Conflicting attribution or rank")
    if current is not None and current.rank <= result.score:
        return current, False

    fields = fields.copy()
    if fields["parent_id"] is not None:
        parent = db.get(
            VerifiedRun, fields["parent_id"], with_for_update=True, populate_existing=True
        )
        if parent is None:
            raise ValueError("Parent replay is no longer available")
        fields["parent_alias"] = parent.alias
        if parent is current:
            fields["parent_id"] = None
    if current is not None:
        # Forks have full proofs. Preserve their credit and fork status without
        # keeping an obsolete replay or pointing old links at different moves.
        db.execute(
            update(VerifiedRun).where(VerifiedRun.parent_id == current.id).values(parent_id=None)
        )
        db.execute(delete(VerifiedRun).where(VerifiedRun.id == current.id))
    run = VerifiedRun(**fields)
    db.add(run)
    db.flush()
    return run, True
