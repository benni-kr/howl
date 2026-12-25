"""One-time, read-only capture of the pre-account HOWL tables for offline replay."""

import getpass
import re
import sqlite3
import sys
import warnings
from contextlib import closing
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.snapshot import backup

# Keep the raw JSON (including malformed legacy actions) for the offline verifier.
# No old exactness flags, credentials, reports or account tables enter this copy.
SCHEMA = "public"
TABLES = {
    "grid_solutions": (
        "id INTEGER PRIMARY KEY,m INTEGER,n INTEGER,rank INTEGER,solver_name TEXT,"
        "cut_sequence TEXT,created_at TEXT",
        "id,m,n,rank,solver_name,cut_sequence::text,created_at::text",
    ),
    "subgraph_dictionary": (
        "hash TEXT PRIMARY KEY,shape_str TEXT,best_rank INTEGER,best_cut_sequence TEXT,"
        "discovered_by TEXT,last_updated TEXT",
        "hash,shape_str,best_rank,best_cut_sequence::text,discovered_by,last_updated::text",
    ),
}


class ExportError(ValueError):
    """A message safe to display in the terminal."""


def capture(connection, folder: Path) -> dict:
    """Read both tables in one snapshot. Only the local SQLite copy is writable."""
    if folder.exists():
        raise FileExistsError(folder)
    folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    connection.set_session(isolation_level="REPEATABLE READ", readonly=True)
    with TemporaryDirectory(dir=folder.parent) as tmp:
        path = Path(tmp) / "scores.db"
        with connection, closing(sqlite3.connect(path)) as local, local:
            with connection.cursor() as cursor:
                cursor.execute(f"""SELECT current_setting('transaction_read_only'),
                    current_setting('transaction_isolation'),
                    to_regclass('{SCHEMA}.verified_runs'), to_regclass('{SCHEMA}.shape_revisions'),
                    to_regclass('{SCHEMA}.players'), to_regclass('{SCHEMA}.login_sessions')""")
                if cursor.fetchone() != ("on", "repeatable read", None, None, None, None):
                    raise ExportError("Expected read-only pre-account HOWL database")
            for table, (schema, columns) in TABLES.items():
                local.execute(f"CREATE TABLE {table} ({schema})")
                params = ",".join("?" for _ in columns.split(","))
                with connection.cursor(name="export_" + table) as rows:
                    rows.execute(f"SELECT {columns} FROM {SCHEMA}.{table} ORDER BY 1")
                    local.executemany(f"INSERT INTO {table} VALUES ({params})", iter(rows))
        return backup(path, folder)["rows"]


def connect(host: str, user: str):
    if not re.fullmatch(r"[a-z0-9-]+\.pooler\.supabase\.com", host) or not re.fullmatch(
        r"postgres\.[a-z0-9]+", user
    ):
        raise ExportError("Expected Session pooler host and user")
    # PostgreSQL is optional for local SQLite development.
    driver = import_module("psycopg2")
    roots = import_module("certifi").where()
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass("Database password (hidden): ")
    if not password:
        raise ExportError("Password required")
    return driver.connect(
        host=host,
        user=user,
        dbname="postgres",
        port=5432,
        password=password,
        sslmode="verify-full",
        sslrootcert=roots,
        connect_timeout=15,
    )


def main():
    folder = Path(".howl/supabase-scores")
    if folder.exists():
        sys.exit(f"{folder} already exists. Move it aside to take another snapshot.")
    print("Use the Supabase Session pooler parameters on port 5432.")
    host = input("Host only: ").strip()
    user = input("User (postgres.<project ref>): ").strip()
    try:
        with closing(connect(host, user)) as connection:
            rows = capture(connection, folder)
    except ImportError:
        sys.exit("Install psycopg2-binary and certifi in the local environment.")
    except ExportError as error:
        sys.exit(str(error))
    except Exception as error:
        # Never put a libpq diagnostic, database row or connection details in logs.
        sys.exit(f"Export failed ({type(error).__name__}). Check pooler settings and schema.")
    print(f"Private snapshot saved in {folder}. Rows {rows}")


if __name__ == "__main__":
    main()
