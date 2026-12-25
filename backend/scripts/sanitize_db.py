"""Audit compact grid and shape histories on an explicit SQLite snapshot, read only."""

import argparse
import json
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core_engine.history import classify, historical_grid, historical_shape
from core_engine.optimality import decode_sequence
from tools.snapshot import read_only


def audit(path: Path) -> dict:
    with closing(read_only(path)) as db:
        db.execute("BEGIN")
        grids = Counter(
            classify(historical_grid, m, n, rank, decode_sequence(raw))
            for m, n, rank, raw in db.execute("SELECT m,n,rank,cut_sequence FROM grid_solutions")
        )
        shapes = Counter(
            classify(historical_shape, key, geometry, rank, decode_sequence(raw))
            for key, geometry, rank, raw in db.execute(
                "SELECT hash,shape_str,best_rank,best_cut_sequence FROM subgraph_dictionary"
            )
        )
    return {"grids": dict(grids), "shapes": dict(shapes)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    print(json.dumps(audit(parser.parse_args().snapshot), indent=2, sort_keys=True))
