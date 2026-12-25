import assert from "node:assert/strict";
import test from "node:test";
import catalog from "../src/utils/gridBounds.json";
import { boundGap, getLowerBound, MAX_GRID_SIDE } from "../src/utils/gridBoundLookup";
import examples from "../../fixtures/replays.json";
import { signIn, signOut, cleanLink } from "../src/api/session";
import {
  shapeHint,
  checkShapes,
  compactSequence,
  decompactSequence,
  submitScore,
  submitIssue,
  fetchTopSolvers,
} from "../src/api/api";
import { sanitizeCutSequence } from "../src/hooks/useReplayEngine";
import { executeCutLocal, buildGridGraph } from "../src/utils/graphUtils";
import { compileReplay } from "../src/utils/replay";
import { findImage, isSubgraphOf } from "../src/utils/subgraphUtils";
import game, {
  initializeGame,
  dismissVictory,
  autoSolveMultipleGraphs,
  ignoreMultipleGraphs,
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

test("matrix maps every rectangle and transpose to the reviewed catalog", () => {
  assert.equal(MAX_GRID_SIDE, 100);
  assert.equal(catalog.version, 1);
  let count = 0;
  for (const [i, row] of catalog.rows.entries()) {
    const m = i + 1;
    for (const [offset, bound] of row.entries()) {
      const n = m + offset;
      assert.equal(getLowerBound(m, n), bound);
      assert.equal(getLowerBound(n, m), bound);
      count++;
    }
  }
  assert.equal(count, 5050);
  for (const side of [0, -1, 101, 2.5, true, "3", NaN]) {
    assert.throws(() => getLowerBound(1, side), RangeError);
    assert.throws(() => getLowerBound(side, 1), RangeError);
  }
});

test("bound gap distinguishes matching, larger and impossible ranks", () => {
  assert.equal(boundGap(4, 5, 8), 0);
  assert.equal(boundGap(6, 4, 8), 0);
  assert.equal(boundGap(4, 6, 9), 1);
  for (const rank of [7, 8.5, 25, NaN]) assert.equal(boundGap(4, 6, rank), null);
});

test("rotated and translated images preserve the original target order", () => {
  const small = [
    { x: 2, y: 4 },
    { x: 2, y: 3 },
    { x: 2, y: 5 },
  ];
  const large = [
    { x: 7, y: 8 },
    { x: 6, y: 8 },
    { x: 8, y: 8 },
    { x: 7, y: 9 },
  ];
  assert.deepEqual(findImage(small, large), [
    [7, 8],
    [8, 8],
    [6, 8],
  ]);
  assert.equal(findImage(small, large.slice(1)), null);
});

test("saved proof and copy image survive Redux, undo and replay serialization", () => {
  let state = game(undefined, initializeGame({ m: 7, n: 1 }));
  const cutSet = [{ x: 3, y: 0 }];
  const subgraphs = executeCutLocal(state.activeGraph, cutSet).sort(
    (a, b) => a.vertices[0].x - b.vertices[0].x,
  );
  state = game(state, applyCutResult({ subgraphs, cutSet }));
  const image = findImage(state.activeGraph.vertices, state.recentCutGraphs[0].vertices);
  state = game(state, ignoreMultipleGraphs({ targets: [{ location: "active", image }] }));
  const proof = [{ t: "c", v: [[5, 0]] }];
  state = game(
    state,
    autoSolveMultipleGraphs({ targets: [{ location: "active", optimalRank: 2, proof }] }),
  );
  assert.equal(state.maxRank, 3);
  assert(selectIsGameWon(state));
  state = game(game(state, undoCut()), redoCut());
  const compact = compactSequence(state.cutsApplied);
  assert.deepEqual(compact[1].image, image);
  assert.deepEqual(compact[2].proof, proof);
  assert.deepEqual(compactSequence(decompactSequence(compact)), compact);
  assert.throws(
    () =>
      compactSequence(
        decompactSequence([
          {
            t: "i",
            v: [
              [1, 0],
              [2, 0],
            ],
          },
        ]),
      ),
    /evidence/,
  );
});

test("links discard credentials and keep replay IDs", () => {
  const url = new URL("https://howl.invalid/replay/3/1/A?access=private&token=private&run=15");
  cleanLink(url);
  assert.equal(url.search, "?run=15");
  for (const query of ["guest=1", "access=howl-guest"]) {
    const link = new URL("https://howl.invalid/?" + query);
    cleanLink(link);
    assert.equal(link.search, "");
  }
});

test("only the session identifies the reporter and solver", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    calls.push({ url, init });
    if (url.endsWith("/auth/player"))
      return Response.json({ actor: { role: "player", alias: "Example" }, token: "opaque" });
    return Response.json({});
  });
  await signIn("player", "Example");
  const fork = { parent_id: 7, prefix_steps: 1 };
  await submitScore(
    3,
    1,
    3,
    decompactSequence([
      { t: "c", v: [[0, 0]] },
      { t: "c", v: [[1, 0]] },
    ]),
    fork,
  );
  await submitIssue("Bug", "Report", null);
  await signOut();
  assert.deepEqual(JSON.parse(calls[0].init.body), { username: "Example" });
  for (const { url, init } of calls.slice(1)) {
    assert.equal(init.headers.get("Authorization"), "Bearer opaque");
    assert.equal(url.includes("opaque"), false);
    assert.equal(init.redirect, "error");
  }
  const score = JSON.parse(calls[1].init.body);
  assert.deepEqual(score.fork, fork);
  assert.equal("solver_name" in score, false);
  assert.equal("created_by" in JSON.parse(calls[2].init.body), false);
  assert.equal(calls[3].url, "/api/auth/logout");
});

