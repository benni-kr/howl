import React, { useEffect, useState } from "react";
import "./ReplayPage.css";
import { Link, useSearchParams, useParams, useNavigate, useLocation } from "react-router-dom";
import { useDispatch, useSelector } from "react-redux";
import { fetchReplay, decodeReplayActions, type TopScoreResponse } from "../api/api";
import { forkGame } from "../state/gameSlice";
import PixiVisualizer from "../components/game-page/PixiVisualizer";
import { RootState } from "../state/store";
import { useReplayEngine, prepareReplay, type PlaybackContext } from "../hooks/useReplayEngine";
import { selectActivePalette } from "../state/settingsSlice";
import { DynamicEliminationTree } from "../components/replay-page/DynamicEliminationTree";
import { OnboardingTooltip } from "../components/ui/OnboardingTooltip";
import { ActionLog } from "../components/replay-page/ActionLog";
import { useStageSize } from "../hooks/useStageSize";
import { MAX_GRID_SIDE } from "../utils/gridBoundLookup";
import { buildForkState } from "../utils/replay";

function positiveInteger(value: string | null | undefined, maximum: number) {
  if (!value || !/^[1-9]\d*$/.test(value)) return null;
  const number = Number(value);
  return Number.isSafeInteger(number) && number <= maximum ? number : null;
}

export default function ReplayPage() {
  const { m, n, solverName } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const mNum = positiveInteger(m, MAX_GRID_SIDE);
  const nNum = positiveInteger(n, MAX_GRID_SIDE);
  const runId =
    params.getAll("run").length === 1 ? positiveInteger(params.get("run"), 2147483647) : null;
  const close = () => {
    if (location.state?.replayBack === true) navigate(-1);
    else
      navigate(mNum && nNum ? `/leaderboard/${mNum}/${nNum}` : "/leaderboard", { replace: true });
  };

  if (!mNum || !nNum || !solverName || !runId) {
    return (
      <ReplayError
        message="This link has no verified replay. Open a run from the leaderboard."
        onClose={close}
      />
    );
  }

  // A new run owns a new loader and viewer, so not even the first render
  // after navigation can expose the previous run's fork or playback controls.
  return (
    <ReplayLoader
      key={`${mNum}/${nNum}/${runId}`}
      m={mNum}
      n={nNum}
      runId={runId}
      onClose={close}
    />
  );
}

function ReplayError({
  message,
  onClose,
  onRetry,
}: {
  message: string;
  onClose: () => void;
  onRetry?: () => void;
}) {
  return (
    <div className="replay-page-error" role="alert">
      <p>{message}</p>
      <div className="replay-header-row">
        {onRetry && (
          <button className="btn primary" type="button" onClick={onRetry}>
            Retry
          </button>
        )}
        <button className="btn secondary" type="button" onClick={onClose}>
          Close
        </button>
      </div>
    </div>
  );
}

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string; retry: boolean }
  | { status: "ready"; record: TopScoreResponse; root: PlaybackContext };

function ReplayLoader({
  m,
  n,
  runId,
  onClose,
}: {
  m: number;
  n: number;
  runId: number;
  onClose: () => void;
}) {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [revision, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const record = await fetchReplay(m, n, runId, controller.signal);
        if (controller.signal.aborted) return;
        if (!record) {
          setState({
            status: "error",
            message: "This replay is no longer available. Open a current run from the leaderboard.",
            retry: false,
          });
          return;
        }
        const root = prepareReplay(
          "Main Run",
          record.m,
          record.n,
          record.cut_sequence,
          record.rank,
        );
        setState({ status: "ready", record, root });
      } catch (error) {
        if (controller.signal.aborted) return;
        setState({
          status: "error",
          message: error instanceof Error ? error.message : "Could not load replay.",
          retry: true,
        });
      }
    }
    void load();
    return () => controller.abort();
  }, [m, n, runId, revision]);

  if (state.status === "loading")
    return <div className="replay-page-loading">Loading replay...</div>;
  if (state.status === "error")
    return (
      <ReplayError
        message={state.message}
        onClose={onClose}
        onRetry={
          state.retry
            ? () => {
                setState({ status: "loading" });
                retry((value) => value + 1);
              }
            : undefined
        }
      />
    );
  return <ReplayViewer record={state.record} root={state.root} onClose={onClose} />;
}

