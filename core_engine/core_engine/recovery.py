"""Offline-only reconstruction. Never substitute evidence in the live submission path."""

from dataclasses import dataclass
from functools import lru_cache

from core_engine.certificate import Cell
from core_engine.cut_verifier import (
    InvalidReplay,
    MissingEvidence,
    WorkBudget,
    _parse_cut,
    _verify,
    verify_shape_cuts,
)
from core_engine.graph_logic import GridGraph
from core_engine.hashing import generate_canonical_data, get_transformations
from core_engine.history import _compact, shape_inputs
from core_engine.small_rank import small_construction
from core_engine.submission import SubmissionTrace, canonical_frame, saved_proof


@dataclass(frozen=True)
class Witness:
    source: str
    cuts: list[dict]


# Include geometry as well as digest and exact score. No substitution of a better rank.
Library = dict[tuple[str, str, int], Witness]


def _image(vertices, source: set[Cell], budget: WorkBudget) -> list[list[int]] | None:
    """Choose one deterministic rigid embedding for a new construction only."""
    x0, y0 = vertices[0]
    anchors = sorted(source)
    xs, ys = zip(*anchors, strict=True)
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    for transform in get_transformations():
        offsets = [transform(x - x0, y - y0) for x, y in vertices]
        dx, dy = zip(*offsets, strict=True)
        lo_x, hi_x = left - min(dx), right - max(dx)
        lo_y, hi_y = top - min(dy), bottom - max(dy)
        budget.charge(len(anchors) + len(offsets))
        for u, v in anchors:
            if not (lo_x <= u <= hi_x and lo_y <= v <= hi_y):
                continue
            budget.charge(len(offsets))
            if all((u + x, v + y) in source for x, y in offsets):
                return [[u + x, v + y] for x, y in offsets]
    return None


@lru_cache(maxsize=2048)
def _replacement(cells: frozenset[Cell], rank: int) -> tuple[Cell, ...] | None:
    """Bounded search for a new construction. Failure says nothing about optimality."""
    if len(cells) > 32 or rank > 7:
        return None
    remaining = 512

    @lru_cache(maxsize=512)
    def search(part: frozenset[Cell], height: int) -> tuple[int, tuple[Cell, ...]] | None:
        nonlocal remaining
        if remaining <= 0:
            return None
        remaining -= 1
        small = small_construction(part)
        if small:
            return (small[0], tuple(small[1])) if small[0] <= height else None
        if height <= 3:
            return None
        choices = []
        for first in sorted(part):
            graph = GridGraph.from_cells(part - {first})
            pieces = sorted(graph.get_component_vertex_sets(), key=lambda p: (-len(p), min(p)))
            choices.append((len(pieces[0]), first, pieces))
        for _, first, pieces in sorted(choices):
            moves = [first]
            deepest = 0
            for piece in pieces:
                child = search(frozenset(piece), height - 1)
                if child is None:
                    break
                deepest = max(deepest, child[0])
                moves.extend(child[1])
            else:
                return deepest + 1, tuple(moves)
        return None

    found = search(cells, rank)
    return found[1] if found and found[0] == rank else None


