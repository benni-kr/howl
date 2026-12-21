import json
import logging
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from backend.run_record import record_evaluation
from core_engine.cut_verifier import verify_shape_cuts
from core_engine.hashing import generate_canonical_data
from core_engine.optimality import Evidence, assess_stored, assess_subgraph, decode_sequence
from core_engine.submission import VerifiedSubmission, saved_proof, verify_submission

_DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "backend" / "howl.db"


def get_db_path():
    """Use a dedicated tablebase when the web API has a separate database."""
    path = os.getenv("HOWL_TABLEBASE") or os.getenv("DATABASE_URL") or str(_DEFAULT_DB_PATH)
    if path.startswith("sqlite:///"):
        return path.removeprefix("sqlite:///")
    if "://" in path:
        raise ValueError("AlphaWolf requires a local SQLite path. Set HOWL_TABLEBASE.")
    return path


# SQLite data_version changes when another connection commits. Revalidate
# hits and misses together, including changes made by other workers or the API.
_cache_version = None
_MISS_CACHE_LIMIT = 100_000
_hit_cache = {}
_miss_cache = set()

# Persistent read connection, guarded by PID so forked workers reopen their own.
_read_conn = None
_read_conn_pid = None
_read_conn_path = None


def reset_cache():
    """Release the worker's connection before changing databases or snapshots."""
    global _read_conn, _read_conn_pid, _read_conn_path, _cache_version
    _cache_version = None
    if _read_conn is not None:
        _read_conn.close()
    _read_conn = _read_conn_pid = _read_conn_path = None
    _hit_cache.clear()
    _miss_cache.clear()


def get_db_connection(*, write=False):
    path = get_db_path()
    if os.getenv("HOWL_TABLEBASE_READONLY") == "1":
        # An upsert can be a no-op. Reject the attempt even without SQL writes.
        if write:
            raise sqlite3.OperationalError("attempt to write a readonly database")
        return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    return sqlite3.connect(path)


def _get_read_connection():
    global _read_conn, _read_conn_pid, _read_conn_path
    pid = os.getpid()
    db_path = (get_db_path(), os.getenv("HOWL_TABLEBASE_READONLY"))
    if _read_conn is None or _read_conn_pid != pid or _read_conn_path != db_path:
        reset_cache()
        _read_conn = get_db_connection()
        _read_conn_pid = pid
        _read_conn_path = db_path
    return _read_conn


def _invalidate_cache(shape_hash: str):
    _miss_cache.clear()
    _hit_cache.pop(shape_hash, None)


def query_tablebase(fragments: list) -> dict:
    """Return checked small ranks or provisional larger records.

    Pass a graph for a geometry-matched lookup. String keys identify stored
    records only. Search always supplies the actual cells.
    """
    if not fragments:
        return {}

    requested = {}
    for fragment in fragments:
        if isinstance(fragment, str):
            requested.setdefault(fragment, None)
        else:
            data = generate_canonical_data(
                [{"x": int(x), "y": int(y)} for x, y in fragment.vertices]
            )
            requested[data["hash"]] = data.get("shape_str")
    return _lookup(requested)


def lookup_shape(vertices, *, with_proof=False):
    """Match both the canonical key and the full geometry before pruning."""
    cells = frozenset((int(x), int(y)) for x, y in vertices)
    data = generate_canonical_data([{"x": x, "y": y} for x, y in cells])
    key = data["hash"]
    hit = _lookup({key: data.get("shape_str")}).get(key)
    if hit and hit["is_optimal"] and with_proof:
        moves = saved_proof(cells, hit["best_rank"], _hit_cache[key][3])
        if moves is None:
            return None
        hit["proof"] = moves
    return hit


def _lookup(requested: dict) -> dict:
    global _cache_version
    connection = _get_read_connection()
    version = connection.execute("PRAGMA data_version").fetchone()[0]
    if version != _cache_version:
        _hit_cache.clear()
        _miss_cache.clear()
        _cache_version = version

    missing = [key for key in requested if key not in _hit_cache and key not in _miss_cache]
    if missing:
        placeholders = ",".join("?" for _ in missing)
        try:
            rows = connection.execute(
                f"""SELECT hash, shape_str, best_rank, best_cut_sequence
                    FROM subgraph_dictionary WHERE hash IN ({placeholders})""",
                missing,
            )
        except sqlite3.OperationalError as exc:
            if (
                str(exc) == "no such table: subgraph_dictionary"
                and os.getenv("HOWL_TABLEBASE_READONLY") != "1"
            ):
                return {}
            raise

        for key, geometry, rank, raw in rows:
            evidence, sequence = assess_stored(key, geometry, rank, decode_sequence(raw))
            if evidence is not Evidence.UNVERIFIED:
                _hit_cache[key] = (
                    geometry,
                    rank,
                    evidence.proves_optimum,
                    sequence if evidence.proves_optimum else None,
                )
        if len(_miss_cache) + len(missing) > _MISS_CACHE_LIMIT:
            _miss_cache.clear()
        _miss_cache.update(key for key in missing if key not in _hit_cache)

    results = {}
    for key, expected in requested.items():
        hit = _hit_cache.get(key)
        if hit is not None:
            geometry, rank, optimal, _ = hit
            if expected is None or expected == geometry:
                results[key] = {"best_rank": rank, "is_optimal": optimal}
    return results


