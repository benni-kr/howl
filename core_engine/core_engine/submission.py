"""Verify live submissions and derive reusable standalone discoveries.

Saved pieces carry plain cuts in board coordinates. A copy names an image
in a still-live piece. Resolving copies backwards makes cycles impossible.
"""

from dataclasses import dataclass

from core_engine.certificate import Cell
from core_engine.cut_verifier import (
    InvalidReplay,
    MissingEvidence,
    VerifiedCuts,
    WorkBudget,
    _parse_cut,
    _verify,
    validate_shape_cells,
    verify_shape_cuts,
)
from core_engine.graph_logic import GridGraph
from core_engine.hashing import generate_canonical_data, get_transformations
from core_engine.replay_engine import canonicalize_grid_solution, transform_sequence

Parents = dict[Cell, Cell | None]
Plain = list[tuple[Cell, ...]]


@dataclass(frozen=True)
class VerifiedSubmission:
    m: int
    n: int
    actions: list[dict]
    score: int
    discoveries: dict[str, dict]
    certificate: VerifiedCuts


def _rigid(pairs: dict[Cell, Cell]) -> bool:
    start = next(iter(pairs))
    x0, y0 = pairs[start]
    for transform in get_transformations():
        left, top = start
        if all(
            transform(x - left, y - top) == (u - x0, v - y0) for (x, y), (u, v) in pairs.items()
        ):
            return True
    return False


class SubmissionTrace:
    """Collect only original player cuts as discoveries, never unverified hints."""

    def __init__(self):
        self.actions: list[dict] = []
        self.base: dict[Cell | None, int] = {None: 0}
        self.pending: list[tuple[GridGraph, Cell, dict[Cell, Cell]]] = []
        self.candidates: list[tuple[frozenset[Cell], Cell]] = []
        # Discovery is optional. Limit retained geometry on long, thin replays.
        self.remaining_cells = 50_000

    def record(self, piece: GridGraph, cut: set[Cell], parent: Cell | None, action: dict):
        # The last vertex in the deterministic chain is the common parent.
        self.base[max(cut)] = self.base[parent] + len(cut)
        root = min(cut)
        self.actions.append(action)
        if len(piece.vertices) <= self.remaining_cells:
            self.candidates.append((frozenset(piece.vertices), root))
            self.remaining_cells -= len(piece.vertices)

    def shortcut(
        self,
        action: dict,
        step: int,
        live: dict[Cell, tuple[GridGraph, Cell | None]],
        parents: Parents,
        plain: Plain,
        budget: WorkBudget,
    ):
        target = _parse_cut({"t": "c", "v": action.get("v")}, step, len(live))
        entry = live.get(next(iter(target)))
        if entry is None or entry[0].vertices != target:
            raise InvalidReplay(f"Step {step}: expected one complete live child")
        piece, parent = entry
        if parent is None:
            raise InvalidReplay(f"Step {step}: shortcuts require a prior cut")
        kind = action["t"]
        if kind == "v":
            if "proof" not in action:
                raise MissingEvidence(f"Step {step}: saved cuts required")
            if action.keys() != {"t", "v", "r", "proof"}:
                raise InvalidReplay(f"Step {step}: malformed saved action")
            try:
                child = verify_shape_cuts(
                    frozenset(target), action["proof"], claimed_score=action["r"], budget=budget
                )
            except ValueError as exc:
                raise InvalidReplay(f"Step {step}: invalid saved cuts ({exc})") from exc
            plain.extend(child.cuts)
            for cell, ancestor in child.parents.items():
                parents[cell] = parent if ancestor is None else ancestor
        else:
            if "image" not in action:
                raise MissingEvidence(f"Step {step}: representative image required")
            if action.keys() != {"t", "v", "image"}:
                raise InvalidReplay(f"Step {step}: malformed copy action")
            image = _parse_cut({"t": "c", "v": action["image"]}, step, len(target))
            source = live.get(next(iter(image)))
            if (
                source is None
                or source[0] is piece
                or len(image) != len(target)
                or not image <= source[0].vertices
                or (kind == "i") != (image == source[0].vertices)
            ):
                raise InvalidReplay(f"Step {step}: invalid representative")
            if self.base[parent] > self.base[source[1]]:
                raise InvalidReplay(f"Step {step}: copied piece has a higher inherited cost")
            mapping = {
                (x, y): (u, v) for (x, y), (u, v) in zip(action["v"], action["image"], strict=True)
            }
            if not _rigid(mapping):
                raise InvalidReplay(f"Step {step}: expected a rigid grid embedding")
            self.pending.append((piece, parent, mapping))

        for cell in target:
            del live[cell]
        self.actions.append(action)

    def resolve(self, parents: Parents, plain: Plain, budget: WorkBudget):
        if not self.pending:
            return
        # The walker inserts every parent before its descendants. On a
        # connected subset the shallowest source cell is unique, since
        # every edge joins an ancestor to a descendant. Selecting it and
        # repeating per component can only shorten a source path.
        depths: dict[Cell | None, int] = {None: 0}
        for cell, parent in parents.items():
            depths[cell] = depths[parent] + 1
        for piece, inherited, mapping in reversed(self.pending):
            stack = [(piece, inherited)]
            while stack:
                part, parent = stack.pop()
                budget.charge(len(part.vertices))
                first = min(part.vertices, key=lambda cell: depths[mapping[cell]])
                parents[first] = parent
                depths[first] = depths[parent] + 1
                if len(part.vertices) > 1:
                    plain.append((first,))
                    part.apply_cut_set([first])
                    stack.extend((child, first) for child in part.get_disconnected_subgraphs())

    def discoveries(self, proof: VerifiedCuts) -> dict[str, dict]:
        # A recorded cut starts at the shallowest cell in its original piece.
        # Its subtree height is the local score, without any inherited cuts.
        heights = dict.fromkeys(proof.parents, 1)
        for cell, parent in reversed(list(proof.parents.items())):
            if parent is not None:
                heights[parent] = max(heights[parent], heights[cell] + 1)
        moves = proof.plain_actions()
        starts = {cut[0]: i for i, cut in enumerate(proof.cuts)}
        result: dict[str, dict] = {}
        for cells, root in self.candidates:
            data = generate_canonical_data([{"x": x, "y": y} for x, y in cells])
            key = data["hash"]
            rank = heights[root]
            if key in result:
                if result[key]["shape_str"] != data["shape_str"]:
                    raise InvalidReplay("Conflicting canonical geometries")
                if result[key]["rank"] <= rank:
                    continue
            indices = sorted(starts[cell] for cell in cells if cell in starts)
            result[key] = {
                "rank": rank,
                "shape_str": data["shape_str"],
                "sequence": transform_sequence([moves[i] for i in indices], data),
            }
        return result


