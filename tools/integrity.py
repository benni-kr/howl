"""Generate reproducible replays and compare the verifier, AlphaWolf and TypeScript."""

import argparse
import json
import os
import subprocess
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from random import Random

from fastapi import HTTPException
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from alphawolf.db.tablebase import verify_training_result
from backend.models import Base, GridSolution, ShapeRevision, SubgraphDictionary, VerifiedRun
from backend.schemas import SolutionCreate
from backend.services.subgraph_service import checked_shape
from core_engine.cut_verifier import verify_grid_cuts
from core_engine.graph_logic import GridGraph
from core_engine.grid_bounds import get_lower_bound
from core_engine.submission import verify_submission
from tools.snapshot import read_only

ROOT = Path(__file__).resolve().parents[1]


def components(cells):
    """Small independent oracle. Join all pairs one Manhattan unit apart."""
    left = set(cells)
    while left:
        group = {min(left)}
        left -= group
        while more := {
            p for p in left if any(abs(x - p[0]) + abs(y - p[1]) == 1 for x, y in group)
        }:
            left -= more
            group |= more
        yield group


def plain(rng, cells):
    if len(cells) == 1:
        return [], 1
    cut = rng.sample(sorted(cells), rng.randint(1, min(4, len(cells) - 1)))
    children = list(components(cells - set(cut)))
    rng.shuffle(children)
    actions = [{"t": "c", "v": [list(c) for c in cut]}]
    scores = []
    for child in children:
        moves, score = plain(rng, child)
        actions.extend(moves)
        scores.append(score)
    return actions, len(cut) + max(scores)


def rectangle(m, n):
    return {(x, y) for x in range(m) for y in range(n)}


def assisted(rng, subset):
    # A column separates equal rectangles or a proper subset. Both inherit
    # the same cost and the representative carries its full construction.
    w, h = rng.randint(2, 4), rng.randint(1, 4)
    left = sorted(rectangle(w, h))
    rng.shuffle(left)
    right = {(w + 1 + x, y) for x, y in rectangle(w + int(subset), h)}
    proof, rank = plain(rng, right)
    actions = [
        {"t": "c", "v": [[w, y] for y in range(h)]},
        {
            "t": "s" if subset else "i",
            "v": [list(c) for c in left],
            "image": [[2 * w - x, h - 1 - y] for x, y in left],
        },
        {"t": "v", "v": [list(c) for c in sorted(right)], "r": rank, "proof": proof},
    ]
    return 2 * w + 1 + int(subset), h, actions, h + rank


def transform(m, n, moves, variant):
    """Reflect, transpose and reverse simultaneous cuts and paired image lists."""

    def points(coords):
        result = []
        for x, y in reversed(coords):
            if variant & 1:
                x = m - 1 - x
            if variant & 2:
                y = n - 1 - y
            result.append([y, x] if variant & 4 else [x, y])
        return result

    mapped = deepcopy(moves)
    for move in mapped:
        move["v"] = points(move["v"])
        if "image" in move:
            move["image"] = points(move["image"])
        for child in move.get("proof", []):
            child["v"] = points(child["v"])
    return (n, m, mapped) if variant & 4 else (m, n, mapped)


def states(m, n, moves):
    """Independent expected live components and completed scores after every step."""
    live = [(rectangle(m, n), 0)] if m * n > 1 else []
    best = int(not live)

    def frame():
        parts = [[base, sorted(x * n + y for x, y in group)] for group, base in live]
        return [best, sorted(parts, key=lambda item: item[1][0])]

    yield frame()
    for move in moves:
        cells = set(map(tuple, move["v"]))
        item = next(pair for pair in live if cells <= pair[0])
        live.remove(item)
        piece, base = item
        if move["t"] == "c":
            base += len(cells)
            for child in components(piece - cells):
                if len(child) == 1:
                    best = max(best, base + 1)
                else:
                    live.append((child, base))
        elif move["t"] == "v":
            best = max(best, base + move["r"])
        yield frame()
    assert not live


def agent_game(rng, m, n):
    """Drive real single-cell AlphaWolf transitions, including duplicate fragments."""
    from alphawolf.envs.howl_env import HowlEnv

    env = HowlEnv(m, n, generate=False)

    def play(cells):
        if len(cells) == 1:
            return [], 1
        env.graph = GridGraph.from_cells(frozenset(cells))
        env.cuts_in_turn.clear()
        x, y = rng.choice(sorted(env.get_legal_coords()))
        _, reward, done, _, info = env.step(x * n + y, compute_obs=False)
        pieces = info.get("fragments", []) if done else [env.graph]
        duplicates = info.get("duplicates", [])
        assert isinstance(pieces, list) and isinstance(duplicates, list)
        groups = [part.vertices for part in pieces + duplicates]
        expected = list(components(cells - {(x, y)}))
        assert reward == -1 and sorted(map(sorted, groups)) == sorted(map(sorted, expected))
        moves = [{"t": "c", "v": [[x, y]]}]
        children = []
        for group in sorted(groups, key=min):
            branch, rank = play(group)
            moves.extend(branch)
            children.append(rank)
        return moves, 1 + max(children)

    return play(rectangle(m, n))


