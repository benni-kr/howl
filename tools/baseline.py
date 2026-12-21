"""Reproduce the Phase 0 measurements in a disposable, offline process."""

import hashlib
import json
import math
import os
import platform
import random
import subprocess
import tempfile
import time
from contextlib import closing
from importlib.metadata import version
from pathlib import Path

from tools.snapshot import backup, digest, read_only

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "alphawolf/models/checkpoints/best_model.pt"
SEED = ROOT / "backend/scripts/seed.sql"
CONFIG = ROOT / "alphawolf/config.json"
FIXTURES = ROOT / "fixtures/replays.json"
SEED_NUMBER = 42


def measure(operation, count=20):
    def once():
        start = time.perf_counter()
        operation()
        return round(1000 * (time.perf_counter() - start), 3)

    first = once()
    samples = sorted(once() for _ in range(count))
    return {
        "first": first,
        "p50": samples[(count - 1) // 2],
        "p95": samples[math.ceil(0.95 * count) - 1],
    }


def source_hash():
    hasher = hashlib.sha256()
    for package in ["core_engine/core_engine", "backend", "alphawolf", "tools"]:
        for path in sorted((ROOT / package).rglob("*.py")):
            if {"venv", ".venv", "tests", "__pycache__"}.intersection(path.relative_to(ROOT).parts):
                continue
            hasher.update(path.relative_to(ROOT).as_posix().encode())
            hasher.update(path.read_bytes())
    return hasher.hexdigest()


def run(work: Path):
    # Configure before importing the app, SQLAlchemy engine or self-play code.
    db = work / "api.db"
    snapshot = work / "seed"
    os.environ.update(
        HOWL_LOAD_DOTENV="0",
        DATABASE_URL=f"sqlite:///{db}",
        HOWL_TABLEBASE=str(snapshot / "howl.db"),
        HOWL_TABLEBASE_READONLY="1",
        HOWL_RUN_DIR=str(work),
        DISCORD_WEBHOOK_URL="",
        AUTH_SECRET="benchmark-admin",
        GUEST_SECRET="benchmark-guest",
        OMP_NUM_THREADS="1",
        CUDA_VISIBLE_DEVICES="",
    )
    import numpy as np
    import torch
    from fastapi.testclient import TestClient

    from alphawolf.checkpoint import load_checkpoint
    from alphawolf.db import tablebase
    from alphawolf.envs.howl_env import HowlEnv
    from alphawolf.models.net import AlphaWolfNet
    from alphawolf.train import play_episode
    from backend.main import app, engine
    from core_engine.replay_engine import replay_and_extract_subgraphs
    from core_engine.submission import verify_submission

    random.seed(SEED_NUMBER)
    np.random.seed(SEED_NUMBER)
    torch.manual_seed(SEED_NUMBER)
    torch.set_num_threads(1)
    timings = {}
    scores = {}
    inputs = {
        "seed": SEED_NUMBER,
        "device": "cpu",
        "threads": 1,
        "simulations": 20,
        "batch": 1,
        "boards": [[4, 4], [4, 5]],
        "greedy": True,
        "noise": False,
        "sha256": {p.name: digest(p) for p in [MODEL, CONFIG, SEED, FIXTURES]},
        "source_sha256": source_hash(),
    }
    # This database has never been connected to the developer's data.
    with TestClient(app) as client:
        with closing(engine.raw_connection()) as conn:
            assert conn.driver_connection is not None
            conn.driver_connection.executescript(SEED.read_text().replace("::json", ""))
        inputs["seed_rows"] = backup(db, snapshot)["rows"]
        headers = {"Authorization": "Bearer benchmark-guest"}
        for size in (5, 20, 50, 100):
            vertices = [{"x": x, "y": y} for x in range(size) for y in range(size)]
            payload = {"subgraphs": [{"index": 0, "vertices": vertices}]}

            def lookup(payload=payload):
                r = client.post("/api/check_shapes", json=payload, headers=headers)
                r.raise_for_status()
                assert len(r.json()["results"]) == 1

            timings[f"api_lookup_{size}"] = measure(lookup)
        example = json.loads(FIXTURES.read_text())[0]
        payload = {
            "m": 2,
            "n": 2,
            "solver_name": "fixture",
            "cut_sequence": example["moves"],
            "achieved_rank": example["score"],
        }
        r = client.post("/api/submit_solution", json=payload, headers=headers)
        r.raise_for_status()
        assert r.json()["updated"]
        scores["api_diagonal"] = r.json()["solution"]["rank"]
        with closing(read_only(db)) as conn:
            key = conn.execute(
                "SELECT hash FROM subgraph_dictionary ORDER BY hash LIMIT 1"
            ).fetchone()[0]
            timings["sqlite_lookup"] = measure(
                lambda: conn.execute(
                    "SELECT best_rank FROM subgraph_dictionary WHERE hash=?", (key,)
                ).fetchone()
            )

    engine.dispose()
    path = [{"t": "c", "v": [[i, 0]]} for i in range(79)]
    timings["replay_79"] = measure(lambda: replay_and_extract_subgraphs(80, 1, path))
    scores["replay_79"] = replay_and_extract_subgraphs(80, 1, path)[1]
    model = AlphaWolfNet()
    load_checkpoint(str(MODEL), model, device="cpu")
    model.eval()
    for m, n in inputs["boards"]:
        start = time.perf_counter()
        trajectory, rank, records = play_episode(
            model,
            HowlEnv(m, n),
            num_simulations=inputs["simulations"],
            batch_size=inputs["batch"],
            greedy=True,
            add_exploration_noise=False,
        )
        timings[f"alphawolf_{m}x{n}"] = round(1000 * (time.perf_counter() - start), 2)
        assert records
        verify_submission(m, n, records[0][2], claimed_score=rank, legacy_singletons=True)
        scores[f"alphawolf_{m}x{n}"] = {"rank": rank, "moves": len(trajectory)}
    tablebase.reset_cache()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return {
        "base_commit": head.stdout.strip() or None,
        "machine": [platform.system(), platform.release(), platform.machine(), os.cpu_count()],
        "python": platform.python_version(),
        "versions": {
            p: version(p) for p in ["torch", "torch-geometric", "numpy", "fastapi", "sqlalchemy"]
        },
        "inputs": inputs,
        "provisional_scores": scores,
        "milliseconds": timings,
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="howl-baseline-") as directory:
        print(json.dumps(run(Path(directory)), indent=2))
