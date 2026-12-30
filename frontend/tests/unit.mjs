import assert from "node:assert/strict";
import test from "node:test";
import catalog from "../src/utils/gridBounds.json";
import {
  boundGap,
  getLowerBound,
  MAX_GRID_SIDE,
  parseGridSide,
} from "../src/utils/gridBoundLookup";
import { defaultSettings } from "../src/state/settingsSlice";
import {
  loadPreferences,
  readPreference,
  writePreference,
  removePreference,
} from "../src/state/preferencesStorage";
import examples from "../../fixtures/replays.json";
import replayFork from "../../fixtures/replay_fork.json";
import { signIn, signOut, cleanLink } from "../src/api/session";
import {
  shapeHint,
  checkShapes,
  compactSequence,
  decompactSequence,
  submitScore,
  submitIssue,
  fetchTopSolvers,
  fetchReplay,
  decodeReplayActions,
} from "../src/api/api";
import { prepareReplay } from "../src/hooks/useReplayEngine";
import { executeCutLocal, buildGridGraph } from "../src/utils/graphUtils";
import { compileReplay, buildForkState } from "../src/utils/replay";
import { findImage, isSubgraphOf } from "../src/utils/subgraphUtils";
import { planShortcuts } from "../src/utils/shortcutPlan";
import game, {
  initializeGame,
  getLocalGraphFingerprint,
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

test("grid dimensions must be whole decimal numbers inside the catalog", () => {
  for (const value of ["", " ", "0", "-1", "1.5", "1e1", "101", "Infinity", "0x12", "2x"]) {
    assert.equal(parseGridSide(value), null, value);
  }
  for (const size of [1, 5, MAX_GRID_SIDE]) assert.equal(parseGridSide(String(size)), size);
  const state = game(undefined, initializeGame({ m: 3, n: 5 }));
  for (const size of [0, -1, 1.5, 101, NaN, Infinity, "5"]) {
    assert.equal(game(state, initializeGame({ m: size, n: 5 })), state);
    assert.equal(game(state, initializeGame({ m: 5, n: size })), state);
  }
});

test("stored preferences recover independently and tolerate unavailable storage", () => {
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  const values = new Map([
    [
      "howl_settings",
      JSON.stringify({
        mode: "light",
        colorId: "unknown",
        showGridIndices: true,
        showGridLines: "false",
      }),
    ],
    [
      "howl_user_prefs",
      JSON.stringify({
        tutorialsSeen: { seen: true, unseen: false, malformed: "true" },
        activeTooltip: "old",
      }),
    ],
  ]);
  const storage = {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: (key) => values.delete(key),
  };
  try {
    Object.defineProperty(globalThis, "localStorage", { configurable: true, value: storage });
    assert.deepEqual(loadPreferences(), {
      settings: { ...defaultSettings, mode: "light", showGridIndices: true },
      userPreferences: { tutorialsSeen: { seen: true }, activeTooltip: null },
    });
    for (const invalid of ["{", "null", "[]", "false", "42"]) {
      values.set("howl_settings", invalid);
      values.set("howl_user_prefs", invalid);
      assert.deepEqual(loadPreferences(), {
        settings: defaultSettings,
        userPreferences: { tutorialsSeen: {}, activeTooltip: null },
      });
    }
    writePreference("filter", "human");
    assert.equal(readPreference("filter"), "human");
    removePreference("filter");
    assert.equal(readPreference("filter"), null);
    Object.defineProperty(globalThis, "localStorage", {
      configurable: true,
      get() {
        throw new Error("storage blocked");
      },
    });
    assert.equal(readPreference("filter"), null);
    assert.doesNotThrow(() => writePreference("filter", "human"));
    assert.doesNotThrow(() => removePreference("filter"));
    assert.deepEqual(loadPreferences().settings, defaultSettings);
  } finally {
    if (descriptor) Object.defineProperty(globalThis, "localStorage", descriptor);
    else delete globalThis.localStorage;
  }
});

for (const example of examples) {
  test(example.id, () => {
    const [m, n] = example.grid;
    // Historical fixture only: these redundant singleton markers are not
    // valid current replay actions. The live decoder does not strip indexes.
    const moves = decompactSequence(example.moves).filter(
      (action) =>
        !((action.type === "vaporize" || action.type === "ignore") && action.vertices.length <= 1),
    );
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

function cutPath(board, ...xs) {
  const cutSet = xs.map((x) => ({ x, y: 0 }));
  board = game(
    board,
    applyCutResult({
      subgraphs: executeCutLocal(board.activeGraph, cutSet),
      cutSet,
    }),
  );
  return game(game(board, removeSolvedSubgraphs()), pullFromBankIfNeeded());
}
const livePieces = (board) => [
  ...(board.activeGraph ? [board.activeGraph] : []),
  ...board.recentCutGraphs,
  ...board.bankedGraphs,
];
const boardSnapshot = (board) => ({
  active: board.activeGraph,
  recent: board.recentCutGraphs,
  bank: board.bankedGraphs,
  rank: board.maxRank,
  moves: board.cutsApplied,
  grid: board.gridSize,
});
function pathHints(board, withProof = true) {
  return new Map(
    livePieces(board).map((graph) => [
      getLocalGraphFingerprint(graph),
      {
        hash: "path-" + graph.vertices.length,
        is_optimal: false,
        ...(withProof
          ? {
              best_rank: graph.vertices.length,
              proof: graph.vertices.slice(0, -1).map(({ x, y }) => ({ t: "c", v: [[x, y]] })),
            }
          : {}),
      },
    ]),
  );
}
function assertUndoRedo(before, after) {
  const undone = game(after, undoCut());
  assert.deepEqual(boardSnapshot(undone), boardSnapshot(before));
  assert.deepEqual(boardSnapshot(game(undone, redoCut())), boardSnapshot(after));
}

test("invalid graph selection, bank swaps and batch targets are atomic no-ops", () => {
  const split = cutPath(game(undefined, initializeGame({ m: 11, n: 1 })), 2, 6);
  assert.equal(split.recentCutGraphs.length, 2);
  for (const index of [-1, 0.5, 3, NaN]) {
    assert.equal(game(split, confirmGraphSelection(index)), split);
  }
  assert.equal(game(split, switchActiveGraph(0)), split);
  const banked = game(split, confirmGraphSelection(0));
  for (const index of [-1, 0.5, 2, NaN]) {
    assert.equal(game(banked, switchActiveGraph(index)), banked);
  }
  const bank = { location: "banked", index: 0, optimalRank: 3, proof: [{ t: "c", v: [[3, 0]] }] };
  for (const invalid of [
    bank,
    { ...bank, index: -1 },
    { ...bank, index: 2 },
    { ...bank, index: 0.5 },
    { ...bank, index: 1, optimalRank: NaN },
  ]) {
    assert.equal(game(banked, autoSolveMultipleGraphs({ targets: [bank, invalid] })), banked);
  }
  const copy = {
    location: "banked",
    index: 0,
    image: [
      [7, 0],
      [8, 0],
      [9, 0],
    ],
  };
  assert.equal(game(banked, ignoreMultipleGraphs({ targets: [copy, copy] })), banked);
  assert.equal(game(banked, confirmGraphSelection(0)), banked);
});

test("subset batches use live larger witnesses, smallest first, and undo/redo as one action", () => {
  const before = cutPath(game(undefined, initializeGame({ m: 11, n: 1 })), 2, 6);
  const plan = planShortcuts(before, pathHints(before, false));
  assert.equal(plan.solvableTargets.length, 0);
  assert.equal(plan.subgraphTargets.length, 2);
  const after = game(
    before,
    ignoreMultipleGraphs({
      targets: plan.subgraphTargets,
      actionType: "subgraph",
    }),
  );
  assert.equal(after.history.length, before.history.length + 1);
  assert.equal(after.activeGraph.vertices.length, 4);
  assert.equal(after.recentCutGraphs.length, 0);
  const live = livePieces(before);
  for (const move of after.cutsApplied.slice(1)) {
    const index = live.findIndex((g) => g.vertices[0].x === move.vertices[0].x);
    const [target] = live.splice(index, 1);
    assert.deepEqual(move.vertices, target.vertices);
    assert(
      live.some(
        (g) =>
          g.baseRank >= target.baseRank &&
          g.vertices.length > target.vertices.length &&
          JSON.stringify(findImage(target.vertices, g.vertices)) === JSON.stringify(move.image),
      ),
    );
  }
  assertUndoRedo(before, after);
});

test("duplicate batches keep the highest inherited rank, including banked witnesses", () => {
  let board = cutPath(game(undefined, initializeGame({ m: 10, n: 1 })), 3);
  board = game(board, confirmGraphSelection(1));
  board = cutPath(board, 7);
  board = game(board, confirmGraphSelection(0));
  // The old three-cell piece has the lower inherited rank; swap it back.
  board = game(board, switchActiveGraph(0));
  assert.equal(board.activeGraph.baseRank, 1);
  const plan = planShortcuts(board, pathHints(board, false));
  assert.deepEqual(
    plan.duplicateTargets.map(({ location }) => location),
    ["active"],
  );
  const after = game(board, ignoreMultipleGraphs({ targets: plan.duplicateTargets }));
  assert(livePieces(after).some((g) => g.vertices.length === 3 && g.baseRank === 2));
  assert(!livePieces(after).some((g) => g.vertices.length === 3 && g.baseRank === 1));
  assertUndoRedo(board, after);
});

test("Auto-Solve All includes all visible proofs, independently of copy shortcuts", () => {
  const before = cutPath(game(undefined, initializeGame({ m: 7, n: 1 })), 3);
  const plan = planShortcuts(before, pathHints(before));
  assert.equal(plan.duplicateTargets.length, 1);
  assert.equal(plan.solvableTargets.length, 2);
  const after = game(before, autoSolveMultipleGraphs({ targets: plan.solvableTargets }));
  assert(selectIsGameWon(after));
  assert.equal(after.maxRank, plan.maxResultingRank);
  assert.equal(after.maxRank, 4);
  assert.equal(after.cutsApplied.length, 3);
  assertUndoRedo(before, after);
  const banked = game(before, confirmGraphSelection(0));
  const bankPlan = planShortcuts(banked, pathHints(banked));
  assert.equal(bankPlan.solvableTargets.length, 1);
  assert.equal(bankPlan.solvableTargets[0].location, "active");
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

test("public replay decoder rejects missing evidence, unknown operations and invalid coordinates", () => {
  for (const actions of [
    null,
    {},
    [null],
    [{ t: "unknown", v: [[0, 0]] }],
    [{ t: "c", v: [] }],
    [{ t: "c", v: [[0, 1]] }],
    [
      {
        t: "v",
        v: [
          [0, 0],
          [1, 0],
        ],
        r: 2,
      },
    ],
    [
      {
        t: "v",
        v: [
          [0, 0],
          [1, 0],
        ],
        r: 2,
        proof: [{ t: "v", v: [[1, 0]] }],
      },
    ],
    [
      {
        t: "i",
        v: [
          [0, 0],
          [1, 0],
        ],
        image: [[2, 0]],
      },
    ],
    [{ type: "cut", vertices: [{ x: 0, y: 0 }] }],
    [{ t: "c", v: [[1, 0]], type: "ignore", vertices: [{ x: 0, y: 0 }] }],
  ])
    assert.throws(() => decodeReplayActions(actions, 3, 1), /action evidence/);
  const sequence = decodeReplayActions([{ t: "c", v: [[1, 0]] }], 3, 1);
  assert.throws(() => prepareReplay("Bad rank", 3, 1, sequence, 3), /saved rank/);
  assert.throws(() => prepareReplay("Incomplete", 3, 1, [], 2), /saved rank/);
  const incompleteTarget = decodeReplayActions(
    [
      {
        t: "v",
        v: [
          [0, 0],
          [1, 0],
        ],
        r: 2,
        proof: [{ t: "c", v: [[1, 0]] }],
      },
    ],
    3,
    1,
  );
  assert.throws(() => prepareReplay("Bad target", 3, 1, incompleteTarget, 2), /live piece/);
  assert.equal(prepareReplay("Singleton", 1, 1, [], 1).frame(0).maxRank, 1);
});

test("replay lookup requires the exact ID and dimensions, including transposed links", async (t) => {
  const record = {
    id: 8,
    m: 3,
    n: 1,
    rank: 2,
    solver_name: "Player",
    cut_sequence: [{ t: "c", v: [[1, 0]] }],
  };
  let reply = Response.json(record);
  const mock = t.mock.method(globalThis, "fetch", async () => reply);
  const replay = await fetchReplay(1, 3, 8);
  assert.equal(replay.m, 3);
  assert.equal(replay.n, 1);
  assert.equal(mock.mock.calls[0].arguments[0], "/api/solution/1/3?run_id=8");
  assert.deepEqual(compactSequence(replay.cut_sequence), record.cut_sequence);
  reply = Response.json({ ...record, id: 9 });
  await assert.rejects(() => fetchReplay(1, 3, 8), /does not match/);
  reply = Response.json({ ...record, m: 1, n: 4 });
  await assert.rejects(() => fetchReplay(1, 3, 8), /does not match/);
  reply = Response.json({ ...record, parent_alias: { unknown: true } });
  await assert.rejects(() => fetchReplay(1, 3, 8), /parent information/);
  reply = Response.json(null);
  assert.equal(await fetchReplay(1, 3, 8), null);
  reply = new Response(null, { status: 503 });
  await assert.rejects(() => fetchReplay(1, 3, 8), /503/);
});

test("fork keeps exact prefix, banks the other live pieces and cannot undo the parent", () => {
  const { moves, m, n, rank } = replayFork;
  const sequence = decodeReplayActions(moves, m, n);
  const root = prepareReplay("Main", m, n, sequence, rank);
  assert.equal(buildForkState(12, sequence, 0, root.frame(0)), null);
  assert.equal(buildForkState(12, sequence, 4, root.frame(4)), null);
  assert.equal(buildForkState(12, sequence, 2, root.frame(1)), null);
  const split = buildForkState(12, sequence, 1, root.frame(1));
  assert.equal(split.activeGraph.vertices[0].x, 0);
  assert.equal(split.bankedGraphs.length, 2);
  const fork = buildForkState(12, sequence, 3, root.frame(3));
  assert.deepEqual(fork.fork, { parent_id: 12, prefix_steps: 3 });
  assert.equal(fork.activeGraph.baseRank, 2);
  assert.equal(fork.maxRank, 4);
  assert.equal(fork.bankedGraphs.length, 0);
  assert.deepEqual(compactSequence(fork.cutsApplied), moves.slice(0, 3));
  assert.equal(game(fork, undoCut()), fork);
});
