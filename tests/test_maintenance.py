"""Maintenance scripts must import quietly and work without a project database."""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.models import Base, SubgraphDictionary
from backend.scripts.legacy import GridSolution, LegacyBase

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
    LegacyBase.metadata.create_all(engine)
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


def test_rank_inventory_is_read_only_and_ignores_the_configured_database(tmp_path):
    import json

    from core_engine.hashing import generate_canonical_data
    from tools.snapshot import digest

    path = tmp_path / "snapshot.db"
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    LegacyBase.metadata.create_all(engine)
    with Session(engine) as db:
        for length, score, positions, flag in [(3, 3, [0, 1], True), (4, 3, [1, 2], False)]:
            data = generate_canonical_data([{"x": 0, "y": i} for i in range(length)])
            db.add(
                SubgraphDictionary(
                    hash=data["hash"],
                    shape_str=data["shape_str"],
                    best_rank=score,
                    is_optimal=flag,
                    best_cut_sequence=[{"t": "c", "v": [[0, i]]} for i in positions],
                )
            )
        db.add(SubgraphDictionary(hash="incomplete", best_rank=4, is_optimal=True))
        db.commit()
    engine.dispose()
    before = digest(path)
    output = run_script(tmp_path, "-m", "backend.scripts.migrate_rank4_induction", str(path))
    assert json.loads(output.stdout) == {
        "flagged": {"UPPER_BOUND": 1, "UNVERIFIED": 1},
        "unflagged": {"EXACT": 1},
    }
    assert digest(path) == before
    assert not (tmp_path / "fixture.db").exists()
