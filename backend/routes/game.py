from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import GridSolution, SubgraphDictionary
from backend.schemas import (
    CheckShapesRequest,
    CheckShapesResponse,
    ShapeResult,
    SolutionCreate,
    SolutionResponse,
    SubmitResponse,
)
from backend.services.identity import Actor, verify_token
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
    name_clean = payload.solver_name.strip().lower()
    if name_clean in ["computer", "god"] or "alphawolf" in name_clean:
        raise HTTPException(status_code=403, detail="Reserved system alias")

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

    # Lock before comparing scores. Concurrent inserts on PostgreSQL can
    # still meet a unique constraint, so retry the entire transaction once.
    for attempt in range(2):
        try:
            if db.get_bind().dialect.name == "sqlite":
                db.execute(text("BEGIN IMMEDIATE"))
            existing = (
                db.query(GridSolution)
                .filter_by(m=result.m, n=result.n, solver_name=payload.solver_name)
                .with_for_update()
                .first()
            )
            store_discoveries(db, result, payload.solver_name)
            updated = existing is None or result.score < existing.rank
            if existing is None:
                existing = GridSolution(
                    m=result.m,
                    n=result.n,
                    rank=result.score,
                    solver_name=payload.solver_name,
                    cut_sequence=result.actions,
                )
                db.add(existing)
            elif updated:
                existing.rank = result.score
                existing.cut_sequence = result.actions
                existing.created_at = datetime.now(timezone.utc)
            db.flush()
            response = SubmitResponse(
                updated=updated, solution=SolutionResponse.model_validate(existing)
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
    actor: Actor = Depends(verify_token),
    db: Session = Depends(get_db),
):
    query = db.query(GridSolution).filter(
        or_(
            (GridSolution.m == m) & (GridSolution.n == n),
            (GridSolution.m == n) & (GridSolution.n == m),
        )
    )
    if solver_name:
        query = query.filter(GridSolution.solver_name == solver_name)
    return query.order_by(GridSolution.rank.asc(), GridSolution.created_at.asc()).first()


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
