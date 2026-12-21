"""Pydantic schemas for solution submission and leaderboard responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator

Coordinate = Tuple[int, int]
Edge = Tuple[Coordinate, Coordinate]


class RequestBody(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class LoginRequest(RequestBody):
    username: str = Field(pattern=r"^[a-zA-Z0-9_-]{2,20}$")
    password: str = Field(min_length=1, max_length=128)


class Registration(LoginRequest):
    password: str = Field(min_length=15, max_length=128)


class AliasRequest(RequestBody):
    alias: str = Field(pattern=r"^[a-zA-Z0-9_-]{2,20}$")


class Fork(RequestBody):
    parent_id: int = Field(ge=1, le=2147483647)
    prefix_steps: int = Field(ge=1, le=10000)


class Review(RequestBody):
    held: bool
    reason: str = Field(min_length=1, max_length=500, pattern=r"\S")


class SolutionCreate(BaseModel):
    """Keep action objects uncoerced for the shared verifier."""

    model_config = ConfigDict(strict=True, extra="forbid")
    m: int = Field(ge=1, le=100)
    n: int = Field(ge=1, le=100)
    achieved_rank: int = Field(ge=1, le=10_000)
    fork: Fork | None = None
    cut_sequence: list = Field(max_length=10_000)


class SolutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    m: int
    n: int
    rank: int
    solver_name: str
    cut_sequence: Any
    source: str = "legacy"
    assisted: bool | None = None
    parent_id: int | None = None
    parent_alias: str | None = None
    prefix_steps: int = 0
    submitted_as: str | None = None


class SubmitResponse(BaseModel):
    run_id: int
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


IssueType = Literal["Bug", "Feature Request", "UI/UX Issue", "Math Logic Error", "Other"]


class IssueCreate(RequestBody):
    type: IssueType
    description: str = Field(min_length=1, max_length=4000, pattern=r"\S")
    influenced_runs: str | None = Field(default=None, max_length=1000)


class IssueUpdate(RequestBody):
    type: IssueType | None = None
    description: str | None = Field(default=None, min_length=1, max_length=4000, pattern=r"\S")
    influenced_runs: str | None = Field(default=None, max_length=1000)
    status: Literal["open", "in_progress", "closed"] | None = None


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
