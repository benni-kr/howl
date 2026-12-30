import React, { useCallback, useEffect, useState, useMemo } from "react";
import "./GamePage.css";
import { useDispatch, useSelector } from "react-redux";
import { store, type AppDispatch, type RootState } from "../state/store";
import { submitCompletedRun, completedRunKey } from "../state/submissionSlice";
import { useSession } from "../api/session";

import PixiVisualizer from "../components/game-page/PixiVisualizer";
import VictoryModal from "../components/game-page/VictoryModal";
import { fetchTopScore } from "../api/api";

import { planShortcuts } from "../utils/shortcutPlan";
import { useShapeHints } from "../hooks/useShapeHints";
import { useCutExecution } from "../hooks/useCutExecution";
import { RankPanel } from "../components/game-page/RankPanel";
import { BatchActionBar } from "../components/game-page/BatchActionBar";
import {
  selectIsGameWon,
  dismissVictory,
  confirmGraphSelection,
  switchActiveGraph,
  undoCut,
  redoCut,
  autoSolveMultipleGraphs,
  ignoreMultipleGraphs,
} from "../state/gameSlice";
import { useStageSize } from "../hooks/useStageSize";

import type { Vertex, Graph, GameState } from "../state/gameSlice";
import { selectActivePalette } from "../state/settingsSlice";
import NewGameModal from "../components/game-page/NewGameModal";

import { GameSidebar } from "../components/game-page/GameSidebar";
import { OnboardingTooltip } from "../components/ui/OnboardingTooltip";

const EMPTY_CUT: Vertex[] = [];

