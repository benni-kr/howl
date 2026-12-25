"""Test the temporary capture boundary without accessing a configured application DB."""

import os
from contextlib import closing
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from tools import export_scores
from tools.snapshot import read_only, restore

EXPECTED = ("on", "repeatable read", None, None, None, None)
GRID = (1, 1, 1, 1, "🐺", "[]", None)
SHAPE = ("unknown", None, 2, None, "guest", None)


def source(settings=EXPECTED):
    pg = MagicMock()
    check, grids, shapes = (MagicMock() for _ in range(3))
    pg.cursor.side_effect = [check, grids, shapes]
    check.__enter__.return_value.fetchone.return_value = settings
    grids.__enter__.return_value.__iter__.return_value = [GRID]
    shapes.__enter__.return_value.__iter__.return_value = [SHAPE]
    return pg


def check_copy(folder):
    restored = folder.parent / "restored.db"
    restore(folder, restored)
    with closing(read_only(restored)) as db:
        assert db.execute("SELECT * FROM grid_solutions").fetchall() == [GRID]
        assert db.execute("SELECT * FROM subgraph_dictionary").fetchall() == [SHAPE]


def test_capture_is_private_rehearsable_and_never_overwrites(tmp_path):
    folder = tmp_path / "export"
    pg = source()
    assert export_scores.capture(pg, folder) == {"grid_solutions": 1, "subgraph_dictionary": 1}
    pg.set_session.assert_called_once_with(isolation_level="REPEATABLE READ", readonly=True)
    with pytest.raises(FileExistsError):
        export_scores.capture(pg, folder)
    check_copy(folder)


@pytest.mark.parametrize("index", range(len(EXPECTED)))
def test_wrong_transaction_or_new_tables_stop_before_copy(tmp_path, index):
    settings: list[str | None] = list(EXPECTED)
    settings[index] = "unexpected"
    pg = source(tuple(settings))
    with pytest.raises(export_scores.ExportError):
        export_scores.capture(pg, tmp_path / "export")
    assert pg.cursor.call_count == 1
    assert not list(tmp_path.iterdir())


def test_failed_second_table_leaves_no_snapshot(tmp_path):
    pg = source()
    pg.cursor.side_effect = [next(pg.cursor.side_effect), next(pg.cursor.side_effect), OSError()]
    with pytest.raises(OSError):
        export_scores.capture(pg, tmp_path / "export")
    assert not list(tmp_path.iterdir())


def test_credentials_stay_local(monkeypatch):
    driver = MagicMock()
    monkeypatch.setattr(export_scores, "import_module", lambda _: driver)
    monkeypatch.setattr(export_scores.getpass, "getpass", lambda _: "fake/special@value")
    with pytest.raises(export_scores.ExportError):
        export_scores.connect("example.pooler.supabase.com.invalid", "postgres.test")
    driver.connect.assert_not_called()
    export_scores.connect("example.pooler.supabase.com", "postgres.test")
    args = driver.connect.call_args.kwargs
    assert args["sslmode"] == "verify-full" and args["sslrootcert"] == driver.where()
    assert args["password"] == "fake/special@value"


@pytest.mark.skipif(not os.getenv("HOWL_TEST_POSTGRES"), reason="PostgreSQL CI service only")
def test_capture_postgres(tmp_path, monkeypatch):
    driver = pytest.importorskip("psycopg2")
    schema = "howl_capture_" + uuid4().hex
    monkeypatch.setattr(export_scores, "SCHEMA", schema)
    with closing(driver.connect(os.environ["HOWL_TEST_POSTGRES"])) as pg:
        with pg, pg.cursor() as cur:
            cur.execute(f"CREATE SCHEMA {schema}")
            cur.execute(f"""CREATE TABLE {schema}.grid_solutions
                (id int,m int,n int,rank int,solver_name text,cut_sequence json,created_at timestamp)""")
            cur.execute(f"""CREATE TABLE {schema}.subgraph_dictionary
                (hash text,shape_str text,best_rank int,best_cut_sequence jsonb,
                 discovered_by text,last_updated timestamp)""")
            cur.execute(f"INSERT INTO {schema}.grid_solutions VALUES (%s,%s,%s,%s,%s,%s,%s)", GRID)
            cur.execute(
                f"INSERT INTO {schema}.subgraph_dictionary VALUES (%s,%s,%s,%s,%s,%s)", SHAPE
            )
        try:
            export_scores.capture(pg, tmp_path / "export")
            check_copy(tmp_path / "export")
        finally:
            pg.set_session(readonly=False)
            with pg, pg.cursor() as cur:
                cur.execute(f"DROP SCHEMA {schema} CASCADE")