class RecoveryTrace(SubmissionTrace):
    def __init__(self, library: Library, dependencies: list[dict]):
        super().__init__()
        self.remaining_cells = 0
        self.library = library
        self.dependencies = dependencies
        self.whole_cuts: set[Cell] = set()

    def record(self, piece, cut, parent, action):
        if piece.vertices == cut:
            self.whole_cuts.add(min(cut))
        super().record(piece, cut, parent, action)

    def shortcut(self, action, step, live, parents, plain, budget):
        kind = action["t"]
        if (kind == "v" and "proof" not in action) or (
            kind in ("i", "s") and "image" not in action
        ):
            if action.keys() != ({"t", "v", "r"} if kind == "v" else {"t", "v"}):
                raise InvalidReplay(f"Step {step}: malformed historical shortcut")
            target = frozenset(_parse_cut({"t": "c", "v": action["v"]}, step, len(live)))
            entry = live.get(next(iter(target)))
            if entry is None or entry[1] is None or entry[0].vertices != target:
                raise InvalidReplay(f"Step {step}: expected a complete live child")
            dependency = {"step": step, "kind": kind}
            self.dependencies.append(dependency)
            if kind == "v":
                rank = action["r"]
                if type(rank) is not int or not 1 <= rank <= len(target):
                    raise InvalidReplay(f"Step {step}: invalid saved rank")
                data = generate_canonical_data([{"x": x, "y": y} for x, y in target])
                dependency.update(shape=data["hash"], rank=rank)
                witness = self.library.get((data["hash"], data["shape_str"], rank))
                if witness:
                    proof = saved_proof(target, rank, witness.cuts)
                    dependency["source"] = witness.source
                else:
                    frame = canonical_frame(target)
                    replacement = _replacement(frozenset(frame), rank)
                    if replacement is None:
                        dependency["waiting_for"] = data["shape_str"]
                        raise MissingEvidence(f"Step {step}: no matching saved proof")
                    proof = [{"t": "c", "v": [list(frame[c])]} for c in replacement]
                    dependency["source"] = "new-construction"
                if proof is None:
                    raise MissingEvidence(f"Step {step}: unusable saved proof")
                action = {**action, "proof": proof}
            else:
                budget.charge(len(live))
                pieces = {id(piece): (piece, parent) for piece, parent in live.values()}
                for piece, parent in sorted(
                    pieces.values(), key=lambda item: min(item[0].vertices)
                ):
                    if piece is entry[0] or self.base[entry[1]] > self.base[parent]:
                        continue
                    size = len(piece.vertices)
                    if size < len(target) or (kind == "i") != (size == len(target)):
                        continue
                    image = _image(action["v"], piece.vertices, budget)
                    if image is not None:
                        action = {**action, "image": image}
                        dependency["image"] = image
                        break
                else:
                    raise MissingEvidence(f"Step {step}: no eligible representative")
        # Always apply the live checker, including for supplied evidence.
        super().shortcut(action, step, live, parents, plain, budget)


def recover(
    cells: frozenset[Cell], rank: int, actions: list, library: Library, dependencies: list[dict]
) -> list[dict]:
    trace = RecoveryTrace(library, dependencies)
    if type(rank) is not int or not 1 <= rank <= len(cells):
        raise InvalidReplay("Invalid historical rank")
    result = _verify(
        GridGraph.from_cells(cells),
        cells,
        actions,
        None,
        True,
        allow_legacy_singletons=True,
        trace=trace,
    )
    if result.score != rank:
        if dependencies:
            raise MissingEvidence("Reconstruction does not reproduce the recorded score")
        raise InvalidReplay("Recorded rank mismatch")
    # Leaving the final cell of a whole-piece cut as the automatic leaf gives
    # precisely the same chain, in the same order, under the current rules.
    cuts = []
    for cut in result.cuts:
        if cut[0] in trace.whole_cuts:
            dependencies.append({"kind": "whole-cut", "leaf": list(cut[-1])})
            cut = cut[:-1]
        cuts.append({"t": "c", "v": [list(cell) for cell in cut]})
    strict = verify_shape_cuts(cells, cuts, claimed_score=rank)
    if strict.parents != result.parents or sum(p is None for p in strict.parents.values()) != 1:
        raise InvalidReplay("Reconstruction changed the forest or disconnected the shape")
    return cuts


def recover_shape(
    key, geometry, rank, moves, library: Library, dependencies: list[dict]
) -> list[dict]:
    cells, actions = shape_inputs(key, geometry, moves)
    if actions is not moves:
        dependencies.append({"kind": "reframe"})
    return recover(cells, rank, actions, library, dependencies)


def recover_grid(m, n, rank, moves, library: Library, dependencies: list[dict]) -> list[dict]:
    if any(type(side) is not int or not 1 <= side <= 100 for side in (m, n)):
        raise InvalidReplay("Invalid historical dimensions")
    cells = frozenset((x, y) for x in range(m) for y in range(n))
    return recover(cells, rank, _compact(moves), library, dependencies)
