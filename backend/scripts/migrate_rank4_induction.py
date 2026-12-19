"""Inventory historical flags on an explicit SQLite snapshot. Never update rows.

The previous command promoted every rank up to four. Keep the old entry point
safe for operators and require a snapshot rather than using the configured URL.
"""

import argparse
import json
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core_engine.optimality import assess_subgraph, decode_sequence
from tools.snapshot import read_only


def inventory(path: Path) -> dict[str, dict[str, int]]:
    counts: dict[str, Counter[str]] = {"flagged": Counter(), "unflagged": Counter()}
    with closing(read_only(path)) as db:
        rows = db.execute(
            """SELECT hash, shape_str, best_rank, is_optimal, best_cut_sequence
               FROM subgraph_dictionary WHERE best_rank <= 4 OR is_optimal = 1"""
        )
        for key, geometry, rank, flag, raw in rows:
            evidence = assess_subgraph(key, geometry, rank, decode_sequence(raw))
            counts["flagged" if flag else "unflagged"][evidence.name] += 1
    return {flag: dict(values) for flag, values in counts.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Path to a SQLite snapshot file")
    print(json.dumps(inventory(parser.parse_args().snapshot), indent=2, sort_keys=True))
