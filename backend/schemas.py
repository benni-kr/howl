"""Pydantic schemas for solution submission and leaderboard responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator

Coordinate = Tuple[int, int]
Edge = Tuple[Coordinate, Coordinate]


class LoginRequest(BaseModel):
    username: str
    password: str


class SolutionCreate(BaseModel):
    """Keep action objects uncoerced for the shared verifier."""

    model_config = ConfigDict(strict=True, extra="forbid")
    m: int = Field(ge=1, le=100)
    n: int = Field(ge=1, le=100)
    achieved_rank: int = Field(ge=1, le=10_000)
    solver_name: str
    cut_sequence: list = Field(max_length=10_000)


class SolutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    m: int
    n: int
    rank: int
    solver_name: str
    cut_sequence: Any


class SubmitResponse(BaseModel):
    updated: bool
    solution: SolutionResponse


# --- Subgraph shape-checking schemas ---


class SubgraphVertices(BaseModel):
    """A single subgraph identified by an index and its vertex list."""

    index: int
    model_config = ConfigDict(strict=True)
    vertices: List[Dict[str, int]] = Field(min_length=1, max_length=10_000)

    @field_validator("vertices")
    @classmethod
    def validate_vertices(cls, vertices):
        if any(
            v.keys() != {"x", "y"} or not all(0 <= i < 100 for i in v.values()) for v in vertices
        ):
            raise ValueError("Expected board coordinates")
        if len({(v["x"], v["y"]) for v in vertices}) != len(vertices):
            raise ValueError("Duplicate coordinates")
        return vertices


class CheckShapesRequest(BaseModel):
    """Payload for POST /api/check_shapes."""

    subgraphs: List[SubgraphVertices] = Field(max_length=10_000)

    @field_validator("subgraphs")
    @classmethod
    def validate_cell_count(cls, graphs):
        if sum(len(g.vertices) for g in graphs) > 10_000:
            raise ValueError("Too many cells for a single board")
        return graphs


class ShapeResult(BaseModel):
    """Result for a single subgraph lookup."""

    index: int
    hash: str
    shape_str: Optional[str] = None
    found: bool
    best_rank: Optional[int] = None
    is_optimal: Optional[bool] = None
    best_cut_sequence: Optional[list] = None
    proof: Optional[list] = None
    discovered_by: Optional[str] = None
    last_updated: Optional[Any] = None


class CheckShapesResponse(BaseModel):
    """Response for POST /api/check_shapes."""

    results: List[ShapeResult]


class IssueCreate(BaseModel):
    type: str
    description: str
    influenced_runs: Optional[str] = None
    created_by: str


class IssueUpdate(BaseModel):
    type: Optional[str] = None
    description: Optional[str] = None
    influenced_runs: Optional[str] = None
    status: Optional[str] = None
    last_changed_by: str


class IssueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    description: str
    influenced_runs: Optional[str] = None
    status: str
    created_by: str
    created_at: datetime
    last_changed_by: Optional[str] = None
    updated_at: Optional[datetime] = None
