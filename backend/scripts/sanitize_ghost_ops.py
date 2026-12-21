"""Remove redundant singleton markers only after verifying both histories.

Dry run by default. Execute only on an explicit working copy with a fresh
backup destination. Unsupported historical shortcuts are left untouched.
"""

import argparse
import json
import logging
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core_engine.history import historical_grid, historical_shape
from core_engine.optimality import decode_sequence
from tools.snapshot import copy_database, read_only

logger = logging.getLogger("sanitize_ghost_ops")


def clean_sequence(sequence: list) -> tuple[list, int]:
    """Only exact singleton targets can be redundant terminal markers."""
    cleaned = [
        a
        for a in sequence
        if not (
            isinstance(a, dict)
            and a.get("t") in ("v", "i")
            and isinstance(a.get("v"), list)
            and len(a["v"]) == 1
        )
    ]
    return cleaned, len(sequence) - len(cleaned)


def sanitize_database(db_path: str, execute: bool = False, backup_path: str | None = None) -> None:
    path = Path(db_path).resolve(strict=True)
    if execute:
        copy_database(path, Path(backup_path or (db_path + ".bak")))
    with closing(sqlite3.connect(path) if execute else read_only(path)) as db, db:
        db.execute("BEGIN IMMEDIATE" if execute else "BEGIN")
        for table, select, update, check in [
            (
                "grids",
                "SELECT id,m,n,rank,cut_sequence FROM grid_solutions",
                "UPDATE grid_solutions SET cut_sequence=? WHERE id=?",
                historical_grid,
            ),
            (
                "shapes",
                "SELECT hash,hash,shape_str,best_rank,best_cut_sequence FROM subgraph_dictionary",
                "UPDATE subgraph_dictionary SET best_cut_sequence=? WHERE hash=?",
                historical_shape,
            ),
        ]:
            changes = []
            skipped = 0
            for key, a, b, rank, raw in db.execute(select):
                moves = decode_sequence(raw)
                if not isinstance(moves, list):
                    skipped += 1
                    continue
                cleaned, count = clean_sequence(moves)
                if not count:
                    continue
                try:
                    original = check(a, b, rank, moves)
                    revised = check(a, b, rank, cleaned)
                except ValueError:
                    skipped += 1
                    continue
                if original.parents != revised.parents:
                    skipped += 1
                    continue
                changes.append((json.dumps(cleaned), key))
            if execute:
                db.executemany(update, changes)
            logger.info("%s: %d verified changes, %d skipped", table, len(changes), skipped)


def main():
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Sanitize 1x1 ghost operations from howl.db")
    parser.add_argument(
        "--db",
        default=str(Path(__file__).resolve().parents[1] / "howl.db"),
        help="Path to howl.db SQLite database",
    )
    parser.add_argument(
        "--backup", default=None, help="Path to write database backup (defaults to <db>.bak)"
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually apply changes to the database (defaults to dry run)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Perform dry run without modifying database (default)",
    )

    args = parser.parse_args()
    execute_mode = args.execute and not args.dry_run

    sanitize_database(
        db_path=os.path.abspath(args.db),
        execute=execute_mode,
        backup_path=os.path.abspath(args.backup) if args.backup else None,
    )


if __name__ == "__main__":
    main()
