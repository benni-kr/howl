// Self-contained smoke test. All responses are synthetic, even on a connected device.
import { useEffect } from "react";
import { createRoot } from "react-dom/client";
import { Provider } from "react-redux";
import { MemoryRouter } from "react-router-dom";
import { Graphics } from "pixi.js";
import gsap from "gsap";
import { initializeGame } from "../src/state/gameSlice";
import { store } from "../src/state/store";
import { markAsSeen } from "../src/state/userPreferencesSlice";
import { useReplayEngine } from "../src/hooks/useReplayEngine";
import GamePage from "../src/pages/GamePage";
import TopNavBar from "../src/components/layout/TopNavBar";
import { cancelTileTweens } from "../src/components/game-page/PixiEngine";
import "../src/styles/styles.css";

let submissions = 0;
const singleton = { m: 1, n: 1, rank: 1, solver_name: "Fixture", cut_sequence: [] };
window.fetch = async (input) => {
  const url = String(input);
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

createRoot(document.getElementById("root")!).render(
  <Provider store={store}>
    <MemoryRouter>
      <ReplayProbe />
      <div className="app-shell">
        <TopNavBar alias="Fixture" onEditAlias={() => {}} />
        <GamePage />
      </div>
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
  await checkSingleton();
  await delay(1100);
  const canvas = document.querySelector(".stage-shell canvas")!;
  const rect = canvas.getBoundingClientRect();
  if (rect.width < 250 || rect.height < 250) throw Error("board dimensions");
  const button = (name: string) =>
    Array.from(document.querySelectorAll<HTMLButtonElement>(".action-bar button")).find(
      (b) => b.textContent?.trim() === name,
    )!;
  // Select the center tile on a fresh 5×5 board.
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
  await waitFor(() => !button("Cut").disabled, "selection");
  button("Cut").click();
  await waitFor(() => !button("Undo").disabled, "cut");
  const size = () => store.getState().game.activeGraph?.vertices.length;
  if (size() !== 24) throw Error("cut count");
  button("Undo").click();
  await waitFor(() => size() === 25 && !button("Redo").disabled, "undo");
  button("Redo").click();
  await waitFor(() => size() === 24, "redo");
  await delay(1200);
  if (!result.dataset.status) report("PASS");
}

play().catch((error) => report("Failure " + error.message));
