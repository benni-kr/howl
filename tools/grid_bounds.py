"""Generate the matrix data from the same pure function used by AlphaWolf."""

import json
from pathlib import Path

from core_engine.grid_bounds import BOUNDS_VERSION, MAX_SIDE, get_lower_bound

OUTPUT = Path(__file__).resolve().parents[1] / "frontend/src/utils/gridBounds.json"


def catalog() -> dict:
    # Row m-1 contains n = m..MAX_SIDE, indexed by n-m.
    return {
        "version": BOUNDS_VERSION,
        "maxSide": MAX_SIDE,
        "rows": [
            [get_lower_bound(m, n) for n in range(m, MAX_SIDE + 1)] for m in range(1, MAX_SIDE + 1)
        ],
    }


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(catalog(), separators=(",", ":")) + "\n", encoding="utf-8")
