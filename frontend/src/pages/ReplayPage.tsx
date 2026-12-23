import React, { useEffect, useState, useRef } from "react";
import "./ReplayPage.css";
import { Link, useSearchParams, useParams, useNavigate } from "react-router-dom";
import { useDispatch, useSelector } from "react-redux";
import { fetchTopScore, type TopScoreResponse } from "../api/api";
import { forkGame, GameState } from "../state/gameSlice";
import PixiVisualizer from "../components/game-page/PixiVisualizer";
import { RootState } from "../state/store";
import { useReplayEngine } from "../hooks/useReplayEngine";
import { decompactSequence } from "../api/api";
import { selectActivePalette } from "../state/settingsSlice";
import { DynamicEliminationTree } from "../components/replay-page/DynamicEliminationTree";
import { OnboardingTooltip } from "../components/ui/OnboardingTooltip";

import { ActionLog } from "../components/replay-page/ActionLog";
import { useStageSize } from "../hooks/useStageSize";
import { CutHistoryAction } from "../state/gameSlice";

export default function ReplayPage() {
  const { m, n, solverName } = useParams();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const runId = params.get("run");
  const [record, setRecord] = useState<TopScoreResponse | null>(null);
  const dispatch = useDispatch();
  const settings = useSelector((state: RootState) => state.settings);
  const activePalette = selectActivePalette({ settings });
  const activeColor = "#" + activePalette.tileA.toString(16).padStart(6, "0");

  const canvasContainerRef = useRef<HTMLDivElement>(null);
  const { width, height } = useStageSize();

  const mNum = Number(m);
  const nNum = Number(n);
  const validBoard = [mNum, nNum].every((v) => Number.isInteger(v) && v >= 1 && v <= 100);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [globalSequence, setGlobalSequence] = useState<CutHistoryAction[]>([]);
  const [rank, setRank] = useState(0);
  const [isTreeModalOpen, setIsTreeModalOpen] = useState(false);
  const [actualM, setActualM] = useState<number>(1);
  const [actualN, setActualN] = useState<number>(1);

  const engine = useReplayEngine(actualM, actualN, globalSequence);

  useEffect(() => {
    let active = true;
    setError(null);
    if (!validBoard || !solverName || !runId) {
      setLoading(false);
      setError("This link has no verified replay. Open a run from the leaderboard.");
      return;
    }
    setLoading(true);
    fetchTopScore(mNum, nNum, runId)
      .then((data) => {
        if (!active) return;
        if (data && data.cut_sequence) {
          setRecord(data);
          setGlobalSequence(data.cut_sequence);
          setRank(data.rank);
          if (data.m) setActualM(data.m);
          if (data.n) setActualN(data.n);
        } else {
          setError("Could not load replay data.");
        }
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(err.message);
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [mNum, nNum, solverName, runId, validBoard]);

  const handleDeepDiveRequest = (graphIndex: number) => {
    const { m, n, sequence } = engine.activeContext;
    const pending = sequence[engine.currentStep];
    if (pending?.type !== "vaporize" || !pending.proof) return;
    const { activeGraph, recentCutGraphs } = engine.boardState;
    const target = graphIndex === 0 ? activeGraph : recentCutGraphs[graphIndex - 1];
    const first = pending.vertices[0];
    if (!target?.vertices.some((v) => v.x === first.x && v.y === first.y)) return;
    engine.diveIn("Saved cuts", m, n, decompactSequence(pending.proof), { ...target, baseRank: 0 });
  };

  const canFork =
    record &&
    engine.activeContext.id === "root" &&
    engine.currentStep > 0 &&
    engine.currentStep < globalSequence.length &&
    !!engine.boardState.activeGraph;
  const handleFork = () => {
    if (!canFork) return;
    // Combine all current open graphs
    const allGraphs = [
      ...(engine.boardState.activeGraph ? [engine.boardState.activeGraph] : []),
      ...engine.boardState.recentCutGraphs,
      ...engine.boardState.bankedGraphs,
    ];

    let selectedIndex = 0;
    const pendingAction = engine.activeContext.sequence[engine.currentStep];
    if (pendingAction && pendingAction.vertices && pendingAction.vertices.length > 0) {
      const firstVertexKey = `${pendingAction.vertices[0].x},${pendingAction.vertices[0].y}`;
      const foundIndex = allGraphs.findIndex((g) =>
        g.vertices.some((v) => `${v.x},${v.y}` === firstVertexKey),
      );
      if (foundIndex !== -1) {
        selectedIndex = foundIndex;
      }
    }

    const newActive = allGraphs[selectedIndex] || null;
    const newBanked = allGraphs.filter((_, i) => i !== selectedIndex);

    const forkedState: GameState = {
      fork: { parent_id: record.id, prefix_steps: engine.boardState.cutsApplied.length },
      activeGraph: newActive,
      bankedGraphs: newBanked,
      recentCutGraphs: [], // Cleared to bypass the select screen
      maxRank: engine.boardState.maxRank,
      gridSize: engine.boardState.gridSize,
      cutsApplied: engine.boardState.cutsApplied,
      history: [],
      futureHistory: [],
    };
    dispatch(forkGame(forkedState));
    navigate("/");
  };

  if (loading) return <div className="replay-page-loading">Loading replay...</div>;
  if (error) return <div className="replay-page-error">Error: {error}</div>;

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
              Replay: {mNum} &times; {nNum}
            </h2>
            <div className="muted">
              Solver: <strong className="replay-title-highlight">{record?.solver_name}</strong>{" "}
              &bull; Rank: <strong>{rank}</strong>
              {record?.assisted && " · Uses shortcuts"}
              {record && record.prefix_steps > 0 && !record.parent_id && (
                <>
                  {" "}
                  · Forked from {record.parent_alias} after {record.prefix_steps} steps
                </>
              )}
              {record?.parent_id && (
                <>
                  {" "}
                  · Forked from{" "}
                  <Link
                    to={`/replay/${actualM}/${actualN}/${encodeURIComponent(record.parent_alias ?? "parent")}?run=${record.parent_id}`}
                  >
                    {record.parent_alias}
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
                disabled={!canFork}
                title={
                  canFork
                    ? "Continue as a research fork"
                    : "Choose an intermediate step of a verified replay"
                }
              >
                Fork Run
              </button>
            )}
            <button
              className="btn secondary replay-control-btn"
              onClick={() => navigate(-1)}
              title="Close"
            >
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
            {engine.stack.map((ctx, idx) => (
              <React.Fragment key={ctx.id}>
                {idx > 0 && <span className="replay-breadcrumb-separator">/</span>}
                <span
                  onClick={() => idx < engine.stack.length - 1 && engine.diveOut(idx)}
                  style={{
                    cursor: idx < engine.stack.length - 1 ? "pointer" : "default",
                    color:
                      idx === engine.stack.length - 1
                        ? "var(--text-main)"
                        : "var(--text-highlight)",
                    fontWeight: idx === engine.stack.length - 1 ? "bold" : "normal",
                    textDecoration: idx < engine.stack.length - 1 ? "underline" : "none",
                  }}
                >
                  {ctx.title}
                </span>
              </React.Fragment>
            ))}
          </div>
        )}
      </div>

      {/* 3-Pane Layout */}
      <div className="replay-container">
        {/* Pane 1: Canvas */}
        <div ref={canvasContainerRef} className="replay-canvas-pane">
          <div className="replay-main-area">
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
            onClick={() => engine.setStep(engine.currentStep - 1)}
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
            onClick={() => engine.setStep(engine.currentStep + 1)}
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
            onChange={(e) => engine.setStep(parseInt(e.target.value, 10))}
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
