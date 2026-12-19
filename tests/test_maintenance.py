"""Maintenance scripts must import quietly and work without a project database."""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.models import Base, GridSolution, SubgraphDictionary

ROOT = Path(__file__).resolve().parents[1]


def run_script(tmp_path, *args):
    return subprocess.run(
        [sys.executable, "-B", *args],
        cwd=tmp_path,
        env={
            **os.environ,
            "DATABASE_URL": f"sqlite:///{tmp_path / 'fixture.db'}",
            "PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "core_engine")]),
        },
        check=True,
        text=True,
        capture_output=True,
        timeout=30,
    )


def test_imports_do_not_run_jobs(tmp_path):
    modules = sorted((ROOT / "backend/scripts").glob("*.py"))
    imports = "\n".join(f"import backend.scripts.{path.stem}" for path in modules)
    assert not run_script(tmp_path, "-c", imports).stdout
    assert not list(tmp_path.iterdir())


def test_legacy_replay_migration(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'fixture.db'}")
    Base.metadata.create_all(engine)
    verbose = [{"type": "cut", "vertices": [{"x": 1, "y": 0}]}]
    mixed = [*verbose, {"type": "unknown"}]
    expected = [{"t": "c", "v": [[1, 0]]}]
    with Session(engine) as db:
        db.add(GridSolution(id=1, m=3, n=1, solver_name="fixture", rank=2, cut_sequence=verbose))
        db.add(GridSolution(id=2, m=3, n=1, solver_name="legacy", rank=2, cut_sequence=mixed))
        db.add(SubgraphDictionary(hash="path", best_rank=2, best_cut_sequence=verbose))
        db.commit()
    engine.dispose()
    for _ in range(2):
        run_script(tmp_path, str(ROOT / "backend/scripts/migrate_sequences.py"))
        with Session(engine) as db:
            saved = db.get(GridSolution, 1)
            legacy = db.get(GridSolution, 2)
            path = db.get(SubgraphDictionary, "path")
            assert saved and saved.cut_sequence == expected
            assert legacy and legacy.cut_sequence == mixed
            assert path and path.best_cut_sequence == expected
        engine.dispose()
