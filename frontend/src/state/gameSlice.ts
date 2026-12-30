import { createSlice, PayloadAction } from "@reduxjs/toolkit";
import { isGridSide } from "../utils/gridBoundLookup";
import { buildGridGraph } from "../utils/graphUtils";

export interface Vertex {
  x: number;
  y: number;
}

export interface Edge {
  from: Vertex;
  to: Vertex;
}

export interface Graph {
  vertices: Vertex[];
  edges: Edge[];
  baseRank: number;
}

/**
 * Build a local fingerprint for a graph based on its vertex coordinates.
 *
 * ⚠️  This is NOT a canonical hash — it is position-dependent and does NOT
 * account for rotation or reflection.  It is only used as a **local Map key**
 * within a single React render to correlate graphs with their checkShapes
 * results.  Never compare this value against the backend's canonical hash.
 */
const _fingerprintCache = new WeakMap<readonly Vertex[], string>();

export const getLocalGraphFingerprint = (graph: Graph) => {
  const cached = _fingerprintCache.get(graph.vertices);
  if (cached !== undefined) return cached;

  const sorted = [...graph.vertices].sort((a, b) => (a.x === b.x ? a.y - b.y : a.x - b.x));
  const fp = sorted.map((v) => `${v.x},${v.y}`).join("|");
  _fingerprintCache.set(graph.vertices, fp);
  return fp;
};

export type ImageCells = [number, number][];
export type SavedCuts = { t: "c"; v: ImageCells }[];
// A hash can identify a duplicate without offering a reusable score.
export type ShapeHint =
  | { hash: string; proof?: never; is_optimal: false }
  | {
      hash: string;
      proof: SavedCuts;
      best_rank: number;
      is_optimal: boolean;
      discovered_by?: string | null;
    };

// Historical replays may lack the evidence required for a new submission.
export type CutHistoryAction =
  | { type: "cut"; vertices: Vertex[] }
  | { type: "vaporize"; vertices: Vertex[]; optimal_rank: number; proof?: SavedCuts }
  | { type: "ignore"; vertices: Vertex[]; image?: ImageCells }
  | { type: "subgraph"; vertices: Vertex[]; image?: ImageCells };

export interface GameHistoryEntry {
  activeGraph: Graph | null;
  bankedGraphs: Graph[];
  recentCutGraphs: Graph[];
  maxRank: number;
  gridSize: { m: number; n: number };
  cutsApplied: CutHistoryAction[];
}

export type Fork = { parent_id: number; prefix_steps: number };
export interface GameState {
  victoryDismissed?: boolean;
  fork?: Fork;
  activeGraph: Graph | null;
  bankedGraphs: Graph[];
  recentCutGraphs: Graph[];
  history: GameHistoryEntry[];
  futureHistory: GameHistoryEntry[];
  maxRank: number;
  gridSize: { m: number; n: number };
  cutsApplied: CutHistoryAction[];
}

/**
 * Maximum number of undo history entries to retain.
 * Oldest entries are dropped when this limit is exceeded.
 */
const MAX_HISTORY_LENGTH = 30;

/**
 * Shallow-clone a graph.  Vertex and Edge objects are immutable value
 * objects (never mutated after creation), so we only need to copy the
 * arrays themselves, not each element.
 */
const cloneGraph = (graph: Graph | null): Graph | null => {
  if (!graph) {
    return null;
  }

  return {
    vertices: [...graph.vertices],
    edges: [...graph.edges],
    baseRank: graph.baseRank,
  };
};

const snapshotState = (state: GameState): GameHistoryEntry => ({
  activeGraph: cloneGraph(state.activeGraph),
  bankedGraphs: state.bankedGraphs.map((graph) => cloneGraph(graph) as Graph),
  recentCutGraphs: state.recentCutGraphs.map((graph) => cloneGraph(graph) as Graph),
  maxRank: state.maxRank,
  gridSize: { ...state.gridSize },
  cutsApplied: [...state.cutsApplied],
});

/** Push a snapshot onto history, capping at MAX_HISTORY_LENGTH. */
const pushHistory = (state: GameState) => {
  state.history.push(snapshotState(state));
  if (state.history.length > MAX_HISTORY_LENGTH) {
    state.history.splice(0, state.history.length - MAX_HISTORY_LENGTH);
  }
  state.futureHistory = [];
};

