"""Turn compact cut-only histories into independently checkable certificates.

This is a pure verifier. Callers supply the original board and the claimed score
separately from the actions. No shortcut is ever silently dropped or trusted.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING

from core_engine.certificate import Cell, check_forest
from core_engine.graph_logic import GridGraph
from core_engine.small_rank import small_construction

if TYPE_CHECKING:
    from core_engine.submission import SubmissionTrace


class InvalidReplay(ValueError):
    """The proposed construction contradicts a rule or the claimed score."""


class BudgetExceeded(InvalidReplay):
    """The verifier stopped before it could decide the mathematical claim."""


class IncompleteReplay(ValueError):
    """The prefix is legal but leaves work to do."""


class MissingEvidence(ValueError):
    """A shortcut requires a separate, verified construction."""


@dataclass(frozen=True)
class VerifiedCuts:
    score: int
    parents: Mapping[Cell, Cell | None]
    reconstructed: bool = False
    cuts: tuple[tuple[Cell, ...], ...] = field(default=(), compare=False)

    def plain_actions(self) -> list[dict]:
        return [{"t": "c", "v": [list(cell) for cell in cut]} for cut in self.cuts]


@dataclass
class WorkBudget:
    """Bound component scans shared by the main walk and embedded proofs."""

    remaining: int = 2_000_000

    def charge(self, size: int) -> None:
        self.remaining -= size
        if self.remaining < 0:
            raise BudgetExceeded("Replay exceeds the component verification budget")


def _parse_cut(action: object, step: int, remaining: int) -> set[Cell]:
    if not isinstance(action, dict):
        raise InvalidReplay(f"Step {step}: expected an action object")
    if action.get("t") in ("v", "i", "s"):
        raise MissingEvidence(f"Step {step}: shortcut evidence required")
    if action.keys() != {"t", "v"} or action["t"] != "c":
        raise InvalidReplay(f"Step {step}: expected a compact cut")
    raw = action["v"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= remaining:
        raise InvalidReplay(f"Step {step}: invalid cut size")

    cut: set[Cell] = set()
    for pair in raw:
        if not isinstance(pair, list) or len(pair) != 2 or any(type(i) is not int for i in pair):
            raise InvalidReplay(f"Step {step}: expected two integer coordinates")
        cell = (pair[0], pair[1])
        if cell in cut:
            raise InvalidReplay(f"Step {step}: duplicate cell")
        cut.add(cell)
    return cut


def verify_grid_cuts(
    width: int,
    height: int,
    actions: object,
    *,
    claimed_score: int,
    allow_full_cut: bool = False,
) -> VerifiedCuts:
    """Check a rectangle in its original orientation, before normalization."""
    if any(type(n) is not int or not 1 <= n <= 100 for n in (width, height)):
        raise InvalidReplay("Expected integer dimensions from 1 through 100")
    cells = frozenset((x, y) for x in range(width) for y in range(height))
    return _verify(GridGraph(width, height), cells, actions, claimed_score, allow_full_cut)


def validate_shape_cells(cells: frozenset[Cell]) -> None:
    if not cells or len(cells) > 10_000:
        raise InvalidReplay("Invalid shape size")
    for cell in cells:
        if (
            not isinstance(cell, tuple)
            or len(cell) != 2
            or any(type(i) is not int or not 0 <= i < 100 for i in cell)
        ):
            raise InvalidReplay("Invalid shape coordinates")


def verify_shape_cuts(
    cells: frozenset[Cell],
    actions: object,
    *,
    claimed_score: int,
    allow_full_cut: bool = False,
    allow_legacy_singletons: bool = False,
    reconstruct_small_children: bool = False,
    budget: WorkBudget | None = None,
) -> VerifiedCuts:
    """Check a standalone occupied shape, without inherited cost or translation."""
    validate_shape_cells(cells)
    board = GridGraph.from_cells(cells)
    return _verify(
        board,
        cells,
        actions,
        claimed_score,
        allow_full_cut,
        allow_legacy_singletons,
        reconstruct_small_children,
        budget=budget,
    )


def _consume_terminal_marker(action: object, finished: set[Cell]) -> bool:
    """Old recordings sometimes explicitly resolved an already finished leaf."""
    if not isinstance(action, dict):
        return False
    if action.get("t") == "v":
        if action.keys() != {"t", "v", "r"} or type(action["r"]) is not int or action["r"] != 1:
            return False
    elif action.keys() != {"t", "v"} or action["t"] not in ("c", "i", "s"):
        return False
    coords = action["v"]
    if not isinstance(coords, list) or len(coords) != 1:
        return False
    pair = coords[0]
    if not isinstance(pair, list) or len(pair) != 2 or any(type(i) is not int for i in pair):
        return False
    cell = (pair[0], pair[1])
    if cell not in finished:
        return False
    finished.remove(cell)
    return True


def _verify(
    board: GridGraph,
    cells: frozenset[Cell],
    actions: object,
    claimed_score: int | None,
    allow_full_cut: bool,
    allow_legacy_singletons: bool = False,
    reconstruct_small_children: bool = False,
    *,
    trace: "SubmissionTrace | None" = None,
    budget: WorkBudget | None = None,
) -> VerifiedCuts:
    budget = budget or WorkBudget()
    if any(
        type(switch) is not bool
        for switch in (allow_full_cut, allow_legacy_singletons, reconstruct_small_children)
    ):
        raise InvalidReplay("Expected explicit boolean compatibility switches")
    if (trace is None or claimed_score is not None) and (
        type(claimed_score) is not int or not 1 <= claimed_score <= len(cells)
    ):
        raise InvalidReplay("Invalid claimed score")
    if not isinstance(actions, list) or len(actions) > len(cells):
        raise InvalidReplay("Invalid action list")

    plain: list[tuple[Cell, ...]] = []
    reconstructed = False
    finished: set[Cell] = set()
    parents: dict[Cell, Cell | None] = {}
    live: dict[Cell, tuple[GridGraph, Cell | None]] = {}

    def register(piece: GridGraph, parent: Cell | None) -> None:
        if len(piece.vertices) == 1:
            cell = next(iter(piece.vertices))
            if allow_legacy_singletons:
                finished.add(cell)
            live.pop(cell, None)
            parents[cell] = parent
        else:
            entry = (piece, parent)
            for cell in piece.vertices:
                live[cell] = entry

    for initial in board.get_disconnected_subgraphs():
        register(initial, None)
    for step, action in enumerate(actions, 1):
        if finished and _consume_terminal_marker(action, finished):
            continue
        if reconstruct_small_children and isinstance(action, dict) and action.get("t") == "v":
            plain.extend(_recover_child(action, step, live, parents))
            reconstructed = True
            continue
        if trace is not None and isinstance(action, dict) and action.get("t") in ("i", "s", "v"):
            trace.shortcut(action, step, live, parents, plain, budget)
            continue
        cut = _parse_cut(action, step, len(live))
        target = live.get(next(iter(cut)))
        if target is None or not cut.issubset(target[0].vertices):
            raise InvalidReplay(f"Step {step}: cut must belong to one live piece")
        piece, parent = target
        if cut == piece.vertices and not allow_full_cut:
            raise InvalidReplay(f"Step {step}: leave at least one cell")

        budget.charge(len(piece.vertices))
        if trace is not None:
            trace.record(piece, cut, parent, action)
        plain.append(tuple(sorted(cut)))
        # A simultaneous cut contributes one level per distinct cell. Attach
        # every remaining component below the same deterministic chain.
        for cell in plain[-1]:
            del live[cell]
            parents[cell] = parent
            parent = cell
        piece.apply_cut_set(cut)
        for child in piece.get_disconnected_subgraphs():
            register(child, parent)

    if live:
        raise IncompleteReplay(f"{len(live)} cells still require cuts")
    if trace is not None:
        trace.resolve(parents, plain, budget)
    score = check_forest(cells, parents)
    if claimed_score is not None and score != claimed_score:
        raise InvalidReplay(f"Rank mismatch: claimed {claimed_score}, verified {score}")
    return VerifiedCuts(score, MappingProxyType(parents), reconstructed, tuple(plain))


def _recover_child(
    action: dict,
    step: int,
    live: dict[Cell, tuple[GridGraph, Cell | None]],
    parents: dict[Cell, Cell | None],
) -> tuple[tuple[Cell, ...], ...]:
    """Reconstruct a historical saved child without trusting its submitted rank.

    A proper child of a height-four construction has at most three levels
    available. Build new evidence for that shape, preserving the original log.
    """
    if action.keys() != {"t", "v", "r"} or type(action["r"]) is not int:
        raise InvalidReplay(f"Step {step}: malformed saved shape")
    cells = frozenset(_parse_cut({"t": "c", "v": action["v"]}, step, len(live)))
    target = live.get(next(iter(cells)))
    if target is None or target[1] is None or target[0].vertices != cells:
        raise InvalidReplay(f"Step {step}: expected a complete live child")
    solution = small_construction(cells)
    if solution is None or solution[0] != action["r"]:
        raise MissingEvidence(f"Step {step}: cannot reproduce the saved score")
    moves = [{"t": "c", "v": [[x, y]]} for x, y in solution[1]]
    # Only generated plain cuts are allowed in this nested verification.
    child = verify_shape_cuts(cells, moves, claimed_score=solution[0])
    for cell, parent in child.parents.items():
        parents[cell] = target[1] if parent is None else parent
        del live[cell]
    return child.cuts