function ReplayViewer({
  record,
  root,
  onClose,
}: {
  record: TopScoreResponse;
  root: PlaybackContext;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const dispatch = useDispatch();
  const settings = useSelector((state: RootState) => state.settings);
  const activePalette = selectActivePalette({ settings });
  const activeColor = "#" + activePalette.tileA.toString(16).padStart(6, "0");
  const { width, height, containerRef } = useStageSize(true);
  const [isTreeModalOpen, setIsTreeModalOpen] = useState(false);
  const [diveError, setDiveError] = useState<string | null>(null);
  const engine = useReplayEngine(root);

  const handleDeepDiveRequest = (graphIndex: number) => {
    const { m, n, sequence } = engine.activeContext;
    const pending = sequence[engine.currentStep];
    if (pending?.type !== "vaporize" || !pending.proof) return;
    const { activeGraph, recentCutGraphs } = engine.boardState;
    const target = graphIndex === 0 ? activeGraph : recentCutGraphs[graphIndex - 1];
    const first = pending.vertices[0];
    if (!first || !target?.vertices.some((v) => v.x === first.x && v.y === first.y)) return;
    try {
      const proof = decodeReplayActions(pending.proof, m, n);
      const context = prepareReplay("Saved cuts", m, n, proof, pending.optimal_rank, target);
      setDiveError(null);
      engine.diveIn(context);
    } catch {
      engine.pause();
      setDiveError("The saved cuts could not be displayed.");
    }
  };

  const seek = (step: number) => {
    setDiveError(null);
    engine.setStep(step);
  };

  const forkedState =
    engine.stack.length === 1
      ? buildForkState(record.id, root.sequence, engine.currentStep, engine.boardState)
      : null;
  const handleFork = () => {
    if (!forkedState) return;
    engine.pause();
    dispatch(forkGame(forkedState));
    navigate("/");
  };

  const pendingAction = engine.activeContext.sequence[engine.currentStep];
  const overridePendingCutSet = pendingAction?.vertices || [];
  const vaporizeActionType =
    pendingAction?.type === "vaporize" ||
    pendingAction?.type === "ignore" ||
    pendingAction?.type === "subgraph"
      ? pendingAction.type
      : null;

  return (
    <div className="replay-page-root">
      {/* Header */}
      <div className="replay-header">
        <div className="replay-header-top">
          <div>
            <h2 className="replay-title">
              Replay: {record.m} &times; {record.n}
            </h2>
            <div className="muted">
              Solver: <strong className="replay-title-highlight">{record.solver_name}</strong>{" "}
              &bull; Rank: <strong>{record.rank}</strong>
              {record.prefix_steps > 0 && !record.parent_id && (
                <>
                  {" "}
                  · Forked from {record.parent_alias} after {record.prefix_steps} steps
                </>
              )}
              {record.parent_id && (
                <>
                  {" "}
                  · Forked from{" "}
                  <Link
                    to={`/replay/${record.m}/${record.n}/${encodeURIComponent(record.parent_alias ?? "parent")}?run=${record.parent_id}`}
                    state={{ replayBack: true }}
                  >
                    {record.parent_alias ?? "parent"}
                  </Link>{" "}
                  after {record.prefix_steps} steps
                </>
              )}
            </div>
          </div>
          <div className="replay-header-row">
            {engine.stack.length === 1 && (
              <button
                className="btn primary"
                onClick={handleFork}
                disabled={!forkedState}
                title={
                  forkedState
                    ? "Continue with a different solution"
                    : "Choose an intermediate step of a verified replay"
                }
              >
                Fork Run
              </button>
            )}
            <button className="btn secondary replay-control-btn" onClick={onClose} title="Close">
              <svg
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <line x1="18" y1="6" x2="6" y2="18"></line>
                <line x1="6" y1="6" x2="18" y2="18"></line>
              </svg>
            </button>
          </div>
        </div>

        {/* Breadcrumbs */}
        {engine.stack.length > 0 && (
          <div className="replay-breadcrumbs">
            {engine.stack.map(({ context }, idx) => (
              <React.Fragment key={idx}>
                {idx > 0 && <span className="replay-breadcrumb-separator">/</span>}
                {idx < engine.stack.length - 1 ? (
                  <button
                    className="replay-breadcrumb-link"
                    type="button"
                    onClick={() => {
                      setDiveError(null);
                      engine.diveOut(idx);
                    }}
                  >
                    {context.title}
                  </button>
                ) : (
                  <strong>{context.title}</strong>
                )}
              </React.Fragment>
            ))}
          </div>
        )}
      </div>

      {diveError && (
        <p className="replay-page-error" role="alert">
          {diveError}
        </p>
      )}

      {/* 3-Pane Layout */}
      <div className="replay-container">
        {/* Pane 1: Canvas */}
        <div ref={containerRef} className="replay-canvas-pane">
          <div className="replay-main-area">
            {width > 0 && height > 0 && (
              <PixiVisualizer
                width={width}
                height={height}
                splitView={false}
                onPendingCutSetChange={() => {}}
                resetToken={0}
                bankedGraphs={engine.boardState.bankedGraphs}
                settings={{
                  ...settings,
                  showCoordinateSystem: false,
                  showGridLines: false,
                  showGridIndices: false,
                }}
                overrideState={engine.boardState}
                readOnly={true}
                onDeepDiveRequest={handleDeepDiveRequest}
                overridePendingCutSet={overridePendingCutSet}
                vaporizeActionType={vaporizeActionType}
              />
            )}
            {pendingAction?.type === "vaporize" && (
              <OnboardingTooltip
                tutorialKey="hasSeenReplayDeepDive"
                position="fixed-canvas"
                content="🤿 Tip: You can click on vaporized blocks to dive deep and see exactly how they were solved!"
              />
            )}
          </div>
        </div>

        {/* Right Panes */}
        <div className="replay-side-pane">
          {/* Pane 2: Action Log */}
          <ActionLog
            key={engine.stack.length}
            sequence={engine.activeContext.sequence}
            currentStep={engine.currentStep}
            activeColor={activeColor}
          />

          {/* Pane 3: Elimination Tree (Dynamic) */}
          <div className="replay-tree-sidebar custom-scrollbar">
            <div className="replay-tree-header">
              <h3 className="replay-tree-title">Elimination Tree</h3>
              <button
                className="btn secondary replay-tree-expand-btn"
                onClick={() => setIsTreeModalOpen(true)}
                title="Expand Tree"
              >
                <svg
                  width="14"
                  height="14"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M15 3h6v6"></path>
                  <path d="M9 21H3v-6"></path>
                  <path d="M21 3l-7 7"></path>
                  <path d="M3 21l7-7"></path>
                </svg>
              </button>
            </div>
            <div className="replay-tree-content">
              <div className="replay-tree-help muted">
                Tree depth: <strong>{engine.boardState.maxRank}</strong>
              </div>

              <DynamicEliminationTree rootNode={engine.boardState.treeRoot} />
            </div>
          </div>
        </div>
      </div>

      {/* VCR Toolbar */}
      <div className="replay-toolbar">
        <div className="replay-controls">
          <button
            className="btn secondary replay-control-btn"
            onClick={() => seek(engine.currentStep - 1)}
            disabled={engine.currentStep === 0}
            title="Previous Step"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="currentColor"
            >
              <polygon points="17 19 7 12 17 5 17 19"></polygon>
              <rect x="5" y="5" width="2" height="14"></rect>
            </svg>
          </button>
          <button
            className="btn primary replay-play-btn"
            onClick={engine.isPlaying ? engine.pause : engine.play}
            disabled={engine.currentStep === engine.totalSteps}
            title={engine.isPlaying ? "Pause" : "Play"}
          >
            {engine.isPlaying ? (
              <svg
                xmlns="http://www.w3.org/2000/svg"
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="currentColor"
              >
                <rect x="6" y="5" width="4" height="14"></rect>
                <rect x="14" y="5" width="4" height="14"></rect>
              </svg>
            ) : (
              <svg
                xmlns="http://www.w3.org/2000/svg"
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="currentColor"
              >
                <polygon points="6 4 20 12 6 20 6 4"></polygon>
              </svg>
            )}
          </button>
          <button
            className="btn secondary replay-control-btn"
            onClick={() => seek(engine.currentStep + 1)}
            disabled={engine.currentStep === engine.totalSteps}
            title="Next Step"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="currentColor"
            >
              <polygon points="7 19 17 12 7 5 7 19"></polygon>
              <rect x="17" y="5" width="2" height="14"></rect>
            </svg>
          </button>
        </div>

        <div className="replay-scrubber">
          <span className="replay-step-counter muted">
            {String(engine.currentStep).padStart(2, "0")} /{" "}
            {String(engine.totalSteps).padStart(2, "0")}
          </span>
          <input
            type="range"
            min={0}
            max={engine.totalSteps}
            value={engine.currentStep}
            onChange={(e) => seek(parseInt(e.target.value, 10))}
            style={{ flex: 1, cursor: "pointer", accentColor: activeColor }}
          />
        </div>

        <div className="replay-speed-controls">
          <span className="replay-speed-label muted">Speed:</span>
          <select
            className="input replay-speed-btn"
            value={engine.playbackSpeed}
            onChange={(e) => engine.setPlaybackSpeed(parseInt(e.target.value, 10))}
          >
            <option value={2000}>0.5x</option>
            <option value={1000}>1.0x</option>
            <option value={500}>2.0x</option>
            <option value={200}>5.0x</option>
          </select>
        </div>
      </div>

      {/* Tree Modal */}
      {isTreeModalOpen && (
        <div
          className="modal-overlay"
          onClick={() => setIsTreeModalOpen(false)}
          style={{ zIndex: 1000 }}
        >
          <div
            className="modal-content custom-scrollbar"
            onClick={(e) => e.stopPropagation()}
            style={{
              width: "90vw",
              height: "90vh",
              maxWidth: "none",
              overflow: "auto",
              display: "flex",
              flexDirection: "column",
              background: "var(--bg-main)",
            }}
          >
            <div className="replay-tree-modal-header">
              <div>
                <h2 className="replay-tree-title">Elimination Tree</h2>
                <div className="replay-tree-modal-depth muted">
                  Tree depth: <strong>{engine.boardState.maxRank}</strong>
                </div>
              </div>
              <button className="btn secondary" onClick={() => setIsTreeModalOpen(false)}>
                Close
              </button>
            </div>
            <div className="replay-tree-modal-content">
              <DynamicEliminationTree rootNode={engine.boardState.treeRoot} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
