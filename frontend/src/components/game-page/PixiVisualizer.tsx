import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { useSelector } from "react-redux";

import type { Graph, Vertex, ShapeHint } from "../../state/gameSlice";
import { SettingsState, selectActivePalette } from "../../state/settingsSlice";

type RootState = {
  game: {
    activeGraph: Graph | null;
    bankedGraphs: Graph[];
    recentCutGraphs: Graph[];
  };
};

type PixiVisualizerProps = {
  width: number;
  height: number;
  splitView: boolean;
  onSelectGraph?: (index: number) => void;
  selectedGraphIndex?: number | null;
  onPendingCutSetChange: (cutSet: Vertex[]) => void;
  resetToken: number;
  bankedGraphs: Graph[];
  settings: SettingsState;
  isExecuting?: boolean;
  optimalRanks?: Map<string, ShapeHint>;
  onAutoSolve?: (graphIndex: number) => void;
  onIgnoreDuplicate?: (graphIndex: number) => void;
  hasCutsApplied?: boolean;
  overrideState?: { activeGraph: Graph | null; recentCutGraphs: Graph[] };
  readOnly?: boolean;
  onDeepDiveRequest?: (graphIndex: number) => void;
  overridePendingCutSet?: Vertex[];
  vaporizeActionType?: "vaporize" | "ignore" | "subgraph" | null;
};

const isSameVertex = (a: Vertex, b: Vertex) => a.x === b.x && a.y === b.y;

import { PixiEngine } from "./PixiEngine";

const EMPTY_OPTIMAL_RANKS = new Map();

