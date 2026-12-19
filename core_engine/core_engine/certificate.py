"""Check an elimination forest against independently supplied grid cells.

One parent per cell, with None for a root. Parents need not be grid neighbors.
The height proves a constructive upper bound. Optimality and move legality
require separate evidence. Keep this module independent of replay and storage.
"""

from collections.abc import Mapping

Cell = tuple[int, int]


class InvalidCertificate(ValueError):
    """The proposed forest does not witness a ranking of the requested cells."""


def _is_cell(value: object) -> bool:
    # Python otherwise treats (True, 0) and (1.0, 0) as the same key as (1, 0).
    return isinstance(value, tuple) and len(value) == 2 and all(type(i) is int for i in value)


def check_forest(cells: frozenset[Cell], parents: Mapping[Cell, Cell | None]) -> int:
    """Return the height in vertices, or raise InvalidCertificate.

    DFS entry and exit times let us check each original edge in constant time.
    The iterative traversal also handles a single chain covering a 100×100 board.
    """
    if any(not _is_cell(cell) for cell in cells):
        raise InvalidCertificate("Invalid original cell")
    if parents.keys() != cells or any(not _is_cell(cell) for cell in parents):
        raise InvalidCertificate("The forest must cover exactly the original cells")

    children: dict[Cell, list[Cell]] = {cell: [] for cell in cells}
    roots = []
    for cell, parent in parents.items():
        if parent is None:
            roots.append(cell)
        elif not _is_cell(parent) or parent not in cells:
            raise InvalidCertificate(f"Invalid parent for {cell}")
        else:
            children[parent].append(cell)

    # Every cell has just one parent slot. A cycle cannot be reached from a root.
    entered: dict[Cell, int] = {}
    exited: dict[Cell, int] = {}
    height = 0
    stack = [(root, 1) for root in roots]
    while stack:
        cell, depth = stack.pop()
        if cell in entered:
            exited[cell] = len(entered)
            continue
        entered[cell] = len(entered)
        height = max(height, depth)
        stack.append((cell, depth))
        stack.extend((child, depth + 1) for child in children[cell])

    if len(entered) != len(cells):
        raise InvalidCertificate("Parent cycle in forest")

    def ancestor(a: Cell, b: Cell) -> bool:
        return entered[a] <= entered[b] < exited[a]

    # Rebuild the original edges from coordinates, once each. Never trust an
    # edge list from the witness, which could omit a difficult constraint.
    for x, y in cells:
        a = (x, y)
        for b in ((x + 1, y), (x, y + 1)):
            if b in cells and not (ancestor(a, b) or ancestor(b, a)):
                raise InvalidCertificate(f"Edge {a} to {b} crosses forest branches")
    return height
