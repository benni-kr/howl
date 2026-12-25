"""Pre-account input table. Never create it in the active application schema."""

from sqlalchemy import JSON, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import func


class LegacyBase(DeclarativeBase):
    pass


class GridSolution(LegacyBase):
    """Best-known solution for a specific grid size."""

    __tablename__ = "grid_solutions"
    __table_args__ = (
        UniqueConstraint("m", "n", "solver_name", name="uq_grid_solutions_m_n_solver"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    m: Mapped[int] = mapped_column(Integer, nullable=False)
    n: Mapped[int] = mapped_column(Integer, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    solver_name: Mapped[str] = mapped_column(String, nullable=False)
    cut_sequence: Mapped[list] = mapped_column(JSON, nullable=False)
    created_at = mapped_column(DateTime, server_default=func.now(), nullable=True)
