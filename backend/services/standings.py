"""One definition of eligible runs, personal bests and deterministic tie order."""

import time
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models import CreditDecision, LoginSession, Player
from backend.models import VerifiedRun as Run
from backend.schemas import SolutionResponse
from core_engine.profile import RULES

Filter = Literal["all", "humans", "ai"]
ORDER = (Run.rank, Run.created_at, Run.id)


def eligible():
    live_guest = select(LoginSession.actor_id).where(
        LoginSession.role == "guest", LoginSession.expires_at > time.time()
    )
    latest = select(func.max(CreditDecision.id)).group_by(CreditDecision.actor_id)
    held = select(CreditDecision.actor_id).where(
        CreditDecision.id.in_(latest), CreditDecision.held.is_(True)
    )
    return (
        Run.parent_id.is_(None)
        & (Run.prefix_steps == 0)
        & ~Run.actor_id.in_(held)
        & ((Run.role == "player") | ((Run.role == "guest") & Run.actor_id.in_(live_guest)))
    )


def best_runs(
    db: Session,
    solver_type: Filter = "all",
    *,
    competition: bool = False,
    square_only: bool = False,
    board: tuple[int, int] | None = None,
):
    """Filter before ranking. One contribution per actor and canonical board."""
    query = (
        db.query(Run, func.coalesce(Player.alias, Run.alias).label("name"))
        .outerjoin(Player, Player.id == Run.actor_id)
        .filter(Run.rules == RULES)
    )
    if competition:
        query = query.filter(eligible())
    if solver_type == "humans":
        query = query.filter(Run.role.in_(("player", "guest", "admin")))
    elif solver_type == "ai":
        query = query.filter(Run.role == "evaluator")
    if square_only:
        query = query.filter(Run.m == Run.n)
    if board:
        query = query.filter(Run.m == max(board), Run.n == min(board))
    return query.order_by(Run.m, Run.n, *ORDER)


def present(db: Session, run: Run, name: str | None = None) -> SolutionResponse:
    if name is None and run.role == "player":
        name = db.scalar(select(Player.alias).where(Player.id == run.actor_id))
    return SolutionResponse(
        id=run.id,
        m=run.m,
        n=run.n,
        rank=run.rank,
        solver_name=name or run.alias,
        cut_sequence=run.cut_sequence,
        source=run.role,
        assisted=run.assisted,
        parent_id=run.parent_id,
        parent_alias=run.parent_alias,
        prefix_steps=run.prefix_steps,
        submitted_as=run.alias,
    )
