// Self-contained smoke test. All responses are synthetic, even on a connected device.
import { useEffect } from "react";
import { createRoot } from "react-dom/client";
import { Provider } from "react-redux";
import { MemoryRouter } from "react-router-dom";
import { store } from "../src/state/store";
import { markAsSeen } from "../src/state/userPreferencesSlice";
import { useReplayEngine } from "../src/hooks/useReplayEngine";
import GamePage from "../src/pages/GamePage";
import TopNavBar from "../src/components/layout/TopNavBar";
import "../src/styles/styles.css";

window.fetch = async (input) =>
  Response.json(
    String(input).endsWith("/check_shapes") ? { results: [] } : null,
  );
for (const key of ["hasSeenShiftClick", "hasSeenZoomPan"])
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
  result.textContent =
    status +
    " · " +
    innerWidth +
    "px · replay " +
    result.dataset.replay +
    " ms";
}
window.addEventListener("error", (event) => report("Failure " + event.message));
window.addEventListener("unhandledrejection", (event) =>
  report("Failure " + event.reason),
);

function ReplayProbe() {
  const { currentStep, boardState, setStep } = useReplayEngine(80, 1, path);
  useEffect(() => {
    if (currentStep === 0) setStep(79);
    if (
      currentStep === 79 &&
      boardState.maxRank === 80 &&
      !boardState.activeGraph
    ) {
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

async function play() {
  await waitFor(
    () =>
      !!document.querySelector(".stage-shell canvas") &&
      !!result.dataset.replay,
    "canvas or replay",
  );
  await delay(1100);
  const canvas = document.querySelector(".stage-shell canvas")!;
  const rect = canvas.getBoundingClientRect();
  if (rect.width < 250 || rect.height < 250) throw Error("board dimensions");
  const button = (name: string) =>
    Array.from(
      document.querySelectorAll<HTMLButtonElement>(".action-bar button"),
    ).find((b) => b.textContent?.trim() === name)!;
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
