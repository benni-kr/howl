import assert from "node:assert/strict";
import test from "node:test";
import examples from "../../fixtures/replays.json";
import { decompactSequence } from "../src/api/api";
import { sanitizeCutSequence } from "../src/hooks/useReplayEngine";
import { executeCutLocal, buildGridGraph } from "../src/utils/graphUtils";
import { isSubgraphOf } from "../src/utils/subgraphUtils";
import game, {
  initializeGame,
  applyCutResult,
  confirmGraphSelection,
  switchActiveGraph,
  removeSolvedSubgraphs,
  pullFromBankIfNeeded,
  selectIsGameWon,
  undoCut,
  redoCut,
} from "../src/state/gameSlice";

for (const example of examples) {
  test(example.id, () => {
    const [m, n] = example.grid;
    const moves = sanitizeCutSequence(decompactSequence(example.moves));
    let live = [buildGridGraph(m, n)];
    let score = 0;
    const states = [];
    const key = ({ x, y }) => x * n + y;
    const cells = (graph) => graph.vertices.map(key).sort((a, b) => a - b);
    for (const move of moves) {
      const index = live.findIndex((g) => cells(g).includes(key(move.vertices[0])));
      if (index < 0) {
        assert.equal(example.reject, "invalid-cut");
        assert.throws(() => executeCutLocal(live[0], move.vertices), /not in the active graph/);
        break;
      }
      const [target] = live.splice(index, 1);
      if (move.type === "cut") {
        for (const part of executeCutLocal(target, move.vertices)) {
          part.baseRank = target.baseRank + move.vertices.length;
          if (part.vertices.length === 1) score = Math.max(score, part.baseRank + 1);
          else live.push(part);
        }
      } else if (move.type === "vaporize") {
        score = Math.max(score, target.baseRank + move.optimal_rank);
      } else {
        assert(
          live.some(
            (g) => g.baseRank >= target.baseRank && isSubgraphOf(target.vertices, g.vertices),
          ),
        );
      }
      states.push(live.map((g) => [g.baseRank, cells(g)]).sort((a, b) => a[1][0] - b[1][0]));
    }
    assert.deepEqual(states, example.states);
    if (example.reject) assert(live.length > 0);
    else assert.equal(score, example.score);
  });
}

test("Redux bank swap, finish, undo and redo", () => {
  const example = examples.find((e) => e.id === "bank-swap");
  const [m, n] = example.grid;
  let state = game(undefined, initializeGame({ m, n }));
  const dispatch = (action) => {
    state = game(state, action);
  };
  for (const [step, move] of decompactSequence(example.moves).entries()) {
    const cutSet = move.vertices;
    const subgraphs = executeCutLocal(state.activeGraph, cutSet);
    dispatch(applyCutResult({ subgraphs, cutSet }));
    dispatch(removeSolvedSubgraphs());
    dispatch(pullFromBankIfNeeded());
    if (step + 1 === example.swapAfter) {
      dispatch(confirmGraphSelection(0));
      dispatch(switchActiveGraph(0));
      assert.equal(state.bankedGraphs.length, 1);
      assert.equal(state.activeGraph.vertices.length, 3);
    }
  }
  assert.equal(state.maxRank, example.score);
  assert(selectIsGameWon(state));
  dispatch(undoCut());
  assert(!selectIsGameWon(state));
  dispatch(redoCut());
  assert(selectIsGameWon(state));
  assert.equal(state.maxRank, example.score);
});

test("local cut timings on the same column split", () => {
  for (const size of [5, 20, 50, 100]) {
    const board = buildGridGraph(size, size);
    const cut = board.vertices.filter((v) => v.y === Math.floor(size / 2));
    const timings = [];
    for (let i = 0; i < 23; ++i) {
      const start = performance.now();
      const parts = executeCutLocal(board, cut);
      if (i >= 3) timings.push(performance.now() - start);
      assert.equal(parts.length, 2);
      assert.equal(parts[0].vertices.length + parts[1].vertices.length, size * (size - 1));
    }
    timings.sort((a, b) => a - b);
    console.log(`split ${size} p50=${timings[9].toFixed(2)}ms p95=${timings[18].toFixed(2)}ms`);
  }
});
