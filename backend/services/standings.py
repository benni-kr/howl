"""One definition of eligible runs, personal bests and deterministic tie order."""

import time
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models import CreditDecision, LoginSession, Player
from backend.models import VerifiedRun as Run
from backend.schemas import SolutionResponse
from backend.services.subgraph_service import RULES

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
    numbered = select(
        Run.id,
        func.row_number()
        .over(partition_by=(Run.m, Run.n, Run.actor_id), order_by=ORDER)
        .label("place"),
    ).where(Run.rules == RULES)
    if competition:
        numbered = numbered.where(eligible())
    if solver_type == "humans":
        numbered = numbered.where(Run.role.in_(("player", "guest", "admin")))
    elif solver_type == "ai":
        numbered = numbered.where(Run.role == "evaluator")
    if square_only:
        numbered = numbered.where(Run.m == Run.n)
    if board:
        numbered = numbered.where(Run.m == max(board), Run.n == min(board))
    ranked = numbered.subquery()
    return (
        db.query(Run, func.coalesce(Player.alias, Run.alias).label("name"))
        .join(ranked, Run.id == ranked.c.id)
        .outerjoin(Player, Player.id == Run.actor_id)
        .filter(ranked.c.place == 1)
        .order_by(Run.m, Run.n, *ORDER)
    )


def present(db: Session, run: Run, name: str | None = None) -> SolutionResponse:
    if name is None and run.role == "player":
        name = db.scalar(select(Player.alias).where(Player.id == run.actor_id))
    parent = db.get(Run, run.parent_id) if run.parent_id else None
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
        parent_alias=parent.alias if parent else None,
        prefix_steps=run.prefix_steps,
        submitted_as=run.alias,
    )