def cases(seed, rounds):
    rng = Random(seed)
    yield 1, 1, [], 1
    for _ in range(rounds):
        m, n = rng.randint(2, 6), rng.randint(1, 6)
        yield m, n, *agent_game(rng, m, n)
        moves, score = plain(rng, rectangle(m, n))
        for w, h, log, rank in [(m, n, moves, score), assisted(rng, False), assisted(rng, True)]:
            yield w, h, log, rank
            for variant in range(8):
                yield *transform(w, h, log, variant), rank


def invalid(moves, score):
    yield moves, score + 1
    if not moves:
        return
    yield moves[:-1], score
    repeated = deepcopy(moves)
    repeated[0]["v"].append(repeated[0]["v"][0])
    yield repeated, score
    if moves[-1]["t"] == "v":
        for index, field in [(1, "image"), (2, "proof")]:
            missing = deepcopy(moves)
            del missing[index][field]
            yield missing, score
        changed = deepcopy(moves)
        changed[-1]["r"] += 1
        yield changed, score


def check_case(db, m, n, moves, score):
    from backend.routes.game import submit_solution
    from backend.services.identity import Actor

    assert get_lower_bound(m, n) <= score
    result = verify_submission(m, n, moves, claimed_score=score)
    expanded = verify_grid_cuts(m, n, result.certificate.plain_actions(), claimed_score=score)
    assert expanded.parents == result.certificate.parents
    verify_submission(result.m, result.n, result.actions, claimed_score=score)
    for key, data in result.discoveries.items():
        checked_shape(key, data["shape_str"], data["rank"], data["sequence"])
    assert verify_training_result(m, n, score, [(None, score, moves)], "fixture")
    rejected = 0
    for actions, rank in invalid(moves, score):
        assert not verify_training_result(m, n, rank, [(None, rank, actions)], "fixture")
        body = SolutionCreate(m=m, n=n, cut_sequence=actions, achieved_rank=rank)
        try:
            submit_solution(body, Actor("fixture", "player", "Fixture"), db)
        except HTTPException as error:
            assert error.status_code == 400
            rejected += 1
        else:
            raise AssertionError("Invalid submission was accepted")
    return rejected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1601)
    parser.add_argument("--rounds", type=int, default=4)
    parser.add_argument(
        "--snapshot", type=Path, help="Also compare every run on a closed SQLite copy"
    )
    args = parser.parse_args()
    if not __debug__ or args.rounds < 1:
        parser.error("Use normal Python assertions and at least one round")
    print(f"Integrity seed {args.seed}, rounds {args.rounds}", flush=True)
    os.environ.update(
        HOWL_LOAD_DOTENV="0",
        HOWL_TABLEBASE_READONLY="1",
        HOWL_TABLEBASE=":memory:",
        DATABASE_URL="sqlite:///:memory:",
        DISCORD_WEBHOOK_URL="",
    )
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    corpus = []
    rejected = 0
    try:
        with Session(engine) as db:
            for i, (m, n, moves, score) in enumerate(cases(args.seed, args.rounds)):
                name = f"seed={args.seed} case={i}"
                try:
                    rejected += check_case(db, m, n, moves, score)
                    frames = list(states(m, n, moves))
                    assert frames[-1] == [score, []]
                    corpus.append(
                        json.dumps(dict(id=name, m=m, n=n, moves=moves, score=score, states=frames))
                    )
                except Exception as exc:
                    raise AssertionError(f"{name} {m}x{n} {score=} {moves=}") from exc
            for table in (VerifiedRun, ShapeRevision, GridSolution, SubgraphDictionary):
                assert db.scalar(select(func.count()).select_from(table)) == 0
    finally:
        engine.dispose()
    print(
        f"{len(corpus)} games checked, {rejected} invalid attempts rejected by both writers",
        flush=True,
    )
    if args.snapshot:
        from tools.verify_evidence import verify_file

        verify_file(args.snapshot)
        with closing(read_only(args.snapshot)) as source:
            for i, m, n, score, raw in source.execute(
                "SELECT id,m,n,rank,cut_sequence FROM verified_runs ORDER BY id"
            ):
                moves = json.loads(raw)
                assert verify_training_result(m, n, score, [(None, score, moves)], "fixture")
                corpus.append(json.dumps(dict(id=f"run {i}", m=m, n=n, moves=moves, score=score)))
    subprocess.run(["node", "tests/build.mjs", "parity"], cwd=ROOT / "frontend", check=True)
    subprocess.run(
        ["node", str(ROOT / ".howl/frontend/parity.cjs")],
        input="\n".join(corpus),
        text=True,
        check=True,
    )


if __name__ == "__main__":
    main()