function PixiVisualizer({
  width,
  height,
  splitView,
  onSelectGraph,
  selectedGraphIndex,
  onPendingCutSetChange,
  resetToken,
  bankedGraphs = [],
  settings,
  isExecuting = false,
  optimalRanks = EMPTY_OPTIMAL_RANKS,
  onAutoSolve,
  onIgnoreDuplicate,
  hasCutsApplied = false,
  overrideState,
  readOnly = false,
  onDeepDiveRequest,
  overridePendingCutSet,
  vaporizeActionType = null,
}: PixiVisualizerProps) {
  const reduxGameState = useSelector((state: RootState) => state.game);
  const { activeGraph, recentCutGraphs } = overrideState || reduxGameState;
  const containerRef = useRef<HTMLDivElement>(null);
  const [engine, setEngine] = useState<PixiEngine | null>(null);
  const [pendingCutSet, setPendingCutSet] = useState<Vertex[]>([]);
  const [isManualCamera, setIsManualCamera] = useState(false);
  const [resetTrigger, setResetTrigger] = useState(0);

  const displayGraphs = useMemo(() => {
    if (recentCutGraphs.length > 0) {
      const graphs = [activeGraph, ...recentCutGraphs];
      return graphs.filter((graph): graph is Graph => Boolean(graph));
    }
    return activeGraph ? [activeGraph] : [];
  }, [activeGraph, recentCutGraphs]);

  const isDraggingRef = useRef(false);
  const dragTargetStateRef = useRef(true);
  const lastClickedVertexRef = useRef<Vertex | null>(null);

  const pendingCutRafRef = useRef<number | null>(null);
  const pendingCutUpdatersRef = useRef<((prev: Vertex[]) => Vertex[])[]>([]);

  const setPendingCutThrottled = useCallback((updater: (prev: Vertex[]) => Vertex[]) => {
    pendingCutUpdatersRef.current.push(updater);
    if (pendingCutRafRef.current === null) {
      pendingCutRafRef.current = requestAnimationFrame(() => {
        pendingCutRafRef.current = null;
        const updaters = pendingCutUpdatersRef.current;
        pendingCutUpdatersRef.current = [];
        if (updaters.length > 0) {
          setPendingCutSet((prev) => {
            let state = prev;
            for (const u of updaters) {
              state = u(state);
            }
            return state;
          });
        }
      });
    }
  }, []);

  const onNodePointerDown = useCallback(
    (vertex: Vertex, graphIndex: number, shiftKey: boolean) => {
      if (displayGraphs.length > 1 || splitView) {
        onSelectGraph?.(graphIndex);
        return;
      }
      if (graphIndex !== 0) return;
      isDraggingRef.current = true;

      setPendingCutSet((prev) => {
        let newSet = [...prev];

        if (shiftKey && lastClickedVertexRef.current) {
          // Bresenham's line algorithm
          const x0 = lastClickedVertexRef.current.x;
          const y0 = lastClickedVertexRef.current.y;
          const x1 = vertex.x;
          const y1 = vertex.y;

          const dx = Math.abs(x1 - x0);
          const dy = Math.abs(y1 - y0);
          const sx = x0 < x1 ? 1 : -1;
          const sy = y0 < y1 ? 1 : -1;
          let err = dx - dy;

          let cx = x0;
          let cy = y0;

          const linePoints: Vertex[] = [];
          while (true) {
            linePoints.push({ x: cx, y: cy });
            if (cx === x1 && cy === y1) break;
            const e2 = 2 * err;
            if (e2 > -dy) {
              err -= dy;
              cx += sx;
            }
            if (e2 < dx) {
              err += dx;
              cy += sy;
            }
          }

          // Filter linePoints to those that exist in the active graph
          const activeVertices = displayGraphs[0]?.vertices || [];
          const validLinePoints = linePoints.filter((lp) =>
            activeVertices.some((av) => isSameVertex(av, lp)),
          );

          // Add all valid points to the selection
          for (const lp of validLinePoints) {
            if (!newSet.some((item) => isSameVertex(item, lp))) {
              newSet.push(lp);
            }
          }
          dragTargetStateRef.current = true; // Dragging from a line selection defaults to selecting
        } else {
          const isSelected = prev.some((item) => isSameVertex(item, vertex));
          dragTargetStateRef.current = !isSelected;
          if (isSelected) {
            newSet = prev.filter((item) => !isSameVertex(item, vertex));
          } else {
            newSet.push(vertex);
          }
        }

        lastClickedVertexRef.current = newSet.length > 0 ? newSet[newSet.length - 1] : null;

        return newSet;
      });
    },
    [displayGraphs, splitView, onSelectGraph],
  );

  const onNodePointerEnter = useCallback(
    (vertex: Vertex, graphIndex: number) => {
      if (graphIndex !== 0 || !isDraggingRef.current) return;
      const forceSelect = dragTargetStateRef.current;
      setPendingCutThrottled((prev) => {
        const isSelected = prev.some((item) => isSameVertex(item, vertex));
        let newSet = [...prev];
        if (isSelected && !forceSelect) {
          newSet = prev.filter((item) => !isSameVertex(item, vertex));
        } else if (!isSelected && forceSelect) {
          newSet.push(vertex);
        }

        lastClickedVertexRef.current = newSet.length > 0 ? newSet[newSet.length - 1] : null;

        return newSet;
      });
    },
    [setPendingCutThrottled],
  );

  const onPointerUp = useCallback(() => {
    isDraggingRef.current = false;
  }, []);

  // Init owns only the Pixi instance. The synchronization effect below uses
  // the latest committed props once asynchronous initialization completes.
  useEffect(() => {
    if (!containerRef.current) return;
    let active = true;
    const instance = new PixiEngine(containerRef.current);
    instance.onCameraManualOverride = (manual) => {
      if (active) setIsManualCamera(manual);
    };
    instance
      .init(1, 1)
      .then(() => {
        if (active) setEngine(instance);
      })
      .catch((error) => {
        if (active) console.error("Could not initialize the board:", error);
        instance.destroy();
      });
    return () => {
      active = false;
      instance.destroy();
    };
  }, []);

  // Callback identities may change without anything visible changing.
  useLayoutEffect(() => {
    if (!engine) return;
    engine.onNodePointerDown = onNodePointerDown;
    engine.onNodePointerEnter = onNodePointerEnter;
    engine.onPointerUp = onPointerUp;
    engine.onGraphClick = onSelectGraph;
    engine.onAutoSolve = onAutoSolve;
    engine.onIgnoreDuplicate = onIgnoreDuplicate;
    engine.onDeepDiveRequest = onDeepDiveRequest;
  }, [
    engine,
    onNodePointerDown,
    onNodePointerEnter,
    onPointerUp,
    onSelectGraph,
    onAutoSolve,
    onIgnoreDuplicate,
    onDeepDiveRequest,
  ]);

  const cancelQueuedSelection = useCallback(() => {
    if (pendingCutRafRef.current !== null) cancelAnimationFrame(pendingCutRafRef.current);
    pendingCutRafRef.current = null;
    pendingCutUpdatersRef.current = [];
    isDraggingRef.current = false;
    lastClickedVertexRef.current = null;
  }, []);

  // Coordinates selected on one active piece cannot belong to another piece.
  useLayoutEffect(() => {
    cancelQueuedSelection();
    engine?.cancelGesture();
    setPendingCutSet([]);
  }, [activeGraph, resetToken, splitView, isExecuting, engine, cancelQueuedSelection]);

  useEffect(() => cancelQueuedSelection, [cancelQueuedSelection]);

  const prevDisplayGraphsRef = useRef<Graph[]>(displayGraphs);
  useLayoutEffect(() => {
    const previous = prevDisplayGraphsRef.current;
    if (displayGraphs.length === 1 && (previous.length !== 1 || previous[0] !== displayGraphs[0])) {
      if (engine && isManualCamera) {
        engine.resetCamera();
      }
    }
    prevDisplayGraphsRef.current = displayGraphs;
  }, [displayGraphs, isManualCamera, engine]);

  useLayoutEffect(() => {
    engine?.resize(width, height);
  }, [engine, width, height]);

  const palette = selectActivePalette({ settings });
  const { mode, showGridIndices, showCoordinateSystem, showGridLines } = settings;
  const displayedCutSet = overridePendingCutSet ?? pendingCutSet;

  // Redux and the replay compiler provide immutable graph arrays. Compare
  // their references, not lossy proxies such as vertex or hint counts.
  useLayoutEffect(() => {
    engine?.syncState({
      graphs: displayGraphs,
      pendingCutSet: displayedCutSet,
      splitView,
      selectedGraphIndex: selectedGraphIndex ?? null,
      width,
      height,
      bankedGraphs,
      palette,
      optimalRanks,
      isExecuting,
      hasCutsApplied,
      readOnly,
      vaporizeActionType,
      mode,
      showGridIndices,
      showCoordinateSystem,
      showGridLines,
    });
  }, [
    engine,
    displayGraphs,
    displayedCutSet,
    splitView,
    selectedGraphIndex,
    width,
    height,
    bankedGraphs,
    palette,
    optimalRanks,
    isExecuting,
    hasCutsApplied,
    readOnly,
    vaporizeActionType,
    mode,
    showGridIndices,
    showCoordinateSystem,
    showGridLines,
    resetTrigger,
  ]);

  useEffect(() => {
    onPendingCutSetChange(pendingCutSet);
  }, [onPendingCutSetChange, pendingCutSet]);

  return (
    <div style={{ position: "relative", width, height }}>
      <div
        ref={containerRef}
        style={{
          width: "100%",
          height: "100%",
          background: "transparent",
          overflow: "hidden",
          touchAction: "none",
        }}
      />
      {isManualCamera && (
        <button
          onClick={() => {
            if (engine) {
              engine.resetCamera();
              setResetTrigger((previous) => previous + 1);
            }
          }}
          style={{
            position: "absolute",
            top: 16,
            right: 16,
            padding: "6px 12px",
            background: "var(--bg-card)",
            color: "var(--text-main)",
            border: "1px solid var(--border)",
            borderRadius: "4px",
            cursor: "pointer",
            fontSize: "12px",
            zIndex: 10,
            boxShadow: "0 2px 4px rgba(0,0,0,0.2)",
          }}
        >
          Reset View
        </button>
      )}
    </div>
  );
}

export default PixiVisualizer;