def upsert_subgraph(
    shape_hash: str,
    shape_str: str,
    best_rank: int,
    best_cut_sequence: list,
    discovered_by="alphawolf",
):
    """Check a standalone import before it can enter the dictionary."""
    cells = frozenset(
        (int(x), int(y)) for x, y in (pair.split(",") for pair in shape_str.split("|"))
    )
    proof = verify_shape_cuts(cells, best_cut_sequence, claimed_score=best_rank)
    canonical = generate_canonical_data([{"x": x, "y": y} for x, y in cells])
    if sum(parent is None for parent in proof.parents.values()) != 1 or (
        canonical["hash"],
        canonical["shape_str"],
    ) != (shape_hash, shape_str):
        raise ValueError("Invalid standalone geometry")
    with closing(get_db_connection(write=True)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        _write_shape(conn, shape_hash, shape_str, best_rank, best_cut_sequence, discovered_by)
    _invalidate_cache(shape_hash)


def _write_shape(conn, shape_hash, shape_str, best_rank, best_cut_sequence, discovered_by):
    evidence = assess_subgraph(shape_hash, shape_str, best_rank, best_cut_sequence)
    if evidence is Evidence.UNVERIFIED:
        raise ValueError("Invalid derived discovery")
    optimal = evidence.proves_optimum
    sequence_json = json.dumps(best_cut_sequence)
    row = conn.execute(
        "SELECT shape_str, best_rank, best_cut_sequence, is_optimal FROM subgraph_dictionary WHERE hash = ?",
        (shape_hash,),
    ).fetchone()
    if row is not None and row[0] not in (None, shape_str):
        raise ValueError("Stored geometry does not match the requested shape")
    if row is None:
        conn.execute(
            """INSERT INTO subgraph_dictionary
               (hash, shape_str, best_rank, is_optimal, best_cut_sequence, discovered_by, last_updated)
               VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
            (shape_hash, shape_str, best_rank, optimal, sequence_json, discovered_by),
        )
    elif best_rank < row[1]:
        conn.execute(
            """UPDATE subgraph_dictionary SET shape_str = ?, best_rank = ?, is_optimal = ?,
               best_cut_sequence = ?, discovered_by = ?, last_updated = CURRENT_TIMESTAMP
               WHERE hash = ?""",
            (shape_str, best_rank, optimal, sequence_json, discovered_by, shape_hash),
        )
    elif best_rank == row[1]:
        old = decode_sequence(row[2])
        stored, _ = assess_stored(shape_hash, row[0], best_rank, old)
        if old is not None and stored is not Evidence.UNVERIFIED:
            if row[3] == optimal:
                return
            sequence_json = row[2]
        conn.execute(
            """UPDATE subgraph_dictionary SET shape_str = ?, is_optimal = ?,
               best_cut_sequence = ? WHERE hash = ?""",
            (shape_str, optimal, sequence_json, shape_hash),
        )


def upsert_grid_solution(
    m: int, n: int, rank: int, cut_sequence: list, solver_name: str = "alphawolf"
):
    """Check all coordinates and evidence before opening one write transaction."""
    solution = verify_submission(m, n, cut_sequence, claimed_score=rank, legacy_singletons=True)
    _persist(solution, solver_name)


def _persist(solution: VerifiedSubmission, solver_name: str):
    with closing(get_db_connection(write=True)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        solver_name=record_evaluation(conn,solution,solver_name)
        for key, data in solution.discoveries.items():
            _write_shape(conn, key, data["shape_str"], data["rank"], data["sequence"], solver_name)
        conn.execute(
            """INSERT INTO grid_solutions (m,n,rank,solver_name,cut_sequence,created_at)
               VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)
               ON CONFLICT(m,n,solver_name) DO UPDATE SET
                 rank=excluded.rank, cut_sequence=excluded.cut_sequence, created_at=CURRENT_TIMESTAMP
               WHERE excluded.rank < grid_solutions.rank""",
            (solution.m, solution.n, solution.score, solver_name, json.dumps(solution.actions)),
        )
    for key in solution.discoveries:
        _invalidate_cache(key)


def validate_and_upsert_solution(
    m: int, n: int, final_rank: int, final_sequence: list, solver_name: str = "alphawolf"
) -> bool:
    """Return whether verification and persistence succeeded, including ties."""
    try:
        upsert_grid_solution(m, n, final_rank, final_sequence, solver_name)
    except (ValueError, sqlite3.Error) as exc:
        print(f"Warning: could not save solution for {m}x{n}: {exc}")
        return False
    return True


def verify_training_result(m: int, n: int, rank: int, discoveries: list, solver_name: str) -> bool:
    """Only verified games may supply model targets, including in read-only training."""
    if not discoveries:
        return False
    try:
        result = verify_submission(
            m, n, discoveries[0][2], claimed_score=rank, legacy_singletons=True
        )
    except ValueError:
        return False
    if os.getenv("HOWL_TABLEBASE_READONLY") != "1":
        try:
            _persist(result, solver_name)
        except (sqlite3.Error, ValueError) as exc:
            logging.getLogger(__name__).warning("Verified game could not be stored: %s", exc)
    return True
