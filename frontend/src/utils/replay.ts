import type { Graph, CutHistoryAction, GameState } from "../state/gameSlice";
import { buildGridGraph, executeCutLocal } from "./graphUtils";

export type EliminationNode = {
  id: string;
  graph: Graph;
  action?: CutHistoryAction;
  children: EliminationNode[];
};

type TimelineNode = {
  graph: Graph;
  step?: number;
  children: number[];
};

/**
 * Compile the server-verified log once. Each piece is created once and consumed
 * at most once. Seeking renders a prefix without rerunning cuts, mutating an
 * earlier frame or copying the graph geometry into periodic snapshots.
 */
export function compileReplay({
  m,
  n,
  sequence,
  initialGraph,
}: {
  m: number;
  n: number;
  sequence: CutHistoryAction[];
  initialGraph?: Graph;
}) {
  const root = initialGraph ? { ...initialGraph, baseRank: 0 } : buildGridGraph(m, n);
  const nodes: TimelineNode[] = [];
  const live = new Map<number, number>();
  const register = (graph: Graph) => {
    const index = nodes.push({ graph, children: [] }) - 1;
    if (graph.vertices.length > 1) {
      for (const { x, y } of graph.vertices) live.set(x * n + y, index);
    }
    return index;
  };
  register(root);
  for (const [step, action] of sequence.entries()) {
    if (
      action.vertices.some(
        ({ x, y }) =>
          !Number.isInteger(x) || !Number.isInteger(y) || x < 0 || x >= m || y < 0 || y >= n,
      )
    )
      throw new Error(`Invalid coordinates at step ${step + 1}`);
    const first = action.vertices[0];
    const index = first && live.get(first.x * n + first.y);
    if (index === undefined) throw new Error(`Missing live piece at step ${step + 1}`);
    const node = nodes[index];
    const { graph } = node;
    if (action.type !== "cut") {
      // The decoder checks evidence shape; a shortcut must still identify the
      // precise displayed piece, rather than removing any piece containing its first cell.
      const cells = new Set(action.vertices.map(({ x, y }) => x * n + y));
      if (
        cells.size !== action.vertices.length ||
        cells.size !== graph.vertices.length ||
        graph.vertices.some(({ x, y }) => !cells.has(x * n + y))
      )
        throw new Error(`Shortcut does not match a live piece at step ${step + 1}`);
    }
    node.step = step;
    for (const { x, y } of graph.vertices) live.delete(x * n + y);
    if (action.type === "cut") {
      const baseRank = graph.baseRank + action.vertices.length;
      node.children = executeCutLocal(graph, action.vertices).map((part) =>
        register({ ...part, baseRank }),
      );
    }
  }

  return (step: number) => {
    const graphs: Graph[] = [];
    let maxRank = 0;
    const visible = (id: number): EliminationNode => ({
      id: id === 0 ? "root" : `node_${id}`,
      graph: nodes[id].graph,
      children: [],
    });
    const treeRoot = visible(0);
    // Depth-first order matches replacing a split piece in place on the board.
    const stack: [number, EliminationNode][] = [[0, treeRoot]];
    while (stack.length) {
      const [id, branch] = stack.pop()!;
      const node = nodes[id];
      const { graph } = node;
      if (graph.vertices.length === 1) {
        maxRank = Math.max(maxRank, graph.baseRank + 1);
      } else if (node.step === undefined || node.step >= step) {
        graphs.push(graph);
      } else {
        const action = sequence[node.step];
        branch.action = action;
        if (action.type === "vaporize") {
          maxRank = Math.max(maxRank, graph.baseRank + action.optimal_rank);
        }
        // A copy is bounded by the representative still on the board.
        branch.children = node.children.map(visible);
        for (let i = node.children.length - 1; i >= 0; i--)
          stack.push([node.children[i], branch.children[i]]);
      }
    }
    return {
      activeGraph: graphs[0] ?? null,
      recentCutGraphs: graphs.slice(1),
      bankedGraphs: [] as Graph[],
      maxRank,
      gridSize: { m, n },
      cutsApplied: sequence.slice(0, step),
      treeRoot,
    };
  };
}

/** Copy the exact verified root prefix into a playable game. History starts
 * after the prefix; a fork cannot undo into its parent's evidence. */
export function buildForkState(
  parentId: number,
  sequence: CutHistoryAction[],
  step: number,
  board: ReturnType<ReturnType<typeof compileReplay>>,
): GameState | null {
  if (
    !Number.isInteger(step) ||
    step <= 0 ||
    step >= sequence.length ||
    board.cutsApplied.length !== step
  )
    return null;
  const first = sequence[step].vertices[0];
  const graphs = [board.activeGraph, ...board.recentCutGraphs, ...board.bankedGraphs].filter(
    (graph): graph is Graph => graph !== null,
  );
  const selected = graphs.find((graph) =>
    graph.vertices.some(({ x, y }) => x === first.x && y === first.y),
  );
  if (!selected) return null;
  return {
    fork: { parent_id: parentId, prefix_steps: step },
    activeGraph: selected,
    bankedGraphs: graphs.filter((graph) => graph !== selected),
    recentCutGraphs: [],
    maxRank: board.maxRank,
    gridSize: board.gridSize,
    cutsApplied: board.cutsApplied,
    history: [],
    futureHistory: [],
  };
}
