// Self-contained smoke test. All responses are synthetic, even on a connected device.
import { useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { createRoot } from "react-dom/client";
import { Provider } from "react-redux";
import {
  MemoryRouter,
  Routes,
  Route,
  useLocation,
  useNavigate,
  type NavigateFunction,
} from "react-router-dom";
import { EventBoundary, FederatedPointerEvent, Graphics } from "pixi.js";
import gsap from "gsap";
import replayFork from "../../fixtures/replay_fork.json";
import {
  initializeGame,
  applyCutResult,
  removeSolvedSubgraphs,
  pullFromBankIfNeeded,
  getLocalGraphFingerprint,
  type Graph,
  type ShapeHint,
  type Vertex,
} from "../src/state/gameSlice";
import { type SettingsState, THEMES, setMode } from "../src/state/settingsSlice";
import { buildGridGraph, executeCutLocal } from "../src/utils/graphUtils";
import { store } from "../src/state/store";
import { markAsSeen, resetTutorials } from "../src/state/userPreferencesSlice";
import { prepareReplay, useReplayEngine } from "../src/hooks/useReplayEngine";
import { signIn, useSession } from "../src/api/session";
import IssuesPage from "../src/pages/IssuesPage";
import type { Issue } from "../src/api/api";
import LoginPage from "../src/pages/LoginPage";
import GamePage from "../src/pages/GamePage";
import LeaderboardPage from "../src/pages/LeaderboardPage";
import ReplayPage from "../src/pages/ReplayPage";
import TopNavBar from "../src/components/layout/TopNavBar";
import { cancelTileTweens, PixiEngine } from "../src/components/game-page/PixiEngine";
import PixiVisualizer from "../src/components/game-page/PixiVisualizer";
import "../src/styles/styles.css";

let submissions = 0;
let holdSubmissions = false;
let sessionNumber = 0;
const submitRequests: {
  body: string;
  authorization: string | null;
  resolve: (response: Response) => void;
  reject: (error: Error) => void;
}[] = [];
function submitResponse(outcome = "first_solution") {
  return Response.json({ run_id: 1, updated: true, outcome, solution: singleton });
}
type ShapeQuery = { index: number; vertices: Vertex[] };
type ShapeRequest = { graphs: ShapeQuery[]; resolve: (response: Response) => void };
const shapeRequests: ShapeRequest[] = [];
let holdShapes = false;
function shapeResponse(graphs: ShapeQuery[], proven: (graph: ShapeQuery) => boolean) {
  // Path fixtures only. A middle cut on a three-cell path is rank 2;
  // endpoint cuts are a valid (not necessarily optimal) proof for longer paths.
  return Response.json({
    results: graphs
      .map((graph) => {
        const found = proven(graph);
        const short = graph.vertices.length === 3;
        const cuts = short ? [graph.vertices[1]] : graph.vertices.slice(0, -1);
        return {
          index: graph.index,
          hash: "path-" + graph.vertices.length,
          found,
          best_rank: found ? (short ? 2 : graph.vertices.length) : null,
          is_optimal: found && short,
          proof: found ? cuts.map(({ x, y }) => ({ t: "c", v: [[x, y]] })) : null,
        };
      })
      .reverse(),
  });
}
const leaderboardRequests: {
  url: string;
  resolve: (response: Response) => void;
  reject: (error: Error) => void;
}[] = [];
const singleton = { m: 1, n: 1, rank: 1, solver_name: "Fixture", cut_sequence: [] };
const replayRequests: {
  url: string;
  signal: AbortSignal | null | undefined;
  resolve: (response: Response) => void;
  reject: (error: Error) => void;
}[] = [];
const replayMoves = replayFork.moves;
const replayRecord = {
  id: 12,
  m: replayFork.m,
  n: replayFork.n,
  rank: replayFork.rank,
  solver_name: "Fixture Child",
  source: "player",
  prefix_steps: 1,
  parent_id: 11,
  parent_alias: "Fixture Parent",
  cut_sequence: replayMoves,
};
const parentRecord = {
  ...replayRecord,
  id: 11,
  rank: replayFork.continued_rank,
  solver_name: "Fixture Parent",
  parent_id: null,
  parent_alias: null,
  prefix_steps: 0,
  cut_sequence: [...replayMoves.slice(0, replayFork.prefix_steps), ...replayFork.continuation],
};

const issueRequests: {
  method: string;
  body: string;
  url: string;
  resolve: (response: Response) => void;
}[] = [];
const issue: Issue = {
  id: 8,
  type: "Bug",
  description: "Fixture issue",
  influenced_runs: null,
  status: "open",
  created_by: "Fixture",
  created_at: "2025-01-01T00:00:00Z",
  last_changed_by: null,
  updated_at: null,
};

window.fetch = async (input, init) => {
  const url = String(input);
  if (url.endsWith("/auth/player") || url.endsWith("/auth/login")) {
    const { username } = JSON.parse(String(init?.body));
    if (username === "Unavailable") return new Response(null, { status: 503 });
    return Response.json({
      token: username + "-" + ++sessionNumber,
      actor: {
        id: "player:" + username,
        role: url.endsWith("/auth/login") ? "admin" : "player",
        alias: username,
      },
      expires_at: 9999999999,
    });
  }
  if (url.includes("/issues/")) {
    return new Promise((resolve) =>
      issueRequests.push({
        method: init?.method ?? "GET",
        body: String(init?.body ?? ""),
        url,
        resolve,
      }),
    );
  }
  if (url.includes("/leaderboard/")) {
    return new Promise((resolve, reject) => leaderboardRequests.push({ url, resolve, reject }));
  }
  if (url.endsWith("/solution/1/3?run_id=2")) {
    return Response.json({
      id: 2,
      m: 1,
      n: 3,
      rank: 2,
      solver_name: "Fixture",
      source: "player",
      prefix_steps: 0,
      cut_sequence: [{ t: "c", v: [[0, 1]] }],
    });
  }
  if (url.includes("/solution/") && url.includes("?run_id=")) {
    return new Promise((resolve, reject) =>
      replayRequests.push({ url, signal: init?.signal, resolve, reject }),
    );
  }
  if (url.endsWith("/check_shapes")) {
    if (!holdShapes) return Response.json({ results: [] });
    const graphs: ShapeQuery[] = JSON.parse(String(init?.body)).subgraphs;
    return new Promise((resolve) => shapeRequests.push({ graphs, resolve }));
  }
  if (url.endsWith("/submit_solution")) {
    submissions++;
    if (holdSubmissions) {
      return new Promise((resolve, reject) =>
        submitRequests.push({
          body: String(init?.body),
          authorization: new Headers(init?.headers).get("Authorization"),
          resolve,
          reject,
        }),
      );
    }
    return submitResponse();
  }
  return Response.json(submissions && url.endsWith("/solution/1/1") ? singleton : null);
};
for (const key of [
  "hasSeenShiftClick",
  "hasSeenZoomPan",
  "hasSeenCanvasSelect",
  "hasSeenBankedGraph",
  "hasSeenVaporize",
  "hasSeenAbacus",
  "hasSeenSubgraph",
  "hasSeenReplayDeepDive",
])
  store.dispatch(markAsSeen(key));
const result = document.querySelector("output")!;
result.style.cssText =
  "position:fixed;bottom:0;left:0;background:#111;color:white;z-index:3000;font:14px monospace";
const path = Array.from({ length: 79 }, (_, x) => ({
  type: "cut" as const,
  vertices: [{ x, y: 0 }],
}));
const start = performance.now();

function report(status: string) {
  result.dataset.status = status;
  result.textContent = status + " · " + innerWidth + "px · replay " + result.dataset.replay + " ms";
}
window.addEventListener("error", (event) =>
  report("Failure " + (event.error?.stack || event.message)),
);
window.addEventListener("unhandledrejection", (event) => report("Failure " + event.reason));

const probeRoot = prepareReplay("Probe", 80, 1, path, 80);
function ReplayProbe() {
  const { currentStep, boardState, setStep } = useReplayEngine(probeRoot);
  useEffect(() => {
    if (currentStep === 0) setStep(79);
    if (currentStep === 79 && boardState.maxRank === 80 && !boardState.activeGraph) {
      result.dataset.replay = String(Math.round(performance.now() - start));
    }
  }, [currentStep, boardState, setStep]);
  return null;
}

// Observe the actual renderer without adding test-only fields to production.
const observed: { current?: PixiEngine } = {};
let holdNextInit = false;
let releaseInit: (() => void) | undefined;
const realInit = PixiEngine.prototype.init;
PixiEngine.prototype.init = async function (width, height) {
  const gate = holdNextInit
    ? new Promise<void>((resolve) => {
        releaseInit = resolve;
      })
    : null;
  holdNextInit = false;
  await realInit.call(this, width, height);
  if (gate) await gate;
};
const realSync = PixiEngine.prototype.syncState;
PixiEngine.prototype.syncState = function (...args) {
  realSync.apply(this, args);
  observed.current = this;
};

type ProbeState = {
  graph: Graph;
  settings: SettingsState;
  hints: Map<string, ShapeHint>;
  readOnly: boolean;
};
const vertical = buildGridGraph(1, 3);
const horizontal = buildGridGraph(3, 1);
const initialProbe: ProbeState = {
  graph: vertical,
  settings: { ...store.getState().settings, colorId: "green", mode: "dark" },
  hints: new Map(),
  readOnly: false,
};
let changeProbe: Dispatch<SetStateAction<ProbeState>>;
let probeSelection: Vertex[] = [];
const noBank: Graph[] = [];

function RendererProbe() {
  const [probe, setProbe] = useState(initialProbe);
  changeProbe = setProbe;
  return (
    <div className="renderer-probe">
      <PixiVisualizer
        width={Math.min(innerWidth, 400)}
        height={320}
        splitView={false}
        resetToken={0}
        bankedGraphs={noBank}
        onPendingCutSetChange={(selection) => {
          probeSelection = selection;
        }}
        settings={probe.settings}
        overrideState={{ activeGraph: probe.graph, recentCutGraphs: noBank }}
        optimalRanks={probe.hints}
        hasCutsApplied={true}
        readOnly={probe.readOnly}
      />
    </div>
  );
}

let navigate: NavigateFunction;
let currentPath = "";
function FixtureApp() {
  const location = useLocation();
  currentPath = location.pathname;
  navigate = useNavigate();
  const session = useSession();
  if (!session) return <LoginPage />;
  return (
    <div className={location.pathname === "/" ? "app-shell" : "app-shell no-sidebar"}>
      <TopNavBar alias="FixtureWithALongUnbrokenPlayerName" onEditAlias={() => {}} />
      <Routes>
        <Route path="/" element={<GamePage />} />
        <Route path="/leaderboard" element={<LeaderboardPage />} />
        <Route path="/leaderboard/:m/:n" element={<LeaderboardPage />} />
        <Route path="/replay/:m/:n/:solverName" element={<ReplayPage />} />
        <Route path="/issues" element={<IssuesPage />} />
        <Route path="/renderer-probe" element={<RendererProbe />} />
      </Routes>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <Provider store={store}>
    <MemoryRouter>
      <ReplayProbe />
      <FixtureApp />
    </MemoryRouter>
  </Provider>,
);

const delay = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
async function waitFor(condition: () => boolean, description: string) {
  for (let i = 0; i < 100; ++i) {
    if (condition()) return;
    await delay(100);
  }
  throw Error(description);
}

function assertDocumentFits() {
  if (document.documentElement.scrollWidth > innerWidth + 1) {
    throw Error(`document overflows: ${document.documentElement.scrollWidth} > ${innerWidth}`);
  }
  for (const selector of [
    ".top-nav-bar",
    ".top-nav-right",
    ".sidebar",
    ".stage-shell",
    ".replay-toolbar",
  ]) {
    const element = document.querySelector(selector);
    if (!element) continue;
    const rect = element.getBoundingClientRect();
    if (rect.left < -1 || rect.right > innerWidth + 1) throw Error(selector + " overflows");
  }
}

async function checkReplaySizing() {
  navigate("/replay/1/3/Fixture?run=2");
  await waitFor(() => !!document.querySelector(".replay-canvas-pane canvas"), "replay canvas");
  await delay(800);
  const pane = document.querySelector(".replay-canvas-pane")!.getBoundingClientRect();
  const canvas = document.querySelector(".replay-canvas-pane canvas")!.getBoundingClientRect();
  if (Math.abs(canvas.width - pane.width) > 2 || Math.abs(canvas.height - pane.height) > 2) {
    throw Error("replay canvas does not fit its pane");
  }
  assertDocumentFits();
  navigate("/");
  await waitFor(() => !!document.querySelector(".stage-shell canvas"), "return from replay");
}

async function checkRenderer() {
  holdNextInit = true;
  navigate("/renderer-probe");
  await waitFor(
    () => !!releaseInit && !!document.querySelector(".renderer-probe canvas"),
    "paused renderer initialization",
  );
  changeProbe((previous) => ({ ...previous, graph: horizontal }));
  await delay(100);
  releaseInit!();
  const isGraph = (graph: Graph) => {
    const engine = observed.current;
    return (
      engine?.container.closest(".renderer-probe") &&
      engine.nodes.size === graph.vertices.length &&
      graph.vertices.every(({ x, y }) => engine.nodes.has(`${x},${y}`))
    );
  };
  await waitFor(() => !!isGraph(horizontal), "latest graph after async initialization");
  const engine = observed.current!;
  // Same vertex count and different coordinates must not be deduplicated.
  for (const graph of [vertical, horizontal, vertical]) {
    changeProbe((previous) => ({ ...previous, graph }));
    await waitFor(() => !!isGraph(graph), "same-size graph replacement");
  }

  const green = THEMES.find((theme) => theme.id === "green")!;
  if (green.dark.tileA !== green.light.tileA) throw Error("palette fixture needs equal tile A");
  const oddTile = () => engine.nodes.get("0,1")!.color;
  await waitFor(() => oddTile() === green.dark.tileB, "dark tile");
  changeProbe((previous) => ({ ...previous, settings: { ...previous.settings, mode: "light" } }));
  await waitFor(() => oddTile() === green.light.tileB, "same tile-A palette refresh");

  // A dictionary miss and a proven score can have the same number of entries.
  const key = getLocalGraphFingerprint(vertical);
  changeProbe((previous) => ({
    ...previous,
    hints: new Map([[key, { hash: "path", is_optimal: false }]]),
  }));
  await delay(100);
  if (engine.wandContainer.children.length) throw Error("miss displayed a wand");
  changeProbe((previous) => ({
    ...previous,
    hints: new Map([
      [
        key,
        {
          hash: "path",
          is_optimal: true,
          best_rank: 2,
          proof: [{ t: "c", v: [[0, 1]] }],
        },
      ],
    ]),
  }));
  await waitFor(() => engine.wandContainer.children.length === 1, "same-count proof refresh");

  // Exercise the real Pixi handlers and the native cancellation listener.
  const centerTile = engine.nodes.get("0,1")!;
  const pointer = new FederatedPointerEvent(new EventBoundary(engine.stage));
  pointer.pointerId = 7;
  pointer.global.set(10, 10);
  pointer.metaKey = false;
  pointer.ctrlKey = false;
  pointer.shiftKey = false;
  centerTile.graphics.emit("pointerdown", pointer);
  await waitFor(() => probeSelection.length === 1, "pointer selection");
  window.dispatchEvent(new PointerEvent("pointercancel", { pointerId: 7 }));
  engine.nodes.get("0,0")!.graphics.emit("pointerenter", pointer);
  await delay(100);
  if (engine._activePointers.size || probeSelection.length !== 1)
    throw Error("cancelled gesture selected another tile");

  // A new read-only mode must update handlers on existing graphics.
  changeProbe((previous) => ({ ...previous, readOnly: true }));
  await delay(100);
  engine.nodes.get("0,0")!.graphics.emit("pointerdown", pointer);
  await delay(100);
  if (probeSelection.length !== 1) throw Error("read-only board accepted selection");
  window.dispatchEvent(new Event("blur"));
  if (engine._activePointers.size) throw Error("blur left pointer state behind");

  // Destroying one renderer must not cancel an unrelated GSAP animation.
  const other = { x: 0 };
  const tween = gsap.to(other, { x: 1, delay: 10 });
  navigate("/");
  await waitFor(() => engine.isDestroyed, "renderer unmount");
  if (!gsap.getTweensOf(other).includes(tween))
    throw Error("renderer destroyed unrelated animation");
  tween.kill();
  await waitFor(
    () => !!document.querySelector(".stage-shell canvas"),
    "return from renderer probe",
  );
}

async function checkSingleton() {
  const dialog = () => document.querySelector<HTMLElement>(".victory-overlay");
  const press = (label: string) => {
    const button = Array.from(document.querySelectorAll("button")).find(
      (b) =>
        b.textContent?.trim() === label &&
        !b.closest("[hidden]") &&
        (label !== "New Game" || dialog()?.contains(b)),
    );
    if (!button) throw Error("missing " + label);
    button.click();
  };
  store.dispatch(initializeGame({ m: 1, n: 1 }));
  await waitFor(
    () => dialog()?.textContent?.includes("by Fixture") === true,
    "record refresh after submission",
  );
  await waitFor(
    () => dialog()?.textContent?.includes("First to solve this grid!") === true,
    "server-confirmed victory message",
  );
  press("New Game");
  await waitFor(() => !!document.querySelector(".modal-actions"), "new game");
  press("Cancel");
  await waitFor(() => !!dialog() && !dialog()?.closest("[hidden]"), "return to victory");
  press("Review Run");
  await delay(700);
  if (dialog() || submissions !== 1) throw Error("singleton victory or submission repeated");
  store.dispatch(initializeGame({ m: 5, n: 5 }));
}

async function takeLeaderboardRequest(suffix: string) {
  await waitFor(() => leaderboardRequests.some((request) => request.url.endsWith(suffix)), suffix);
  const index = leaderboardRequests.findIndex((request) => request.url.endsWith(suffix));
  return leaderboardRequests.splice(index, 1)[0];
}

async function checkLeaderboard() {
  const text = () => document.querySelector(".page-content")?.textContent ?? "";
  const drawer = () => document.querySelector(".drawer-overlay")?.textContent ?? "";
  const solver = (solver_name: string, is_ai: boolean) => ({
    solver_name,
    is_ai,
    first_places: 1,
    total_grids: 1,
    position: 1,
  });

  // Let the older request arrive last, as it can on a slow connection.
  navigate("/leaderboard?view=solvers&solver=humans&square=false");
  const humans = await takeLeaderboardRequest("/leaderboard/top_solvers?solver_type=humans");
  const filter = document.querySelector<HTMLSelectElement>("#solver-filter-select")!;
  filter.value = "ai";
  filter.dispatchEvent(new Event("change", { bubbles: true }));
  const ai = await takeLeaderboardRequest("/leaderboard/top_solvers?solver_type=ai");
  ai.resolve(Response.json([solver("Fixture AI", true)]));
  await waitFor(() => text().includes("Fixture AI"), "new filter");
  humans.resolve(Response.json([solver("Old human result", false)]));
  await delay(300);
  if (!text().includes("Fixture AI") || text().includes("Old human result")) {
    throw Error("stale leaderboard response replaced the current filter");
  }

  navigate("/leaderboard/2/3?view=matrix&solver=all&mode=min_rank");
  const matrix = await takeLeaderboardRequest("/leaderboard/matrix");
  const grid23 = await takeLeaderboardRequest("/leaderboard/grid/2/3?solver_type=all");
  matrix.resolve(Response.json([]));
  await delay(300);
  if (drawer().includes("No records found")) {
    throw Error("background request ended the drawer's loading state");
  }

  navigate("/leaderboard/2/4?view=matrix&solver=all&mode=min_rank");
  const grid24 = await takeLeaderboardRequest("/leaderboard/grid/2/4?solver_type=all");
  grid24.reject(new Error("Fixture offline"));
  await waitFor(() => drawer().includes("Could not load the leaderboard"), "drawer error");
  const retry = Array.from(
    document.querySelectorAll<HTMLButtonElement>(".drawer-overlay button"),
  ).find((button) => button.textContent === "Retry")!;
  retry.click();
  const retried = await takeLeaderboardRequest("/leaderboard/grid/2/4?solver_type=all");
  const entry = {
    run_id: 1,
    rank_position: 1,
    solver_name: "Current grid record",
    achieved_rank: 4,
    source: "player",
    created_at: "2026-01-01T00:00:00Z",
  };
  retried.resolve(Response.json([entry]));
  await waitFor(() => drawer().includes(entry.solver_name), "retry result");
  grid23.resolve(Response.json([{ ...entry, solver_name: "Wrong grid record" }]));
  await delay(300);
  if (!drawer().includes(entry.solver_name) || drawer().includes("Wrong grid record")) {
    throw Error("previous grid response replaced the current records");
  }

  navigate("/leaderboard/1000000/3?view=matrix&solver=all");
  await waitFor(() => drawer().includes("Invalid grid size"), "invalid grid route");
  if (
    drawer().includes("Play Now") ||
    leaderboardRequests.some((r) => r.url.includes("/grid/1000000/"))
  ) {
    throw Error("invalid grid route can start a game or fetch records");
  }

  navigate("/");
  await waitFor(() => !!document.querySelector(".stage-shell canvas"), "return to game");
}

const actionButton = (name: string) =>
  Array.from(document.querySelectorAll<HTMLButtonElement>(".action-bar button")).find(
    (button) => button.textContent?.trim() === name,
  )!;

async function selectCenterAndCut() {
  const canvas = document.querySelector(".stage-shell canvas")!;
  const rect = canvas.getBoundingClientRect();
  for (const type of ["pointerdown", "pointerup"]) {
    canvas.dispatchEvent(
      new PointerEvent(type, {
        bubbles: true,
        pointerId: 1,
        pointerType: "mouse",
        isPrimary: true,
        buttons: type === "pointerdown" ? 1 : 0,
        clientX: rect.x + rect.width / 2,
        clientY: rect.y + rect.height / 2,
      }),
    );
  }
  await waitFor(() => !actionButton("Cut").disabled, "selection");
  actionButton("Cut").click();
  await waitFor(() => store.getState().game.cutsApplied.length === 1, "cut applied");
}

async function checkCutReset() {
  const game = () => store.getState().game;
  async function startPath() {
    store.dispatch(initializeGame({ m: 1, n: 3 }));
    await delay(1100);
    await selectCenterAndCut();
  }
  // Restart during both animation stages. Neither old timer may write to
  // the replacement game. Check reference identity, not just the score.
  for (const afterSingletons of [false, true]) {
    await startPath();
    if (afterSingletons) {
      await waitFor(() => game().activeGraph === null, "singleton removal");
    }
    store.dispatch(initializeGame({ m: 5, n: 5 }));
    const replacement = game();
    await delay(1300);
    if (game() !== replacement) throw Error("old cut timer modified a replacement game");
  }

  // Navigating away during a committed cut must settle it immediately.
  await startPath();
  navigate("/leaderboard?view=solvers&solver=humans&square=false");
  await waitFor(() => !!document.querySelector(".page-content"), "left game");
  if (game().activeGraph || game().recentCutGraphs.length || game().maxRank !== 2) {
    throw Error("leaving during a cut did not settle the board");
  }
  const finished = game();
  await delay(700);
  if (game() !== finished) throw Error("cut timer survived unmount");
  store.dispatch(initializeGame({ m: 5, n: 5 }));
}

// Exercise the real game page and its native renderer handlers, without
// depending on the camera's animation progress to locate a particular tile.
function tapGameTile(key: string) {
  const engine = observed.current!;
  const pointer = new FederatedPointerEvent(new EventBoundary(engine.stage));
  pointer.pointerId = 19;
  pointer.global.set(10, 10);
  pointer.metaKey = false;
  pointer.ctrlKey = false;
  pointer.shiftKey = false;
  engine.nodes.get(key)!.graphics.emit("pointerdown", pointer);
  window.dispatchEvent(new PointerEvent("pointerup", { pointerId: 19 }));
}

const batchButton = (text: string) =>
  Array.from(document.querySelectorAll<HTMLButtonElement>(".batch-action-bar button")).find(
    (button) => button.textContent?.includes(text),
  );

async function checkGameplayHints() {
  const board = () => store.getState().game;
  const wands = () => observed.current?.wandContainer.children.length ?? 0;
  holdShapes = true;

  // Return all pending requests for a settled board. The cut may request
  // before and after the animation's singleton retirement.
  async function takeSplitRequests() {
    await waitFor(
      () =>
        shapeRequests.some(
          ({ graphs }) => graphs.length === 2 && graphs.every((g) => g.vertices.length === 3),
        ),
      "fresh split-hint request",
    );
    await delay(120);
    const requests = shapeRequests.splice(0);
    const matching: ShapeRequest[] = [];
    for (const request of requests) {
      if (request.graphs.length === 2 && request.graphs.every((g) => g.vertices.length === 3))
        matching.push(request);
      else request.resolve(Response.json({ results: [] }));
    }
    return matching;
  }

  async function startSplit(beforeCut?: () => Promise<void>) {
    store.dispatch(initializeGame({ m: 1, n: 7 }));
    await waitFor(
      () => observed.current?.nodes.size === 7 && observed.current.nodes.has("0,6"),
      "fresh seven-cell board",
    );
    // A hit on an untouched root must not enable an auto-solve.
    await waitFor(
      () => shapeRequests.some((r) => r.graphs[0]?.vertices.length === 7),
      "root lookup",
    );
    for (const request of shapeRequests.splice(0)) {
      request.resolve(shapeResponse(request.graphs, (g) => g.vertices.length === 7));
    }
    await beforeCut?.();
    await delay(100);
    if (wands() || batchButton("Auto-Solve All")) throw Error("shortcut on untouched root");
    tapGameTile("0,3");
    await waitFor(
      () => !!actionButton("Cut") && !actionButton("Cut").disabled,
      "path cut selection",
    );
    actionButton("Cut").click();
    await waitFor(
      () => !!actionButton("Select") && board().recentCutGraphs.length === 1,
      "settled two-piece split",
    );
    return takeSplitRequests();
  }

  const retired = await startSplit();
  const replacement = await startSplit(async () => {
    // Deliver the newest retired response while the replacement root is live.
    // The following split must actually request its pieces, not reuse that proof.
    const request = retired.pop()!;
    request.resolve(shapeResponse(request.graphs, () => true));
    await delay(100);
  });
  // Other retired responses may arrive after the new split has requested hints.
  for (const request of retired) request.resolve(shapeResponse(request.graphs, () => true));
  await delay(150);
  if (wands() || batchButton("Delete Duplicates"))
    throw Error("retired response affected new board");

  // A dictionary miss still identifies a duplicate. Return the right-hand
  // proof only, in reverse response order, then swap through the bank.
  for (const request of replacement) {
    request.resolve(shapeResponse(request.graphs, (g) => g.vertices[0].y === 4));
  }
  await waitFor(
    () => wands() === 1 && !!batchButton("Delete Duplicates"),
    "one indexed proof and a duplicate miss",
  );
  tapGameTile("0,0");
  await waitFor(() => !actionButton("Select").disabled, "selected left piece");
  actionButton("Select").click();
  await waitFor(
    () => board().bankedGraphs.length === 1 && !!actionButton("Cut"),
    "bank other piece",
  );
  await waitFor(() => wands() === 0, "miss has no wand");
  tapGameTile("0,1");
  await waitFor(() => !actionButton("Cut").disabled, "select cell before swapping");
  document.querySelector<HTMLButtonElement>(".banked-graph-btn")!.click();
  await waitFor(
    () => board().activeGraph?.vertices[0].y === 4 && actionButton("Cut").disabled && wands() === 1,
    "bank swap clears old selection and restores coordinate-specific proof",
  );
  // Duplicate batch must preserve the equal-rank active representative.
  batchButton("Delete Duplicates")!.click();
  await waitFor(
    () => board().cutsApplied.length === 2 && board().bankedGraphs.length === 0,
    "delete banked duplicate",
  );
  if (board().activeGraph?.vertices[0].y !== 4) throw Error("wrong duplicate representative");
  actionButton("Undo").click();
  await waitFor(
    () => board().bankedGraphs.length === 1 && board().cutsApplied.length === 1,
    "undo duplicate",
  );
  actionButton("Redo").click();
  await waitFor(
    () => board().bankedGraphs.length === 0 && board().cutsApplied.length === 2,
    "redo duplicate",
  );

  // Redo changes the cache scope. Restore the right-hand proof, click the
  // actual Pixi wand and check the recorded proof coordinates.
  await waitFor(
    () => shapeRequests.some(({ graphs }) => graphs.length === 1 && graphs[0].vertices[0].y === 4),
    "fresh proof lookup after redo",
  );
  for (const request of shapeRequests.splice(0)) {
    request.resolve(
      shapeResponse(request.graphs, (g) => g.vertices.length === 3 && g.vertices[0].y === 4),
    );
  }
  await waitFor(() => wands() === 1, "single-piece wand after redo");
  const engine = observed.current!;
  const pointer = new FederatedPointerEvent(new EventBoundary(engine.stage));
  pointer.pointerId = 20;
  engine.wandContainer.children[0].emit("pointerdown", pointer);
  await waitFor(() => !board().activeGraph && board().maxRank === 3, "single-piece auto-solve");
  const move = board().cutsApplied[board().cutsApplied.length - 1];
  if (move?.type !== "vaporize" || move.proof?.[0].v[0][1] !== 5) throw Error("wrong wand proof");
  actionButton("Undo").click();
  await waitFor(() => board().activeGraph?.vertices[0].y === 4, "undo single-piece wand");

  // Fresh split: old selection must not survive undo and redo. Both pieces
  // have verified scores, so Auto-Solve All should actually consume both.
  const second = await startSplit();
  for (const request of second) request.resolve(shapeResponse(request.graphs, () => true));
  await waitFor(() => wands() === 2 && !!batchButton("Auto-Solve All"), "both proofs available");
  tapGameTile("0,4");
  await waitFor(() => !actionButton("Select").disabled, "selected right piece");
  actionButton("Undo").click();
  await waitFor(
    () => !!actionButton("Cut") && board().activeGraph?.vertices.length === 7,
    "undo split",
  );
  actionButton("Redo").click();
  await waitFor(
    () => !!actionButton("Select") && board().recentCutGraphs.length === 1,
    "redo split",
  );
  if (!actionButton("Select").disabled) throw Error("undo/redo restored stale split selection");
  for (const request of await takeSplitRequests()) {
    request.resolve(shapeResponse(request.graphs, () => true));
  }
  await waitFor(() => !!batchButton("Auto-Solve All"), "proofs after redo");
  batchButton("Auto-Solve All")!.click();
  await waitFor(
    () => !board().activeGraph && !board().recentCutGraphs.length && board().maxRank === 3,
    "auto-solve all pieces",
  );
  // A completed batch submits independently of the victory animation.
  // Undo still restores all pieces as one history entry.
  actionButton("Undo").click();
  await waitFor(
    () => board().recentCutGraphs.length === 1 && board().cutsApplied.length === 1,
    "undo complete batch",
  );

  holdShapes = false;
  for (const request of shapeRequests.splice(0)) request.resolve(Response.json({ results: [] }));
  // An unequal path split offers a subset action even without a dictionary
  // lookup. Verify the actual button consumes just the smaller piece.
  store.dispatch(initializeGame({ m: 1, n: 6 }));
  await waitFor(
    () => observed.current?.nodes.size === 6 && observed.current.nodes.has("0,5"),
    "six-cell path",
  );
  tapGameTile("0,2");
  await waitFor(
    () => !!actionButton("Cut") && !actionButton("Cut").disabled,
    "subset cut selection",
  );
  actionButton("Cut").click();
  await waitFor(
    () => !!actionButton("Select") && !!batchButton("Delete Subgraphs"),
    "subset action available",
  );
  batchButton("Delete Subgraphs")!.click();
  await waitFor(
    () => board().activeGraph?.vertices.length === 3 && board().recentCutGraphs.length === 0,
    "only smaller subset removed",
  );
  actionButton("Undo").click();
  await waitFor(() => board().recentCutGraphs.length === 1, "undo subset batch");
  actionButton("Redo").click();
  await waitFor(
    () => board().activeGraph?.vertices.length === 3 && board().recentCutGraphs.length === 0,
    "redo subset batch",
  );
  if (submissions !== 3) throw Error("completed shortcut runs were not submitted exactly once");

  store.dispatch(initializeGame({ m: 5, n: 5 }));
  assertDocumentFits();
}

async function checkSubmissionLifecycle() {
  holdShapes = false;
  holdSubmissions = true;
  const victory = () => document.querySelector<HTMLElement>(".victory-overlay");
  const message = (text: string) => victory()?.textContent?.includes(text) === true;
  const button = (label: string) =>
    Array.from(victory()?.querySelectorAll<HTMLButtonElement>("button") ?? []).find(
      (candidate) => candidate.textContent?.trim() === label,
    );
  const takeRequest = async () => {
    await waitFor(() => submitRequests.length > 0, "submission request");
    return submitRequests.shift()!;
  };
  const away = async () => {
    navigate("/leaderboard?view=solvers&solver=humans&square=false");
    await waitFor(() => !document.querySelector(".stage-shell"), "left completed game");
  };
  const back = async (text: string) => {
    navigate("/");
    await waitFor(() => message(text), "returned to victory: " + text);
  };
  const cut = (y: number) => {
    const graph = store.getState().game.activeGraph!;
    const vertices = [{ x: 0, y }];
    store.dispatch(
      applyCutResult({ cutSet: vertices, subgraphs: executeCutLocal(graph, vertices) }),
    );
    store.dispatch(removeSolvedSubgraphs());
    store.dispatch(pullFromBankIfNeeded());
  };

  // A committed completion may finish submitting while the modal is absent.
  store.dispatch(initializeGame({ m: 1, n: 3 }));
  cut(1);
  const first = await takeRequest();
  await waitFor(() => message("Submitting score"), "pending victory");
  const count = submissions;
  await away();
  await back("Submitting score");
  if (submissions !== count) throw Error("navigation duplicated pending submission");
  await away();
  first.resolve(submitResponse("grid_record"));
  await waitFor(
    () => store.getState().submission.current?.status === "success",
    "unmounted response",
  );
  await back("New grid record!");
  button("Review Run")!.click();
  await waitFor(() => !victory() && !actionButton("Redo").disabled, "review committed run");
  actionButton("Redo").click();
  await waitFor(() => message("New grid record!"), "redo saved completion");
  if (submissions !== count) throw Error("review or redo duplicated saved submission");

  // A failed request remains available to retry, without an automatic retry
  // on remount or duplicate requests from repeated clicks.
  store.dispatch(initializeGame({ m: 1, n: 1 }));
  const failed = await takeRequest();
  failed.reject(new Error("Fixture connection lost"));
  await waitFor(() => message("Score not confirmed. Fixture connection lost"), "network failure");
  await away();
  await back("Fixture connection lost");
  const beforeRetry = submissions;
  const retryButton = button("Retry submission")!;
  retryButton.click();
  retryButton.click();
  const expired = await takeRequest();
  if (submissions !== beforeRetry + 1 || expired.body !== failed.body)
    throw Error("retry did not preserve the request");
  const completedBoard = store.getState().game;
  expired.resolve(new Response(null, { status: 401 }));
  await waitFor(
    () => !!document.querySelector('input[aria-label="Username"]'),
    "expired session login",
  );

  // Use the real login form: a failed sign-in and a different name must not
  // reset or automatically attribute the previously attempted run.
  const enterName = (name: string) => {
    const input = document.querySelector<HTMLInputElement>('input[aria-label="Username"]')!;
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(input, name);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.closest("form")!.requestSubmit();
  };
  enterName("Unavailable");
  await waitFor(() => document.body.textContent!.includes("Could not sign in"), "failed sign-in");
  if (store.getState().game !== completedBoard) throw Error("failed sign-in reset board");
  enterName("Other");
  await waitFor(() => !!button("Submit as Other"), "different alias preserves run");
  if (
    store.getState().game !== completedBoard ||
    button("Retry submission") ||
    submissions !== beforeRetry + 1
  )
    throw Error("different alias automatically submitted or replaced the run");
  await signIn("player", "Fixture");
  await waitFor(() => !!button("Retry submission"), "same alias can retry");
  button("Retry submission")!.click();
  const renewed = await takeRequest();
  if (renewed.body !== failed.body || renewed.authorization === expired.authorization)
    throw Error("renewed session did not retry the same replay with its new token");
  renewed.resolve(submitResponse("personal_best_tied"));
  await waitFor(() => message("You matched your personal best!"), "retry succeeded");

  // An intentional name change offers explicit attribution, not an
  // automatic POST. The name selector remains the existing name-only login.
  store.dispatch(initializeGame({ m: 1, n: 1 }));
  const unconfirmed = await takeRequest();
  unconfirmed.reject(new Error("Fixture connection lost"));
  await waitFor(() => !!button("Retry submission"), "failed new run");
  await signIn("player", "Other");
  await waitFor(() => !!button("Submit as Other"), "explicit name choice");
  button("Submit as Other")!.click();
  const reassigned = await takeRequest();
  if (
    reassigned.body !== unconfirmed.body ||
    !reassigned.authorization?.startsWith("Bearer Other-")
  )
    throw Error("explicit alternate name used a different run or actor");
  reassigned.resolve(submitResponse("personal_best"));
  await waitFor(() => message("New personal best!"), "explicit name submission");
  await signIn("player", "Fixture");
  await waitFor(() => message("Submitted as Other"), "saved attribution stays visible");

  // A different completion on the same board is a fresh submission. Its
  // outcome cannot be replaced by an older request, even with the same rank.
  store.dispatch(initializeGame({ m: 1, n: 3 }));
  cut(0);
  cut(1);
  const older = await takeRequest();
  await waitFor(() => message("Submitting score"), "older pending completion");
  button("Review Run")!.click();
  await waitFor(() => !victory(), "review older completion");
  cut(2);
  const newer = await takeRequest();
  if (
    older.body === newer.body ||
    JSON.parse(older.body).achieved_rank !== JSON.parse(newer.body).achieved_rank
  )
    throw Error("same-rank replay fixture is not distinct");
  newer.resolve(submitResponse("personal_best"));
  await waitFor(() => message("New personal best!"), "newer completion succeeded");
  older.resolve(submitResponse("grid_record"));
  await delay(350);
  if (!message("New personal best!")) throw Error("older response replaced newer completion");

  // Restarting even an identical completed grid retires its previous request.
  store.dispatch(initializeGame({ m: 1, n: 1 }));
  const retired = await takeRequest();
  store.dispatch(initializeGame({ m: 1, n: 1 }));
  const replacement = await takeRequest();
  replacement.resolve(submitResponse("own_record_tied"));
  await waitFor(() => message("You matched your own record!"), "replacement singleton result");
  retired.reject(new Error("retired failure"));
  await delay(350);
  if (!message("You matched your own record!")) throw Error("retired request replaced new game");
  store.dispatch(initializeGame({ m: 5, n: 5 }));
  holdSubmissions = false;
}

async function checkReplayJourneys() {
  const request = async (id: number) => {
    await waitFor(
      () => replayRequests.some((r) => r.url.endsWith("?run_id=" + id)),
      "replay " + id,
    );
    return replayRequests.splice(
      replayRequests.findIndex((r) => r.url.endsWith("?run_id=" + id)),
      1,
    )[0];
  };
  const button = (label: string) =>
    Array.from(
      document.querySelectorAll<HTMLButtonElement>(
        ".replay-page-root button, .replay-page-error button",
      ),
    ).find((b) => b.title === label || b.textContent?.trim() === label);
  const title = () => document.querySelector(".replay-header")?.textContent ?? "";
  const counter = () =>
    document.querySelector(".replay-step-counter")?.textContent?.replace(/\s/g, "");
  const step = async (index: number, total: number) => {
    await waitFor(
      () => counter() === String(index).padStart(2, "0") + "/" + String(total).padStart(2, "0"),
      `replay step ${index}/${total}, got ${counter()}`,
    );
  };
  const press = (label: string) => {
    const control = button(label);
    if (!control || control.disabled) throw Error("unavailable replay control: " + label);
    control.click();
  };
  const rootLink = "/replay/1/12/Fixture%20Child?run=12";
  const setSpeed = () => {
    const speed = document.querySelector<HTMLSelectElement>(".replay-speed-btn")!;
    speed.value = "200";
    speed.dispatchEvent(new Event("change", { bubbles: true }));
  };
  const seek = async (index: number, total: number) => {
    const slider = document.querySelector<HTMLInputElement>(".replay-scrubber input")!;
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(
      slider,
      String(index),
    );
    slider.dispatchEvent(new Event("input", { bubbles: true }));
    await step(index, total);
  };

  navigate(rootLink);
  (await request(12)).resolve(Response.json(replayRecord));
  await step(0, 4);
  if (!title().includes("12 × 1") || !button("Fork Run")?.disabled)
    throw Error("canonical dimensions or root fork availability incorrect");
  setSpeed();
  press("Play");
  await step(4, 4);
  if (!button("Play")?.disabled || !button("Fork Run")?.disabled || !button("Next Step")?.disabled)
    throw Error("finished replay still permits play or fork");

  await seek(2, 4);
  await waitFor(
    () =>
      observed.current?.nodes.has("8,0") === true &&
      observed.current.nodes.get("5,0")?.isPendingCut === true,
    "split shown for proof",
  );
  tapGameTile("8,0");
  if (counter() !== "02/04") throw Error("unrelated piece opened a deep dive");
  tapGameTile("5,0");
  await step(0, 1);
  if (
    button("Fork Run") ||
    !document.querySelector(".replay-breadcrumbs")?.textContent?.includes("Saved cuts")
  )
    throw Error("deep dive can be forked or lacks context");
  press("Next Step");
  await step(1, 1);
  press("Main Run");
  await step(2, 4);
  press("Next Step");
  await step(3, 4);
  await waitFor(
    () => observed.current?.nodes.get("9,0")?.isPendingCut === true,
    "saved path shown",
  );
  if (!document.querySelector(".active-step")?.textContent?.includes("Saved Rank: 4"))
    throw Error("nonoptimal saved rank is mislabeled");
  press("Play");
  tapGameTile("9,0");
  await step(0, 3);
  await delay(350);
  if (counter() !== "00/03" || !button("Play")) throw Error("parent tick advanced saved cuts");
  press("Play");
  await step(3, 3);
  press("Main Run");
  await step(3, 4);
  if (!button("Play") || !button("Fork Run") || button("Fork Run")?.disabled)
    throw Error("return to parent lost its playback/fork position");
  assertDocumentFits();

  // Parent links replace the complete viewer; Close restores the prior route.
  document.querySelector<HTMLAnchorElement>(".replay-header a")!.click();
  const parent = await request(11);
  if (button("Fork Run") || document.querySelector(".replay-toolbar"))
    throw Error("previous run controls exposed while loading");
  parent.resolve(Response.json(parentRecord));
  await step(0, 5);
  if (!title().includes("Fixture Parent")) throw Error("parent replay not shown");
  press("Close");
  (await request(12)).resolve(Response.json(replayRecord));
  await step(0, 4);
  await seek(3, 4);
  press("Fork Run");
  await waitFor(
    () =>
      currentPath === "/" &&
      !!document.querySelector(".stage-shell canvas") &&
      observed.current?.nodes.has("9,0") === true,
    "fork gameplay",
  );
  const fork = store.getState().game;
  if (
    fork.fork?.parent_id !== 12 ||
    fork.fork.prefix_steps !== 3 ||
    fork.history.length ||
    fork.maxRank !== 4 ||
    fork.activeGraph?.vertices.length !== 4 ||
    !actionButton("Undo").disabled
  )
    throw Error("fork lost inherited state or permits undoing prefix");

  holdSubmissions = true;
  for (const x of [9, 10]) {
    await waitFor(
      () =>
        observed.current?.nodes.has(x + ",0") === true && actionButton("Cut")?.disabled === true,
      "fork piece " + x,
    );
    tapGameTile(x + ",0");
    await waitFor(() => !actionButton("Cut").disabled, "cut in fork");
    actionButton("Cut").click();
    await waitFor(
      () =>
        store.getState().game.cutsApplied.length === (x === 9 ? 4 : 5) &&
        (x === 10 || store.getState().game.activeGraph?.vertices.length === 2),
      "settled fork cut",
    );
    if (x === 9)
      await waitFor(
        () => !actionButton("Undo").disabled && observed.current?.nodes.size === 2,
        "fork continuation ready",
      );
  }
  await waitFor(() => submitRequests.length === 1, "verified fork submission");
  const posted = submitRequests.shift()!;
  const body = JSON.parse(posted.body);
  if (
    body.m !== 12 ||
    body.n !== 1 ||
    body.achieved_rank !== 5 ||
    body.fork?.parent_id !== 12 ||
    body.fork?.prefix_steps !== 3 ||
    JSON.stringify(body.cut_sequence) !== JSON.stringify(parentRecord.cut_sequence)
  )
    throw Error("fork post lost prefix evidence or continuation");
  posted.resolve(submitResponse("personal_best"));
  await waitFor(
    () =>
      document.querySelector(".victory-overlay")?.textContent?.includes("New personal best!") ===
      true,
    "fork submission result",
  );
  holdSubmissions = false;

  // Deliver an old, deliberately unabortable response after the newer run.
  navigate("/replay/12/1/Old?run=20");
  const old = await request(20);
  navigate("/replay/1/1/New?run=21");
  const fresh = await request(21);
  if (!old.signal?.aborted || document.querySelector(".replay-toolbar"))
    throw Error("retired replay not canceled");
  fresh.resolve(
    Response.json({ ...singleton, id: 21, solver_name: "New", source: "player", prefix_steps: 0 }),
  );
  await step(0, 0);
  old.resolve(Response.json({ ...replayRecord, id: 20 }));
  await delay(150);
  if (!title().includes("Solver: New") || counter() !== "00/00")
    throw Error("late replay displaced newer run");

  navigate("/replay/3/1/Fail?run=22");
  (await request(22)).reject(new Error("Fixture replay connection failed"));
  await waitFor(
    () =>
      !!button("Retry") &&
      document.querySelector(".replay-page-error")?.textContent?.includes("connection failed") ===
        true,
    "replay network failure",
  );
  press("Retry");
  (await request(22)).resolve(
    Response.json({
      id: 22,
      m: 3,
      n: 1,
      rank: 2,
      solver_name: "Fail",
      cut_sequence: [{ t: "invalid", v: [[1, 0]] }],
    }),
  );
  await waitFor(
    () =>
      document.querySelector(".replay-page-error")?.textContent?.includes("action evidence") ===
      true,
    "malformed replay error",
  );
  press("Retry");
  (await request(22)).resolve(Response.json(null));
  await waitFor(
    () =>
      document.querySelector(".replay-page-error")?.textContent?.includes("no longer available") ===
      true,
    "retired replay",
  );
  if (button("Retry")) throw Error("retired replay offered network retry");
  press("Close");
  await waitFor(() => currentPath === "/leaderboard/3/1", "direct replay close");

  for (const url of [
    "/replay/101/1/Invalid?run=12",
    "/replay/1/1/Invalid?run=0",
    "/replay/1/1/Invalid?run=1&run=2",
    "/replay/1/1/Invalid?run=abc",
  ]) {
    navigate(url);
    await waitFor(
      () =>
        document
          .querySelector(".replay-page-error")
          ?.textContent?.includes("no verified replay") === true,
      "invalid replay link",
    );
  }
  if (replayRequests.length) throw Error("invalid replay made a lookup");
  store.dispatch(initializeGame({ m: 5, n: 5 }));
  navigate("/");
  await waitFor(
    () => !!document.querySelector(".stage-shell canvas"),
    "return from replay journeys",
  );
}

const button = (label: string, root: ParentNode = document) =>
  Array.from(root.querySelectorAll<HTMLButtonElement>("button")).find(
    (element) => element.textContent?.trim() === label,
  )!;
const enter = (input: HTMLInputElement | HTMLTextAreaElement, value: string) => {
  const prototype =
    input instanceof HTMLInputElement ? HTMLInputElement.prototype : HTMLTextAreaElement.prototype;
  Object.getOwnPropertyDescriptor(prototype, "value")!.set!.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
};
const keyPress = (
  key: string,
  target: EventTarget = document.body,
  options: KeyboardEventInit = {},
) =>
  target.dispatchEvent(
    new KeyboardEvent("keydown", {
      key,
      ctrlKey: true,
      bubbles: true,
      cancelable: true,
      ...options,
    }),
  );

async function checkGridAndPreferences() {
  const previous = store.getState().game;
  button("New Game").click();
  await waitFor(() => !!document.querySelector('[aria-label="New Game Setup"]'), "grid setup");
  const columns = document.querySelector<HTMLInputElement>('[aria-label="Columns (m)"]')!;
  const start = button("Start Game");
  for (const invalid of ["", "0", "-1", "1.5", "1e1", "101"]) {
    enter(columns, invalid);
    await waitFor(
      () => start.disabled && columns.getAttribute("aria-invalid") === "true",
      "invalid grid",
    );
    start.click();
    if (store.getState().game !== previous) throw Error("invalid grid started");
  }
  enter(columns, "100");
  await waitFor(() => !start.disabled, "upper grid limit");
  enter(columns, "5");
  await waitFor(() => columns.value === "5" && !start.disabled, "valid grid");
  start.click();
  await waitFor(() => !document.querySelector(".modal-overlay"), "grid dialog closed");
  if (store.getState().game === previous || store.getState().game.gridSize.m !== 5)
    throw Error("valid grid did not start");

  const settings = store.getState().settings;
  store.dispatch(setMode(settings.mode === "light" ? "dark" : "light"));
  if (JSON.parse(localStorage.getItem("howl_settings")!).mode !== store.getState().settings.mode)
    throw Error("settings not persisted");
  store.dispatch(setMode(settings.mode));

  store.dispatch(resetTutorials());
  await waitFor(
    () => store.getState().userPreferences.activeTooltip === "hasSeenZoomPan",
    "reset onboarding",
  );
  navigate("/issues");
  await waitFor(
    () => currentPath === "/issues" && store.getState().userPreferences.activeTooltip === null,
    "tooltip released on navigation",
  );
}

async function checkIssues() {
  const take = async (method: string) => {
    await waitFor(
      () => issueRequests.some((request) => request.method === method),
      "issue " + method,
    );
    return issueRequests.splice(
      issueRequests.findIndex((request) => request.method === method),
      1,
    )[0];
  };
  const modal = () => document.querySelector<HTMLElement>(".issue-modal")!;
  const row = () => document.querySelector<HTMLElement>(".issues-table tbody tr")!;
  const description = () => modal().querySelector<HTMLTextAreaElement>("textarea")!;
  const fail = () => new Response(null, { status: 503 });

  (await take("GET")).resolve(fail());
  await waitFor(
    () => !!button("Retry") && !document.querySelector(".empty-state"),
    "issues list failure",
  );
  button("Retry").click();
  (await take("GET")).resolve(Response.json([issue]));
  await waitFor(
    () => !!row() && store.getState().userPreferences.activeTooltip === "hasSeenFeatureRequest",
    "issues list and tip",
  );
  assertDocumentFits();
  const tip = button("Got it!").parentElement!.getBoundingClientRect();
  if (tip.left < -1 || tip.right > innerWidth + 1) throw Error("issue tooltip overflows");
  const list = document.querySelector<HTMLElement>(".issues-content")!;
  if (list.scrollWidth > list.clientWidth && getComputedStyle(list).overflowX !== "auto")
    throw Error("issue columns clipped");
  button("Got it!").click();
  await waitFor(() => store.getState().userPreferences.activeTooltip === null, "tip dismissed");
  const persisted = JSON.parse(localStorage.getItem("howl_user_prefs")!);
  if (!persisted.tutorialsSeen.hasSeenFeatureRequest || "activeTooltip" in persisted)
    throw Error("tooltip persistence");
  row().click();
  await waitFor(() => !!modal(), "issue view");
  if (modal().querySelector('[title="Edit Issue"], [title="Delete Issue"]'))
    throw Error("player admin actions");
  modal().querySelector<HTMLButtonElement>('[title="Close"]')!.click();
  await waitFor(() => !modal(), "close issue");
  button("Report Issue").click();
  await waitFor(() => !!modal() && !!description(), "reopened create");
  const bounds = modal().getBoundingClientRect();
  if (bounds.left < 0 || bounds.right > innerWidth || bounds.top < 0 || bounds.bottom > innerHeight)
    throw Error("issue form exceeds viewport");
  enter(description(), "New report");
  const submit = button("Submit Report", modal());
  submit.click();
  submit.click();
  const post = await take("POST");
  if (JSON.parse(post.body).description !== "New report" || issueRequests.length)
    throw Error("duplicate or wrong report");
  document.querySelector<HTMLElement>(".modal-backdrop")!.click();
  await waitFor(
    () => !!modal() && button("Saving...", modal()).disabled,
    "pending report stays open",
  );
  post.resolve(fail());
  await waitFor(() => !!modal().querySelector('[role="alert"]'), "report failure");
  if (description().value !== "New report") throw Error("failed report lost draft");
  button("Submit Report", modal()).click();
  (await take("POST")).resolve(Response.json({ ...issue, id: 9, description: "New report" }));
  await waitFor(
    () => !modal() && document.querySelectorAll(".issues-table tbody tr").length === 2,
    "report success",
  );

  await signIn("login", "Fixture admin", "synthetic");
  (await take("GET")).resolve(Response.json([issue]));
  await waitFor(() => !!row(), "admin issues list");
  row().click();
  await waitFor(() => !!modal()?.querySelector('[title="Edit Issue"]'), "admin issue edit");
  modal().querySelector<HTMLButtonElement>('[title="Edit Issue"]')!.click();
  await waitFor(() => !!description(), "edit form");
  enter(description(), "Discard this draft");
  button("Cancel", modal()).click();
  await waitFor(() => !!modal().querySelector(".issue-view-body"), "cancel edit");
  if (
    !modal().textContent?.includes(issue.description) ||
    modal().textContent?.includes("Discard this draft")
  )
    throw Error("cancel displayed unsaved changes");
  modal().querySelector<HTMLButtonElement>('[title="Edit Issue"]')!.click();
  await waitFor(() => !!description(), "edit again");
  enter(description(), "Edited");
  button("Save Changes", modal()).click();
  const patch = await take("PATCH");
  if (!patch.url.endsWith("/8") || JSON.parse(patch.body).description !== "Edited")
    throw Error("wrong issue updated");
  patch.resolve(Response.json({ ...issue, description: "Edited" }));
  await waitFor(() => !modal(), "edit success");
  row().click();
  await waitFor(() => !!modal()?.querySelector('[title="Delete Issue"]'), "updated issue view");
  if (!modal().textContent?.includes("Edited")) throw Error("updated issue missing");
  modal().querySelector<HTMLButtonElement>('[title="Delete Issue"]')!.click();
  await waitFor(() => !!button("Delete", modal()), "delete confirm");
  button("Delete", modal()).click();
  (await take("DELETE")).resolve(fail());
  await waitFor(() => !!modal().querySelector('[role="alert"]'), "delete failure");
  button("Delete", modal()).click();
  (await take("DELETE")).resolve(new Response(null, { status: 204 }));
  await waitFor(() => !modal() && !!document.querySelector(".empty-state"), "delete success");
  await signIn("player", "Fixture");
  (await take("GET")).resolve(Response.json([]));
  navigate("/");
  await waitFor(() => !!document.querySelector(".stage-shell canvas"), "return from issues");
  await waitFor(
    () => store.getState().userPreferences.activeTooltip === "hasSeenZoomPan",
    "undismissed tooltip returns",
  );
  button("Got it!").click();
  await waitFor(
    () => store.getState().userPreferences.activeTooltip === null,
    "zoom tooltip dismissed",
  );
  // The other tutorials are covered by prior gameplay journeys. Resetting them
  // should not interfere with the remaining keyboard test.
  store.dispatch(markAsSeen("hasSeenShiftClick"));
}

async function play() {
  await signIn("player", "Fixture");
  // Reproduce retirement before the first render of a delayed position tween.
  // A partial kill of a larger set of targets used to leave this tween queued.
  const tile = new Graphics();
  const glow = new Graphics();
  gsap.to([tile, glow], { x: 10, y: 10, duration: 0.1, delay: 0.2 });
  gsap.to([tile.scale, glow.scale], { x: 1, duration: 0.1, delay: 0.2 });
  cancelTileTweens(tile, glow);
  if (gsap.getTweensOf([tile, glow, tile.scale, glow.scale]).length) {
    throw Error("retired tile still has queued tweens");
  }
  tile.destroy();
  glow.destroy();
  await waitFor(
    () => !!document.querySelector(".stage-shell canvas") && !!result.dataset.replay,
    "canvas or replay",
  );
  assertDocumentFits();
  await checkSingleton();
  await checkCutReset();
  await checkLeaderboard();
  await checkReplaySizing();
  await checkRenderer();
  await checkGameplayHints();
  await checkSubmissionLifecycle();
  await checkReplayJourneys();
  await checkGridAndPreferences();
  await checkIssues();
  await delay(1100);
  assertDocumentFits();
  const canvas = document.querySelector(".stage-shell canvas")!;
  const rect = canvas.getBoundingClientRect();
  if (rect.width < 250 || rect.height < 250) throw Error("board dimensions");
  await selectCenterAndCut();
  const pending = store.getState().game;
  keyPress("z");
  if (store.getState().game !== pending) throw Error("keyboard during animation");
  await waitFor(() => !actionButton("Undo").disabled, "cut");
  const size = () => store.getState().game.activeGraph?.vertices.length;
  if (size() !== 24) throw Error("cut count");
  button("New Game").click();
  await waitFor(() => !!document.querySelector(".modal-overlay"), "keyboard modal");
  keyPress("z");
  if (size() !== 24) throw Error("undo behind modal");
  button("Cancel").click();
  await waitFor(() => !document.querySelector(".modal-overlay"), "modal closed");
  const input = document.createElement("input");
  document.body.append(input);
  input.focus();
  keyPress("z", input);
  input.remove();
  if (size() !== 24) throw Error("undo while typing");
  keyPress("z");
  await waitFor(() => size() === 25 && !actionButton("Redo").disabled, "keyboard undo");
  keyPress("Z", document.body, { ctrlKey: false, metaKey: true, shiftKey: true });
  await waitFor(() => size() === 24, "keyboard redo");
  actionButton("Undo").click();
  await waitFor(() => size() === 25, "button undo");
  keyPress("y");
  await waitFor(() => size() === 24, "Ctrl+Y redo");
  await delay(1200);

  if (!result.dataset.status) report("PASS");
}

play().catch((error) => report("Failure " + error.message));
