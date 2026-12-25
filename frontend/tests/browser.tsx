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
import {
  initializeGame,
  getLocalGraphFingerprint,
  type Graph,
  type ShapeHint,
  type Vertex,
} from "../src/state/gameSlice";
import { type SettingsState, THEMES } from "../src/state/settingsSlice";
import { buildGridGraph } from "../src/utils/graphUtils";
import { store } from "../src/state/store";
import { markAsSeen } from "../src/state/userPreferencesSlice";
import { useReplayEngine } from "../src/hooks/useReplayEngine";
import GamePage from "../src/pages/GamePage";
import LeaderboardPage from "../src/pages/LeaderboardPage";
import ReplayPage from "../src/pages/ReplayPage";
import TopNavBar from "../src/components/layout/TopNavBar";
import { cancelTileTweens, PixiEngine } from "../src/components/game-page/PixiEngine";
import PixiVisualizer from "../src/components/game-page/PixiVisualizer";
import "../src/styles/styles.css";

let submissions = 0;
const leaderboardRequests: {
  url: string;
  resolve: (response: Response) => void;
  reject: (error: Error) => void;
}[] = [];
const singleton = { m: 1, n: 1, rank: 1, solver_name: "Fixture", cut_sequence: [] };
window.fetch = async (input) => {
  const url = String(input);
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
  if (url.endsWith("/check_shapes")) return Response.json({ results: [] });
  if (url.endsWith("/submit_solution")) {
    submissions++;
    return Response.json({
      run_id: 1,
      updated: true,
      outcome: "first_solution",
      solution: singleton,
    });
  }
  return Response.json(submissions && url.endsWith("/solution/1/1") ? singleton : null);
};
for (const key of ["hasSeenShiftClick", "hasSeenZoomPan"]) store.dispatch(markAsSeen(key));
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

function ReplayProbe() {
  const { currentStep, boardState, setStep } = useReplayEngine(80, 1, path);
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
function FixtureApp() {
  const location = useLocation();
  navigate = useNavigate();
  return (
    <div className={location.pathname === "/" ? "app-shell" : "app-shell no-sidebar"}>
      <TopNavBar alias="FixtureWithALongUnbrokenPlayerName" onEditAlias={() => {}} />
      <Routes>
        <Route path="/" element={<GamePage />} />
        <Route path="/leaderboard" element={<LeaderboardPage />} />
        <Route path="/leaderboard/:m/:n" element={<LeaderboardPage />} />
        <Route path="/replay/:m/:n/:solverName" element={<ReplayPage />} />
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

async function play() {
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
  await delay(1100);
  assertDocumentFits();
  const canvas = document.querySelector(".stage-shell canvas")!;
  const rect = canvas.getBoundingClientRect();
  if (rect.width < 250 || rect.height < 250) throw Error("board dimensions");
  await selectCenterAndCut();
  await waitFor(() => !actionButton("Undo").disabled, "cut");
  const size = () => store.getState().game.activeGraph?.vertices.length;
  if (size() !== 24) throw Error("cut count");
  actionButton("Undo").click();
  await waitFor(() => size() === 25 && !actionButton("Redo").disabled, "undo");
  actionButton("Redo").click();
  await waitFor(() => size() === 24, "redo");
  await delay(1200);

  if (!result.dataset.status) report("PASS");
}

play().catch((error) => report("Failure " + error.message));