/** Shared helper to pull the next available graph into the active slot. */
const pullNextGraph = (state: GameState) => {
  if (!state.activeGraph) {
    if (state.recentCutGraphs.length > 0) {
      state.activeGraph = state.recentCutGraphs.shift() || null;
    } else if (state.bankedGraphs.length > 0) {
      state.activeGraph = state.bankedGraphs.pop() || null;
    }
  }
};

export type PieceTarget =
  | { location: "active"; index?: never }
  | { location: "banked" | "recent"; index: number };
export type SolveTarget = PieceTarget & { optimalRank: number; proof: SavedCuts };
export type CopyTarget = PieceTarget & { image: ImageCells };

function graphAt(state: GameState, target: PieceTarget): Graph | null {
  if (target.location === "active") return target.index === undefined ? state.activeGraph : null;
  if (!Number.isInteger(target.index) || target.index < 0) return null;
  if (target.location === "recent") return state.recentCutGraphs[target.index] ?? null;
  if (target.location === "banked") return state.bankedGraphs[target.index] ?? null;
  return null;
}

/** Resolve the complete batch against the original board, before any mutation. */
function resolveTargets<T extends PieceTarget>(state: GameState, targets: T[]) {
  if (!targets.length) return null;
  const seen = new Set<Graph>();
  const resolved: { target: T; graph: Graph }[] = [];
  for (const target of targets) {
    const graph = graphAt(state, target);
    if (!graph || seen.has(graph)) return null;
    seen.add(graph);
    resolved.push({ target, graph });
  }
  return resolved;
}

function removeGraphs(state: GameState, graphs: Graph[]) {
  const removed = new Set(graphs);
  if (state.activeGraph && removed.has(state.activeGraph)) state.activeGraph = null;
  state.recentCutGraphs = state.recentCutGraphs.filter((graph) => !removed.has(graph));
  state.bankedGraphs = state.bankedGraphs.filter((graph) => !removed.has(graph));
  pullNextGraph(state);
}

const initialState: GameState = {
  activeGraph: buildGridGraph(5, 5),
  bankedGraphs: [],
  recentCutGraphs: [],
  history: [],
  futureHistory: [],
  maxRank: 0,
  gridSize: { m: 5, n: 5 },
  cutsApplied: [],
};

