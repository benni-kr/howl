"""Consistent local SQLite snapshots. Never replace a file or restore in place."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True)


def inventory(path: Path) -> dict:
    with closing(read_only(path)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Foreign key violation")
        schema = dict(
            db.execute(
                "SELECT name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        )
        counts = {}
        for (table,) in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ):
            quoted = '"' + table.replace('"', '""') + '"'
            counts[table] = db.execute(f"SELECT count(*) FROM {quoted}").fetchone()[0]
        if "subgraph_dictionary" not in counts or not (
            {"grid_solutions", "verified_runs"} & counts.keys()
        ):
            raise ValueError("Expected HOWL tables are missing")
        return {
            "schema": schema,
            "rows": counts,
            "user_version": db.execute("PRAGMA user_version").fetchone()[0],
        }


def copy_database(source: Path, dest: Path):
    # Exclusive creation also guards against resolving the destination to the source.
    with closing(read_only(source)) as src:
        with dest.open("xb"):
            pass
        try:
            with closing(sqlite3.connect(dest)) as output:
                src.backup(output)
        except BaseException:
            dest.unlink()
            raise


def backup(source: Path, folder: Path) -> dict:
    source.resolve(strict=True)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    snapshot = folder / "howl.db"
    copy_database(source, snapshot)
    meta = inventory(snapshot)
    meta["sha256"] = digest(snapshot)
    snapshot.chmod(0o400)
    # Write the manifest last. An interrupted backup cannot be restored as complete.
    (folder / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def restore(folder: Path, dest: Path) -> dict:
    snapshot = folder / "howl.db"
    meta = json.loads((folder / "manifest.json").read_text())
    if digest(snapshot) != meta.pop("sha256"):
        raise ValueError("Snapshot checksum mismatch")
    if any(Path(str(dest) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise FileExistsError("Choose a fresh SQLite destination without sidecar files")
    copy_database(snapshot, dest)
    try:
        if inventory(dest) != meta:
            raise ValueError("Restored database does not match the manifest")
    except BaseException:
        dest.unlink()
        raise
    return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["backup", "restore"])
    parser.add_argument(
        "source", type=Path, help="Source DB for backup or snapshot directory for restore"
    )
    parser.add_argument(
        "destination", type=Path, help="New snapshot directory or new restored DB filename"
    )
    args = parser.parse_args()
    action = backup if args.operation == "backup" else restore
    print(json.dumps(action(args.source, args.destination)["rows"], indent=2))