def verify_submission(
    m: int, n: int, actions: object, *, claimed_score: int, legacy_singletons: bool = False
) -> VerifiedSubmission:
    """Public writers always need a concrete, independently checked score."""
    if type(claimed_score) is not int:
        raise InvalidReplay("Expected an integer score")
    return derive_submission(
        m, n, actions, claimed_score=claimed_score, legacy_singletons=legacy_singletons
    )


def derive_submission(
    m: int,
    n: int,
    actions: object,
    *,
    claimed_score: int | None,
    legacy_singletons: bool = False,
    historical: bool = False,
) -> VerifiedSubmission:
    """Check original coordinates before transposition. Only internal extraction may omit the score."""
    if any(type(side) is not int or not 1 <= side <= 100 for side in (m, n)):
        raise InvalidReplay("Expected integer dimensions from 1 through 100")
    trace = SubmissionTrace()
    if historical:
        trace.remaining_cells = 0
    cells = frozenset((x, y) for x in range(m) for y in range(n))
    proof = _verify(
        GridGraph(m, n),
        cells,
        actions,
        claimed_score,
        historical,
        allow_legacy_singletons=legacy_singletons,
        trace=trace,
    )
    width, height, canonical = canonicalize_grid_solution(m, n, trace.actions)
    return VerifiedSubmission(
        width, height, canonical, proof.score, trace.discoveries(proof), proof
    )


def verify_episode(cells: frozenset[Cell], actions: object, *, claimed_score: int) -> VerifiedCuts:
    """Check AlphaWolf on the exact occupied cells of a possibly fractured board."""
    validate_shape_cells(cells)
    if type(claimed_score) is not int:
        raise InvalidReplay("Expected an integer score")
    trace = SubmissionTrace()
    trace.remaining_cells = 0
    return _verify(
        GridGraph.from_cells(cells),
        cells,
        actions,
        claimed_score,
        False,
        allow_legacy_singletons=True,
        trace=trace,
    )


def canonical_frame(cells) -> dict[Cell, Cell]:
    """Map canonical coordinates to actual board coordinates, including reflections."""
    data = generate_canonical_data([{"x": x, "y": y} for x, y in cells])
    transform = get_transformations()[data["transform_idx"]]
    result = {}
    for x, y in cells:
        u, v = transform(x, y)
        result[u - data["shift_x"], v - data["shift_y"]] = (x, y)
    return result


def saved_proof(cells: frozenset[Cell], rank: int, sequence: object) -> list[dict] | None:
    """Pin only reproducible dictionary cuts. Expand supported historical markers now."""
    frame = canonical_frame(cells)
    try:
        checked = verify_shape_cuts(
            frozenset(frame),
            sequence,
            claimed_score=rank,
            allow_legacy_singletons=True,
            reconstruct_small_children=True,
        )
    except ValueError:
        return None
    if sum(parent is None for parent in checked.parents.values()) != 1:
        return None
    return [{"t": "c", "v": [list(frame[cell]) for cell in cut]} for cut in checked.cuts]
