"""One definition of eligible runs, personal bests and deterministic tie order."""

from typing import Literal

from sqlalchemy.orm import Session

from backend.models import VerifiedRun as Run
from backend.schemas import SolutionResponse
from core_engine.profile import RULES

Filter = Literal["all", "humans", "ai"]
ORDER = (Run.rank, Run.created_at, Run.id)


def best_runs(
    db: Session,
    solver_type: Filter = "all",
    *,
    solvers_only: bool = False,
    square_only: bool = False,
    board: tuple[int, int] | None = None,
):
    """Filter before ranking. One contribution per actor and canonical board."""
    query = db.query(Run).filter(Run.rules == RULES)
    if solvers_only:
        query = query.filter(Run.role.in_(("player", "evaluator")))
    if solver_type == "humans":
        query = query.filter(Run.role.in_(("player", "admin")))
    elif solver_type == "ai":
        query = query.filter(Run.role == "evaluator")
    if square_only:
        query = query.filter(Run.m == Run.n)
    if board:
        query = query.filter(Run.m == max(board), Run.n == min(board))
    return query.order_by(Run.m, Run.n, *ORDER)


def present(run: Run) -> SolutionResponse:
    return SolutionResponse(
        id=run.id,
        m=run.m,
        n=run.n,
        rank=run.rank,
        solver_name=run.alias,
        cut_sequence=run.cut_sequence,
        source=run.role,
        assisted=run.assisted,
        parent_id=run.parent_id,
        parent_alias=run.parent_alias,
        prefix_steps=run.prefix_steps,
        submitted_as=run.alias,
    )
