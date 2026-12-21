from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import GridSolution, SubgraphDictionary
from backend.models import VerifiedRun as Run
from backend.run_record import record_fields
from backend.schemas import (
    CheckShapesRequest,
    CheckShapesResponse,
    ShapeResult,
    SolutionCreate,
    SolutionResponse,
    SubmitResponse,
)
from backend.services.identity import Actor, verify_token
from backend.services.standings import ORDER, present
from backend.services.subgraph_service import store_discoveries
from core_engine.cut_verifier import IncompleteReplay, MissingEvidence
from core_engine.hashing import generate_canonical_data
from core_engine.optimality import Evidence, assess_stored
from core_engine.submission import saved_proof, verify_submission

router = APIRouter()


@router.post("/submit_solution", response_model=SubmitResponse)
def submit_solution(
    payload: SolutionCreate,
    actor: Actor = Depends(verify_token),
    db: Session = Depends(get_db),
) -> SubmitResponse:
    try:
        result = verify_submission(
            payload.m, payload.n, payload.cut_sequence, claimed_score=payload.achieved_rank
        )
    except IncompleteReplay as exc:
        raise HTTPException(400, f"Incomplete sequence: {exc}") from exc
    except MissingEvidence as exc:
        raise HTTPException(400, f"Missing evidence: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(400, f"Invalid cut sequence: {exc}") from exc

    fork = payload.fork
    if fork:
        parent = db.get(Run, fork.parent_id)
        count = fork.prefix_steps
        if (
            parent is None
            or (parent.m, parent.n) != (result.m, result.n)
            or count >= min(len(result.actions), len(parent.cut_sequence))
            or result.actions[:count] != parent.cut_sequence[:count]
            or result.actions == parent.cut_sequence
        ):
            raise HTTPException(
                400, "Fork requires a matching parent prefix and a new continuation"
            )
    fields = record_fields(
        result,
        actor.id,
        actor.role,
        actor.alias,
        fork.parent_id if fork else None,
        fork.prefix_steps if fork else 0,
    )

    # Lock before comparing scores. Concurrent inserts on PostgreSQL can
    # still meet a unique constraint, so retry the entire transaction once.
    for attempt in range(2):
        try:
            if db.get_bind().dialect.name == "sqlite":
                db.execute(text("BEGIN IMMEDIATE"))
            existing = (
                db.query(GridSolution)
                .filter_by(m=result.m, n=result.n, solver_name=actor.id)
                .with_for_update()
                .first()
            )
            store_discoveries(db, result, actor.alias)
            run = db.query(Run).filter_by(fingerprint=fields["fingerprint"]).first()
            if run is None:
                run = Run(**fields)
                db.add(run)
            elif (run.parent_id, run.prefix_steps) != (fields["parent_id"], fields["prefix_steps"]):
                raise HTTPException(409, "This replay already has a different attribution")
            updated = existing is None or result.score < existing.rank
            if existing is None:
                existing = GridSolution(
                    m=result.m,
                    n=result.n,
                    rank=result.score,
                    solver_name=actor.id,
                    cut_sequence=result.actions,
                )
                db.add(existing)
            elif updated:
                existing.rank = result.score
                existing.cut_sequence = result.actions
                existing.created_at = datetime.now(timezone.utc)
            db.flush()
            best = (
                db.query(Run)
                .filter_by(actor_id=actor.id, m=result.m, n=result.n)
                .order_by(*ORDER)
                .first()
            )
            assert best is not None
            response = SubmitResponse(
                updated=updated, run_id=run.id, solution=present(db, best, actor.alias)
            )
            db.commit()
            return response
        except IntegrityError:
            db.rollback()
            if attempt:
                break
        except SQLAlchemyError:
            db.rollback()
            break
        except ValueError as exc:
            db.rollback()
            raise HTTPException(409, "Stored evidence conflicts with this submission") from exc
    raise HTTPException(503, "Could not save this solution. Please retry.")


@router.get("/solution/{m}/{n}", response_model=Optional[SolutionResponse])
def get_solution(
    m: int,
    n: int,
    solver_name: str | None = None,
    run_id: int | None = None,
    actor: Actor = Depends(verify_token),
    db: Session = Depends(get_db),
):
    query = db.query(Run).filter_by(m=max(m, n), n=min(m, n))
    if run_id is not None:
        run = query.filter_by(id=run_id).first()
    elif solver_name:
        # Alias-only URLs predate stable IDs. Never attach those rows to new players.
        legacy = (
            db.query(GridSolution)
            .filter(
                or_(
                    (GridSolution.m == m) & (GridSolution.n == n),
                    (GridSolution.m == n) & (GridSolution.n == m),
                ),
                GridSolution.solver_name == solver_name,
            )
            .order_by(GridSolution.rank, GridSolution.id)
            .first()
        )
        if legacy:
            return legacy
        run = query.filter_by(alias=solver_name).order_by(*ORDER).first()
    else:
        run = query.order_by(*ORDER).first()
    return present(db, run) if run else None


@router.post("/check_shapes", response_model=CheckShapesResponse)
def check_shapes(
    payload: CheckShapesRequest,
    actor: Actor = Depends(verify_token),
    db: Session = Depends(get_db),
) -> CheckShapesResponse:
    """
    For each subgraph in the request, generate a canonical hash and look up
    whether a known solution exists in the SubgraphDictionary.
    """
    results: list[ShapeResult] = []

    # 1. Compute all hashes up front
    canonical_results = []
    for subgraph in payload.subgraphs:
        canonical_data = generate_canonical_data(subgraph.vertices)
        canonical_results.append((subgraph, canonical_data))

    # 2. Single batched DB query
    all_hashes = [cd["hash"] for _, cd in canonical_results]
    entries = db.query(SubgraphDictionary).filter(SubgraphDictionary.hash.in_(all_hashes)).all()
    entry_map = {e.hash: e for e in entries}

    # 3. Build results
    for subgraph, canonical_data in canonical_results:
        idx = subgraph.index
        h = canonical_data["hash"]
        entry = entry_map.get(h)
        evidence, sequence = Evidence.UNVERIFIED, None
        if entry and entry.shape_str == canonical_data.get("shape_str"):
            evidence, sequence = assess_stored(
                h, entry.shape_str, entry.best_rank, entry.best_cut_sequence
            )
        proof = None
        if entry and evidence is not Evidence.UNVERIFIED:
            cells = frozenset((v["x"], v["y"]) for v in subgraph.vertices)
            proof = saved_proof(cells, entry.best_rank, sequence)
        if entry and proof is not None:
            results.append(
                ShapeResult(
                    index=idx,
                    hash=h,
                    shape_str=canonical_data.get("shape_str"),
                    found=True,
                    best_rank=entry.best_rank,
                    is_optimal=evidence.proves_optimum,
                    best_cut_sequence=sequence,
                    proof=proof,
                    discovered_by=entry.discovered_by,
                    last_updated=entry.last_updated,
                )
            )
        else:
            results.append(
                ShapeResult(
                    index=idx,
                    hash=h,
                    shape_str=canonical_data.get("shape_str"),
                    found=False,
                )
            )

    return CheckShapesResponse(results=results)
