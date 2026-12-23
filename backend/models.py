"""SQLAlchemy models for HOWL."""

from __future__ import annotations

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from backend.base import Base


class SubgraphDictionary(Base):
    """Canonical dictionary of previously seen subgraph shapes and their best solutions."""

    __tablename__ = "subgraph_dictionary"

    hash: Mapped[str] = mapped_column(String, primary_key=True)
    shape_str: Mapped[str] = mapped_column(String, nullable=True)
    best_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    is_optimal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    best_cut_sequence: Mapped[list | None] = mapped_column(JSON, nullable=True)
    discovered_by: Mapped[str] = mapped_column(String, nullable=True)
    last_updated = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=True
    )


class Issue(Base):
    """User reported issues and known bugs."""

    __tablename__ = "issues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    type: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(String, nullable=False)
    influenced_runs: Mapped[str] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="open", nullable=False)
    created_by: Mapped[str] = mapped_column(String, nullable=False)
    created_at = mapped_column(DateTime, server_default=func.now(), nullable=True)
    last_changed_by: Mapped[str] = mapped_column(String, nullable=True)
    updated_at = mapped_column(DateTime, onupdate=func.now(), nullable=True)


class Player(Base):
    __tablename__ = "players"
    id: Mapped[str] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(unique=True)
    alias: Mapped[str]
    salt: Mapped[bytes]
    password_hash: Mapped[bytes]


class ReservedAlias(Base):
    """Previous names stay with their owner, even after a rename."""

    __tablename__ = "reserved_aliases"
    name: Mapped[str] = mapped_column(primary_key=True)
    player_id: Mapped[str]


class LoginSession(Base):
    __tablename__ = "login_sessions"
    digest: Mapped[str] = mapped_column(primary_key=True)
    actor_id: Mapped[str]
    role: Mapped[str]
    expires_at: Mapped[int] = mapped_column(index=True)


class VerifiedRun(Base):
    """One verified personal best per canonical board. Never recycle a replay ID."""

    __tablename__ = "verified_runs"
    __table_args__ = (
        UniqueConstraint("m", "n", "actor_id", name="uq_personal_best"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(unique=True)
    actor_id: Mapped[str] = mapped_column(index=True)
    role: Mapped[str]
    alias: Mapped[str]
    assisted: Mapped[bool]
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("verified_runs.id"), index=True)
    parent_alias: Mapped[str | None]
    prefix_steps: Mapped[int]
    rules: Mapped[str]
    m: Mapped[int]
    n: Mapped[int]
    rank: Mapped[int]
    cut_sequence: Mapped[list] = mapped_column(JSON)
    created_at = mapped_column(DateTime, server_default=func.now(), nullable=False)


class CreditDecision(Base):
    """A private review history, separate from immutable mathematical evidence."""

    __tablename__ = "credit_decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[str] = mapped_column(index=True)
    held: Mapped[bool]
    reason: Mapped[str]
    reviewer: Mapped[str]
    created_at = mapped_column(DateTime, server_default=func.now(), nullable=False)


@event.listens_for(VerifiedRun, "before_update")
@event.listens_for(VerifiedRun, "before_delete")
def _protect_evidence(mapper, connection, target):
    """Replacement goes through the verified publication transaction only."""
    raise ValueError("Use verified publication to replace a personal best.")
