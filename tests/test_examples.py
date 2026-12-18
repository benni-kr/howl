"""Cross-language examples capture current behavior. They are not optimality claims."""

import json
from pathlib import Path

import pytest

from core_engine.graph_logic import GridGraph
from core_engine.replay_engine import (
    _normalize_sequence,
    canonicalize_grid_solution,
    replay_and_extract_subgraphs,
)

CASES = json.loads((Path(__file__).parents[1] / "fixtures/replays.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_example(case):
    m, n = case["grid"]
    moves = case["moves"]
    canonical = canonicalize_grid_solution(m, n, moves)
    assert canonical[:2] == (max(m, n), min(m, n))
    for board in [(m, n, moves), canonical]:
        if case.get("reject") == "invalid-cut":
            with pytest.raises(ValueError, match="Invalid cut target"):
                replay_and_extract_subgraphs(*board)
        else:
            _, score = replay_and_extract_subgraphs(*board)
            if case.get("reject") == "incomplete":
                assert score >= 999999
            else:
                assert score == case["score"]

    # Live pieces exclude auto-completed singletons. Old recordings may carry
    # redundant actions for them, which are absent from the visible timeline.
    live = [(GridGraph(m, n), 0)]
    states = []
    for move in _normalize_sequence(moves):
        if move["t"] in ("v", "i") and len(move["v"]) == 1:
            continue
        coords = {tuple(v) for v in move["v"]}
        target = next((piece for piece in live if coords <= piece[0].vertices), None)
        if target is None:
            assert case.get("reject") == "invalid-cut"
            break
        graph, cost = target
        live.remove(target)
        if move["t"] == "c":
            graph.apply_cut_set(coords)
            live.extend(
                (g, cost + len(coords))
                for g in graph.get_disconnected_subgraphs()
                if len(g.vertices) > 1
            )
        else:
            assert graph.vertices == coords
        state = [[base, sorted(x * n + y for x, y in g.vertices)] for g, base in live]
        states.append(sorted(state, key=lambda row: row[1]))
    assert states == case["states"]