test("starting a fresh grid clears fork attribution", () => {
  const initial = game(undefined, initializeGame({ m: 3, n: 1 }));
  const fork = { parent_id: 1, prefix_steps: 1 };
  const reset = game({ ...initial, fork }, initializeGame({ m: 4, n: 1 }));
  assert.equal(reset.fork, undefined);
});

test("one cell is already complete and has a rank of one", () => {
  const state = game(undefined, initializeGame({ m: 1, n: 1 }));
  assert(selectIsGameWon(state));
  assert.equal(state.maxRank, 1);
  assert.deepEqual(state.cutsApplied, []);
  const reviewed = game(state, dismissVictory());
  assert(reviewed.victoryDismissed && selectIsGameWon(reviewed));
  assert(!game(reviewed, initializeGame({ m: 1, n: 1 })).victoryDismissed);
});

test("local cuts require a nonempty proper set of distinct cells", () => {
  const board = buildGridGraph(2, 1);
  const [v] = board.vertices;
  for (const invalid of [[], [v, v], board.vertices])
    assert.throws(() => executeCutLocal(board, invalid));
});

test("seeking across a long replay retains earlier tree and fork state", () => {
  const sequence = Array.from({ length: 24 }, (_, x) => ({ type: "cut", vertices: [{ x, y: 0 }] }));
  const frame = compileReplay({ m: 25, n: 1, sequence });
  const middle = frame(11);
  const original = JSON.stringify(middle);
  assert.equal(frame(24).maxRank, 25);
  assert.equal(frame(0).treeRoot.action, undefined);
  assert.equal(middle.activeGraph.baseRank, 11);
  assert.equal(middle.cutsApplied.length, 11);
  assert.equal(JSON.stringify(middle), original);
  assert.deepEqual(frame(11), middle);
});

test("a missing shape proof keeps the duplicate key without offering a score", () => {
  const hit = {
    hash: "path",
    found: true,
    is_optimal: true,
    best_rank: 2,
    proof: [{ t: "c", v: [[1, 0]] }],
  };
  assert.equal(shapeHint(hit).best_rank, 2);
  for (const change of [
    { found: false },
    { proof: null },
    { proof: [{ t: "v", v: [[1, 0]] }] },
    { proof: [{ t: "c", v: [[1.5, 0]] }] },
    { best_rank: null },
    { best_rank: 999999 },
    { best_rank: 1.2 },
  ]) {
    assert.deepEqual(shapeHint({ ...hit, ...change }), { hash: "path", is_optimal: false });
  }
});

test("shape lookup matches explicit indexes and rejects ambiguous or unusable rows", async (t) => {
  const graphs = [3, 4, 5, 6, 7, 8, 9].map((n) => buildGridGraph(n, 1));
  const result = (index, extra = {}) => ({
    index,
    hash: "shape-" + index,
    found: true,
    best_rank: 3,
    is_optimal: true,
    proof: [{ t: "c", v: [[1, 0]] }],
    ...extra,
  });
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.equal(url, "/api/check_shapes");
    assert.deepEqual(
      JSON.parse(init.body).subgraphs.map((row) => row.index),
      [0, 1, 2, 3, 4, 5, 6],
    );
    return Response.json({
      results: [
        result(6, { proof: [] }),
        result(3, { found: false }),
        result(2),
        result(4, { best_rank: 8 }),
        result(0),
        result(2),
        result(-1),
        result(8),
        result(1.5),
        result(5, { hash: "" }),
        null,
      ],
    });
  });
  const hints = await checkShapes(graphs);
  assert.deepEqual([...hints.keys()].sort(), [0, 3, 4, 6]);
  assert.equal(hints.get(0).best_rank, 3);
  assert.deepEqual(hints.get(3), { hash: "shape-3", is_optimal: false });
  assert.equal(hints.get(4).proof, undefined);
  assert.equal(hints.get(6).proof, undefined);
});

test("returning players send just a name to the player endpoint", async (t) => {
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.equal(url, "/api/auth/player");
    assert.deepEqual(JSON.parse(init.body), { username: "Blue Fox" });
    return Response.json({ actor: { role: "player", alias: "Blue Fox" }, token: "opaque" });
  });
  await signIn("player", "Blue Fox", "never transmitted");
});

test("Top Solvers combines solver and square filters", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url) => {
    calls.push(url);
    return Response.json([]);
  });
  await fetchTopSolvers();
  await fetchTopSolvers(true, "ai");
  await fetchTopSolvers(false, "humans");
  assert.deepEqual(calls, [
    "/api/leaderboard/top_solvers",
    "/api/leaderboard/top_solvers?solver_type=ai&square_only=true",
    "/api/leaderboard/top_solvers?solver_type=humans",
  ]);
});