const GamePage: React.FC = () => {
  const dispatch = useDispatch<AppDispatch>();
  const board = useSelector((state: RootState) => state.game);
  const {
    activeGraph,
    bankedGraphs,
    recentCutGraphs,
    maxRank,
    history,
    futureHistory,
    gridSize,
    cutsApplied,
    victoryDismissed,
  } = board;
  const settings = useSelector((state: RootState) => state.settings);
  const activePalette = selectActivePalette({ settings });
  const isGameWon = useSelector((state: RootState) => selectIsGameWon(state.game));

  const currentRank = isGameWon ? maxRank : (activeGraph?.baseRank ?? maxRank);
  const rankColor = settings.mode === "light" ? activePalette.tileB : activePalette.highlight;
  const rankColorHex = "#" + rankColor.toString(16).padStart(6, "0");

  const { width, height, containerRef } = useStageSize();

  const [pendingCut, setPendingCut] = useState<{ graph: Graph | null; cells: Vertex[] } | null>(
    null,
  );
  const pendingCutSet = pendingCut?.graph === activeGraph ? pendingCut.cells : EMPTY_CUT;
  const setPendingCutSet = useCallback(
    (cells: Vertex[]) => setPendingCut({ graph: activeGraph, cells }),
    [activeGraph],
  );
  const [resetTokenRaw, setResetTokenRaw] = useState(0);

  const setResetToken = useCallback((value: React.SetStateAction<number>) => {
    setPendingCut(null);
    setResetTokenRaw(value);
  }, []);

  const { current: attempt, recordRevision } = useSelector((state: RootState) => state.submission);
  const session = useSession();
  const optimalRanks = useShapeHints(
    activeGraph,
    recentCutGraphs,
    bankedGraphs,
    gridSize,
    recordRevision,
  );

  const { isExecuting, errorMessage, handleCut: execCut } = useCutExecution();
  const splitView = recentCutGraphs.length > 0 && !isExecuting;
  // A selected index belongs to the exact board on which it was chosen.
  // Undo, redo, restart or a shortcut cannot inherit it from another split.
  const [selection, setSelection] = useState<{ board: GameState; index: number } | null>(null);
  const selectedGraphIndex = splitView && selection?.board === board ? selection.index : null;
  const [isNewGameModalOpen, setIsNewGameModalOpen] = useState(false);

  const [record, setRecord] = useState<{
    m: number;
    n: number;
    score: { rank: number; solver_name: string } | null;
  } | null>(null);
  const topScore = record?.m === gridSize.m && record.n === gridSize.n ? record.score : null;

  const shortcutPlan = useMemo(() => planShortcuts(board, optimalRanks), [board, optimalRanks]);
  const hasWand = !isExecuting && shortcutPlan.solvableTargets.some((target) => !target.isOptimal);
  const hasAbacus = !isExecuting && shortcutPlan.solvableTargets.some((target) => target.isOptimal);
  const hasSubgraphs = !isExecuting && shortcutPlan.subgraphTargets.length > 0;

  useEffect(() => {
    let current = true;
    fetchTopScore(gridSize.m, gridSize.n).then((data) => {
      if (current)
        setRecord({
          m: gridSize.m,
          n: gridSize.n,
          score: data ? { rank: data.rank, solver_name: data.solver_name } : null,
        });
    });
    return () => {
      current = false;
    };
  }, [gridSize, recordRevision, session]);

  const runKey = useMemo(() => completedRunKey(board), [board]);
  const submission = attempt && attempt.key === runKey ? attempt : null;
  const completed = !!runKey && !victoryDismissed && !isExecuting;
  useEffect(() => {
    if (completed && session && !submission) void dispatch(submitCompletedRun(board));
  }, [completed, session, submission, dispatch, board]);

  const [visibleVictory, setVisibleVictory] = useState<GameState | null>(null);
  useEffect(() => {
    if (completed && !isNewGameModalOpen) {
      const timer = setTimeout(() => setVisibleVictory(board), 300);
      return () => clearTimeout(timer);
    }
  }, [completed, isNewGameModalOpen, board]);

  const handleCut = () => {
    if (store.getState().game !== board || splitView || isExecuting) return;
    execCut(activeGraph, pendingCutSet, setPendingCutSet, setResetToken);
  };

  const handleSelectGraph = useCallback(
    (index: number) => {
      if (
        splitView &&
        store.getState().game === board &&
        Number.isInteger(index) &&
        index >= 0 &&
        index <= recentCutGraphs.length
      ) {
        setSelection({ board, index });
      }
    },
    [board, splitView, recentCutGraphs.length],
  );

  // A UI action planned against a superseded board must not touch the new one.
  const applyBoardAction = useCallback(
    (
      action: ReturnType<
        | typeof confirmGraphSelection
        | typeof switchActiveGraph
        | typeof undoCut
        | typeof redoCut
        | typeof autoSolveMultipleGraphs
        | typeof ignoreMultipleGraphs
      >,
    ) => {
      if (isExecuting || store.getState().game !== board) return;
      dispatch(action);
      setResetToken((value) => value + 1);
    },
    [board, dispatch, isExecuting, setResetToken],
  );

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (
        event.defaultPrevented ||
        event.isComposing ||
        event.repeat ||
        (!event.ctrlKey && !event.metaKey) ||
        event.altKey ||
        isExecuting ||
        isNewGameModalOpen ||
        (visibleVictory === board && completed) ||
        store.getState().game !== board ||
        document.querySelector(".modal-overlay, .victory-overlay") ||
        (event.target instanceof HTMLElement &&
          (event.target.isContentEditable || event.target.closest("input, textarea, select")))
      )
        return;

      const key = event.key.toLowerCase();
      if (key === "z" && !event.shiftKey && history.length > 0) {
        event.preventDefault();
        applyBoardAction(undoCut());
      } else if (
        ((key === "y" && !event.shiftKey) || (key === "z" && event.shiftKey)) &&
        futureHistory.length > 0
      ) {
        event.preventDefault();
        applyBoardAction(redoCut());
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    applyBoardAction,
    board,
    completed,
    futureHistory.length,
    history.length,
    isExecuting,
    isNewGameModalOpen,
    visibleVictory,
  ]);

  const handleConfirmSelection = () => {
    if (selectedGraphIndex !== null) applyBoardAction(confirmGraphSelection(selectedGraphIndex));
  };

  return (
    <>
      <GameSidebar
        setIsNewGameModalOpen={setIsNewGameModalOpen}
        topScore={topScore}
        isExecuting={isExecuting}
        splitView={splitView}
        onSwitchGraph={(index) => applyBoardAction(switchActiveGraph(index))}
      />

      <main className="main-stage">
        {/* Onboarding Tooltips */}
        {splitView && (
          <OnboardingTooltip
            tutorialKey="hasSeenCanvasSelect"
            position="fixed-canvas"
            content="✂️ Tip: You've split the board! Click on a piece to select which one you want to continue working on, then click 'Select'."
          />
        )}
        {bankedGraphs.length > 0 && (
          <OnboardingTooltip
            tutorialKey="hasSeenBankedGraph"
            position="canvas-left"
            content="🏦 Tip: You have a shape in the bank! You can click on it to swap it with your active board."
          />
        )}
        {hasWand && (
          <OnboardingTooltip
            tutorialKey="hasSeenVaporize"
            position="fixed-canvas"
            content="🪄 Tip: The Magic Wand means the community has found a good score for this shape. Click the wand on the board to vaporize the shape and inherit that score!"
          />
        )}
        {hasAbacus && (
          <OnboardingTooltip
            tutorialKey="hasSeenAbacus"
            position="fixed-canvas"
            content="🧮 Tip: The Abacus means the score is mathematically perfect. Click it to securely vaporize the shape!"
          />
        )}
        {hasSubgraphs && (
          <OnboardingTooltip
            tutorialKey="hasSeenSubgraph"
            position="fixed-canvas"
            content="⊇ Tip: If a shape fits entirely inside another, you only need to solve the larger one. Click 'Delete Subgraphs' to trim it!"
          />
        )}
        {pendingCutSet.length > 0 && !splitView && (
          <OnboardingTooltip
            tutorialKey="hasSeenShiftClick"
            position="fixed-canvas"
            content="📏 Tip: Hold Shift and click another tile to automatically select a straight line between them!"
          />
        )}
        <OnboardingTooltip
          tutorialKey="hasSeenZoomPan"
          position="fixed-canvas"
          content={
            <>
              🔎 Tip: Use your scroll wheel to zoom into the board. Hold <kbd>⌘ Cmd</kbd> (or{" "}
              <kbd>Ctrl</kbd>) and drag to pan the camera.
            </>
          }
        />

        <RankPanel
          gridSize={gridSize}
          currentRank={currentRank}
          maxRank={maxRank}
          rankColorHex={rankColorHex}
        />

        {/* Floating single-piece auto-solve button was removed in favor of Magic Wands inside Pixi */}

        <div ref={containerRef} className="stage-shell">
          {width > 0 && height > 0 && (
            <PixiVisualizer
              width={width}
              height={height}
              splitView={splitView}
              selectedGraphIndex={selectedGraphIndex}
              onSelectGraph={handleSelectGraph}
              onPendingCutSetChange={setPendingCutSet}
              resetToken={resetTokenRaw}
              bankedGraphs={bankedGraphs}
              settings={settings}
              isExecuting={isExecuting}
              optimalRanks={optimalRanks}
              onAutoSolve={(graphIndex) => {
                const target = shortcutPlan.solvableTargets.find((candidate) =>
                  graphIndex === 0
                    ? candidate.location === "active"
                    : candidate.location === "recent" && candidate.index === graphIndex - 1,
                );
                if (target) applyBoardAction(autoSolveMultipleGraphs({ targets: [target] }));
              }}
              hasCutsApplied={cutsApplied.length > 0}
            />
          )}
          <BatchActionBar
            plan={shortcutPlan}
            isExecuting={isExecuting}
            rankColorHex={rankColorHex}
            onDeleteDuplicates={() =>
              applyBoardAction(
                ignoreMultipleGraphs({
                  targets: shortcutPlan.duplicateTargets,
                }),
              )
            }
            onDeleteSubgraphs={() =>
              applyBoardAction(
                ignoreMultipleGraphs({
                  targets: shortcutPlan.subgraphTargets,
                  actionType: "subgraph",
                }),
              )
            }
            onAutoSolve={() =>
              applyBoardAction(
                autoSolveMultipleGraphs({
                  targets: shortcutPlan.solvableTargets,
                }),
              )
            }
          />
        </div>

        {errorMessage && <div className="error-toast">{errorMessage}</div>}

        <div className="action-bar">
          <button
            className="btn secondary"
            disabled={history.length === 0 || isExecuting}
            onClick={() => applyBoardAction(undoCut())}
            title="Undo (Ctrl/⌘+Z)"
          >
            Undo
          </button>

          {!splitView ? (
            <button
              className="btn secondary large"
              disabled={
                pendingCutSet.length === 0 ||
                (activeGraph && pendingCutSet.length === activeGraph.vertices.length) ||
                isExecuting
              }
              onClick={handleCut}
              style={{
                display: "flex",
                alignItems: "center",
                gap: "8px",
                opacity: pendingCutSet.length > 0 ? 1 : 0.5,
                minWidth: "120px",
                justifyContent: "center",
              }}
            >
              Cut
            </button>
          ) : (
            <button
              className="btn secondary large"
              disabled={selectedGraphIndex === null || isExecuting}
              onClick={handleConfirmSelection}
            >
              Select
            </button>
          )}

          <button
            className="btn secondary"
            disabled={futureHistory.length === 0 || isExecuting}
            onClick={() => applyBoardAction(redoCut())}
            title="Redo (Ctrl/⌘+Shift+Z or Ctrl+Y)"
          >
            Redo
          </button>
        </div>
      </main>

      <NewGameModal
        isOpen={isNewGameModalOpen}
        onClose={(started) => {
          setIsNewGameModalOpen(false);
          if (started) {
            setVisibleVictory(null);
            setResetToken((v) => v + 1); // Reset active selections
          }
        }}
      />

      {/* The request is independent of the dialog and its animation. */}
      {visibleVictory === board && completed && (
        <div hidden={isNewGameModalOpen}>
          <VictoryModal
            rank={maxRank}
            gridSize={gridSize}
            topScore={topScore}
            palette={activePalette}
            submission={submission}
            currentActor={session?.actor}
            onRetry={() => {
              if (session) void dispatch(submitCompletedRun(board, session.actor.id));
            }}
            onPlayAgain={() => setIsNewGameModalOpen(true)}
            onReviewBoard={() => {
              setVisibleVictory(null);
              dispatch(history.length ? undoCut() : dismissVictory());
              setResetToken((v) => v + 1);
            }}
          />
        </div>
      )}
    </>
  );
};

export default GamePage;