const gameSlice = createSlice({
  name: "game",
  initialState,
  reducers: {
    /**
     * Reset all game state for a new m×n grid.
     * Creates a fresh grid graph, clears history, banked graphs, and cuts.
     */
    initializeGame(state, action: PayloadAction<{ m: number; n: number }>) {
      const { m, n } = action.payload;
      if (!isGridSide(m) || !isGridSide(n)) return;
      state.activeGraph = buildGridGraph(m, n);
      state.bankedGraphs = [];
      state.recentCutGraphs = [];
      state.history = [];
      state.futureHistory = [];
      state.maxRank = m === 1 && n === 1 ? 1 : 0;
      state.gridSize = { m, n };
      state.cutsApplied = [];
      delete state.fork;
      delete state.victoryDismissed;
    },
    // A board completed without a move (1×1) has no previous state to undo.
    dismissVictory(state) {
      state.victoryDismissed = true;
    },
    /**
     * Apply a cut result from the backend to the active graph.
     *
     * - Snapshots current state for undo.
     * - Records the cut in `cutsApplied`.
     * - Computes `baseRank` for all resulting subgraphs:
     *   `newBaseRank = activeGraph.baseRank + cutSize`.
     * - First subgraph becomes the new `activeGraph`; rest go to `recentCutGraphs`.
     *
     * Invariant: after this reducer, `recentCutGraphs` may be non-empty,
     * requiring split-view selection before the next cut.
     */
    applyCutResult(state, action: PayloadAction<{ subgraphs: Graph[]; cutSet: Vertex[] }>) {
      const { subgraphs, cutSet } = action.payload;
      if (!subgraphs.length) return;
      if (!state.activeGraph) {
        return;
      }
      if (state.recentCutGraphs.length > 0) {
        console.warn("Cut rejected: Must confirm graph selection first.");
        return;
      }

      pushHistory(state);

      state.cutsApplied.push({ type: "cut", vertices: cutSet });

      const subgraphsVertexCount = subgraphs.reduce((sum, g) => sum + g.vertices.length, 0);
      const cutSize = state.activeGraph.vertices.length - subgraphsVertexCount;
      const newBaseRank = state.activeGraph.baseRank + cutSize;

      const rankedSubgraphs = subgraphs.map((g) => ({ ...g, baseRank: newBaseRank }));

      state.activeGraph = rankedSubgraphs[0];
      state.recentCutGraphs = rankedSubgraphs.slice(1);
    },
    /**
     * Confirm which subgraph the player wants to continue cutting.
     *
     * Called from split-view. The selected graph becomes `activeGraph`;
     * all others are pushed to `bankedGraphs`. Clears `recentCutGraphs`.
     */
    confirmGraphSelection(state, action: PayloadAction<number>) {
      const index = action.payload;
      const allOptions = state.activeGraph
        ? [state.activeGraph, ...state.recentCutGraphs]
        : [...state.recentCutGraphs];

      if (
        !state.recentCutGraphs.length ||
        !Number.isInteger(index) ||
        index < 0 ||
        index >= allOptions.length
      )
        return;

      state.activeGraph = allOptions[index];
      state.bankedGraphs.push(...allOptions.filter((_, i) => i !== index));
      state.recentCutGraphs = [];
    },
    /** Swap only with a banked piece after split-view selection is settled. */
    switchActiveGraph(state, action: PayloadAction<number>) {
      const index = action.payload;
      if (
        state.recentCutGraphs.length ||
        !Number.isInteger(index) ||
        index < 0 ||
        index >= state.bankedGraphs.length
      )
        return;

      const target = state.bankedGraphs[index];
      if (state.activeGraph) {
        state.bankedGraphs[index] = state.activeGraph;
      } else {
        state.bankedGraphs.splice(index, 1);
      }
      state.activeGraph = target;
    },
    /**
     * Undo the most recent action (cut or vaporize).
     *
     * Pops the last `GameHistoryEntry` from `history`, saves the current
     * state to `futureHistory` (for redo), and restores all fields.
     */
    undoCut(state) {
      if (state.history.length === 0) return;
      const previous = state.history.pop();
      if (!previous) return;

      // Save current state to futureHistory
      state.futureHistory.push(snapshotState(state));

      state.activeGraph = previous.activeGraph;
      state.bankedGraphs = previous.bankedGraphs;
      state.recentCutGraphs = previous.recentCutGraphs;
      state.maxRank = previous.maxRank;
      state.gridSize = previous.gridSize;
      state.cutsApplied = previous.cutsApplied;
    },
    /**
     * Redo a previously undone action.
     *
     * Pops from `futureHistory`, saves current to `history`, restores fields.
     */
    redoCut(state) {
      if (state.futureHistory.length === 0) return;
      const nextState = state.futureHistory.pop()!;
      state.history.push({
        activeGraph: state.activeGraph,
        bankedGraphs: [...state.bankedGraphs],
        recentCutGraphs: [...state.recentCutGraphs],
        maxRank: state.maxRank,
        cutsApplied: [...state.cutsApplied],
        gridSize: { ...state.gridSize },
      });
      state.activeGraph = nextState.activeGraph;
      state.bankedGraphs = nextState.bankedGraphs;
      state.recentCutGraphs = nextState.recentCutGraphs;
      state.maxRank = nextState.maxRank;
      state.gridSize = nextState.gridSize;
      state.cutsApplied = nextState.cutsApplied;
    },
    /**
     * Remove all 1×1 (trivially solved) subgraphs from the board.
     *
     * For each 1×1 graph found, `maxRank` is updated to
     * `max(maxRank, graph.baseRank + 1)` since a single vertex has rank 1.
     * Does NOT pull a replacement from the bank — call `pullFromBankIfNeeded`
     * separately after animations finish.
     */
    removeSolvedSubgraphs(state) {
      const isOneByOne = (graph: Graph | null) => {
        return graph !== null && graph.vertices.length === 1;
      };

      const processSolved = (graph: Graph) => {
        if (isOneByOne(graph)) {
          const finalRank = graph.baseRank + 1;
          state.maxRank = Math.max(state.maxRank, finalRank);
        }
      };

      if (state.activeGraph) processSolved(state.activeGraph);
      state.recentCutGraphs.forEach(processSolved);
      state.bankedGraphs.forEach(processSolved);

      state.recentCutGraphs = state.recentCutGraphs.filter((g) => !isOneByOne(g));
      state.bankedGraphs = state.bankedGraphs.filter((g) => !isOneByOne(g));

      if (isOneByOne(state.activeGraph)) {
        state.activeGraph = null;
      }
    },
    /**
     * If `activeGraph` is null, pull the next graph to work on.
     *
     * Priority: `recentCutGraphs` (shift) → `bankedGraphs` (pop).
     * Called after `removeSolvedSubgraphs` or `autoSolveMultipleGraphs`.
     */
    pullFromBankIfNeeded(state) {
      pullNextGraph(state);
    },
    /** Vaporize a complete batch as one undoable action. */
    autoSolveMultipleGraphs(state, action: PayloadAction<{ targets: SolveTarget[] }>) {
      const resolved = resolveTargets(state, action.payload.targets);
      if (
        !resolved ||
        resolved.some(
          ({ graph, target }) =>
            !Number.isInteger(target.optimalRank) ||
            target.optimalRank < 1 ||
            target.optimalRank > graph.vertices.length ||
            !Array.isArray(target.proof) ||
            (graph.vertices.length > 1 && target.proof.length === 0),
        )
      )
        return;

      pushHistory(state);
      for (const { graph, target } of resolved) {
        state.maxRank = Math.max(state.maxRank, graph.baseRank + target.optimalRank);
        state.cutsApplied.push({
          type: "vaporize",
          vertices: [...graph.vertices],
          optimal_rank: target.optimalRank,
          proof: target.proof,
        });
      }
      removeGraphs(
        state,
        resolved.map(({ graph }) => graph),
      );
    },
    ignoreMultipleGraphs(
      state,
      action: PayloadAction<{ targets: CopyTarget[]; actionType?: "ignore" | "subgraph" }>,
    ) {
      const { targets, actionType = "ignore" } = action.payload;
      const resolved = resolveTargets(state, targets);
      if (
        !resolved ||
        resolved.some(
          ({ graph, target }) =>
            !Array.isArray(target.image) || target.image.length !== graph.vertices.length,
        )
      )
        return;

      pushHistory(state);
      // Record subsets smallest first. Their larger representatives are still
      // live when the verifier sees each step.
      for (const { graph, target } of resolved.sort(
        (a, b) => a.graph.vertices.length - b.graph.vertices.length,
      )) {
        state.cutsApplied.push({
          type: actionType,
          vertices: [...graph.vertices],
          image: target.image,
        });
      }
      removeGraphs(
        state,
        resolved.map(({ graph }) => graph),
      );
    },
    /**
     * Completely overwrite the game state. Used for forking a replay.
     */
    forkGame(_state, action: PayloadAction<GameState>) {
      return action.payload;
    },
  },
});

export const {
  initializeGame,
  dismissVictory,
  applyCutResult,
  switchActiveGraph,
  confirmGraphSelection,
  undoCut,
  redoCut,
  removeSolvedSubgraphs,
  pullFromBankIfNeeded,
  autoSolveMultipleGraphs,
  ignoreMultipleGraphs,
  forkGame,
} = gameSlice.actions;

const isSolvedGraph = (graph: Graph | null): boolean => {
  if (!graph) {
    return true;
  }
  return graph.vertices.length <= 1;
};

export const selectIsGameWon = (state: GameState): boolean => {
  if (state.history.length === 0) {
    return state.gridSize?.m === 1 && state.gridSize.n === 1;
  }

  const allGraphs = [
    ...(state.activeGraph ? [state.activeGraph] : []),
    ...state.bankedGraphs,
    ...state.recentCutGraphs,
  ];

  if (allGraphs.length === 0) {
    return true;
  }

  return allGraphs.every(isSolvedGraph);
};

export default gameSlice.reducer;
