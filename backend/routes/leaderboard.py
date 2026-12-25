"""Rank verified bests with the same filters and tie ordering."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, defer

from backend.database import get_db
from backend.models import VerifiedRun as Run
from backend.schemas import SolutionResponse
from backend.services.identity import Actor, verify_token
from backend.services.standings import Filter, best_runs, present

router = APIRouter(dependencies=[Depends(verify_token)])


@router.get("", response_model=list[SolutionResponse])
def get_leaderboard(db: Session = Depends(get_db)):
    return [present(r) for r in best_runs(db)]


@router.get("/matrix")
def get_matrix_leaderboard(
    solver_type: Filter = "all", actor: Actor = Depends(verify_token), db: Session = Depends(get_db)
):
    matrix = {}
    for run in best_runs(db, solver_type).options(defer(Run.cut_sequence)):
        key = (run.m, run.n)
        if key not in matrix:
            matrix[key] = dict(
                m=run.m,
                n=run.n,
                min_rank=run.rank,
                solver_name=run.alias,
                is_optimal=False,
                is_ai=run.role == "evaluator",
                run_id=run.id,
                ties=1,
                mine=run.actor_id == actor.id,
            )
        elif run.rank == matrix[key]["min_rank"]:
            matrix[key]["ties"] += 1
            matrix[key]["mine"] |= run.actor_id == actor.id
    return list(matrix.values())


@router.get("/top_solvers")
def get_top_solvers(
    square_only: bool = False, solver_type: Filter = "all", db: Session = Depends(get_db)
):
    totals = {}
    best = {}
    rows = best_runs(db, solver_type, solvers_only=True, square_only=square_only).options(
        defer(Run.cut_sequence)
    )
    for run in rows:
        row = totals.setdefault(
            run.actor_id,
            dict(
                solver_name=run.alias, is_ai=run.role == "evaluator", first_places=0, total_grids=0
            ),
        )
        row["total_grids"] += 1
        if run.rank == best.setdefault((run.m, run.n), run.rank):
            row["first_places"] += 1
    ordered = sorted(
        totals.values(),
        key=lambda row: (-row["first_places"], -row["total_grids"], row["solver_name"].lower()),
    )
    positions = {}
    for i, solver in enumerate(ordered, 1):
        solver["position"] = positions.setdefault(
            (solver["first_places"], solver["total_grids"]), i
        )
    return ordered


@router.get("/grid/{m}/{n}")
def get_grid_leaderboard(
    m: int, n: int, solver_type: Filter = "all", db: Session = Depends(get_db)
):
    rows = best_runs(db, solver_type, board=(m, n)).options(defer(Run.cut_sequence)).limit(50)
    positions = {}
    return [
        dict(
            rank_position=positions.setdefault(run.rank, i),
            solver_name=run.alias,
            achieved_rank=run.rank,
            created_at=run.created_at,
            run_id=run.id,
            source=run.role,
            assisted=run.assisted,
            parent_id=run.parent_id,
            prefix_steps=run.prefix_steps,
        )
        for i, run in enumerate(rows, 1)
    ]
