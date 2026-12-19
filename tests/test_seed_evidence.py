"""Audit the tracked SQL seed in memory, independently of any developer database."""

from collections import Counter
from contextlib import closing
from pathlib import Path

import networkx as nx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.models import Base, SubgraphDictionary
from core_engine.certificate import Cell
from core_engine.cut_verifier import verify_shape_cuts
from core_engine.hashing import generate_canonical_data
from core_engine.optimality import Evidence, assess_subgraph

SEED = Path(__file__).parents[1] / "backend/scripts/seed.sql"
Shape = frozenset[Cell]


@pytest.fixture(scope="module")
def seed():
    engine = create_engine("sqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        with closing(engine.raw_connection()) as conn:
            assert conn.driver_connection is not None
            conn.driver_connection.executescript(SEED.read_text().replace("::json", ""))
        with Session(engine) as session:
            yield list(session.scalars(select(SubgraphDictionary)))
    finally:
        engine.dispose()


def parse_shape(text: str) -> Shape:
    return frozenset((int(x), int(y)) for x, y in (pair.split(",") for pair in text.split("|")))


def test_seed_constructions_and_optimality(seed):
    assert Counter(row.best_rank for row in seed) == {2: 5, 3: 2216}
    for row in seed:
        cells = parse_shape(row.shape_str)
        data = generate_canonical_data([{"x": x, "y": y} for x, y in cells])
        assert (data["shape_str"], data["hash"]) == (row.shape_str, row.hash)
        assert row.is_optimal
        evidence = assess_subgraph(row.hash, row.shape_str, row.best_rank, row.best_cut_sequence)
        assert evidence is Evidence.EXACT
        result = verify_shape_cuts(cells, row.best_cut_sequence, claimed_score=row.best_rank)
        assert result.score == row.best_rank

        # A connected nontrivial rank-2 graph has a single highest cell whose
        # removal isolates every other cell. A grid is triangle-free, so a
        # universal vertex also suffices. All other such shapes need at least 3.
        grid = nx.grid_2d_graph(max(x for x, _ in cells) + 1, max(y for _, y in cells) + 1)
        shape = grid.subgraph(cells)
        assert len(cells) >= 2 and nx.is_connected(shape), row.shape_str
        has_center = any(shape.degree(v) == len(cells) - 1 for v in cells)
        assert row.best_rank == (2 if has_center else 3), row.shape_str


def translate(shape: Shape) -> Shape:
    left = min(x for x, _ in shape)
    top = min(y for _, y in shape)
    return frozenset((x - left, y - top) for x, y in shape)


def orientations(shape: Shape) -> set[Shape]:
    """Compare actual cells, independently of persistence keys and transform order."""
    result = set()
    for sx in (-1, 1):
        for sy in (-1, 1):
            result.add(translate(frozenset((sx * x, sy * y) for x, y in shape)))
            result.add(translate(frozenset((sy * y, sx * x) for x, y in shape)))
    return result


def neighbors(cell: Cell) -> set[Cell]:
    x, y = cell
    return {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)}


def can_rank_in_three(shape: Shape) -> bool:
    # Try every possible highest cell. What remains must be a union of stars
    # and singletons. Adjacent vertices both of degree >= 2 rule this out.
    edges = {c: neighbors(c).intersection(shape) for c in shape}
    for highest in shape:
        internal = {
            c for c, adjacent in edges.items() if c != highest and len(adjacent - {highest}) >= 2
        }
        if not any(edges[c] & internal for c in internal):
            return True
    return False


def test_seed_covers_all_connected_grid_shapes_of_rank_two_and_three(seed):
    # Any connected shape can be grown a cell at a time along a spanning tree.
    # Restricting a ranking to a prefix cannot increase its rank. Thus the first
    # missing shape would be a one-cell extension of an entry checked here.
    singleton = frozenset({(0, 0)})
    representatives = [singleton, *(parse_shape(row.shape_str) for row in seed)]
    known = set()
    for shape in representatives:
        assert can_rank_in_three(shape), shape
        copies = orientations(shape)
        assert not known.intersection(copies), shape
        known.update(copies)

    for shape in representatives:
        boundary = {other for cell in shape for other in neighbors(cell)} - shape
        for extra in boundary:
            candidate = translate(shape | {extra})
            if candidate not in known:
                assert not can_rank_in_three(candidate), candidate
