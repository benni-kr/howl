import {
  getLocalGraphFingerprint,
  type CopyTarget,
  type GameState,
  type Graph,
  type PieceTarget,
  type ShapeHint,
  type SolveTarget,
} from "../state/gameSlice";
import { findImage } from "./subgraphUtils";

type Candidate = { graph: Graph; target: PieceTarget };

export type ShortcutPlan = {
  solvableTargets: (SolveTarget & { isOptimal: boolean })[];
  duplicateTargets: CopyTarget[];
  subgraphTargets: CopyTarget[];
  maxResultingRank: number;
  allStrictlyOptimal: boolean;
};

/**
 * Plan independent actions on one immutable board. No graph is removed here.
 * The same targets drive button availability, onboarding and the dispatched
 * batch, including each concrete image/proof needed by the server verifier.
 */
export function planShortcuts(
  board: Pick<
    GameState,
    "activeGraph" | "recentCutGraphs" | "bankedGraphs" | "cutsApplied" | "maxRank"
  >,
  hints: Map<string, ShapeHint>,
): ShortcutPlan {
  const plan: ShortcutPlan = {
    solvableTargets: [],
    duplicateTargets: [],
    subgraphTargets: [],
    maxResultingRank: board.maxRank,
    allStrictlyOptimal: true,
  };
  if (!board.cutsApplied.length) return plan;

  const visible: Candidate[] = [];
  if (board.activeGraph) visible.push({ graph: board.activeGraph, target: { location: "active" } });
  board.recentCutGraphs.forEach((graph, index) =>
    visible.push({ graph, target: { location: "recent", index } }),
  );
  const all = [...visible];
  board.bankedGraphs.forEach((graph, index) =>
    all.push({ graph, target: { location: "banked", index } }),
  );
  const hintFor = (graph: Graph) => hints.get(getLocalGraphFingerprint(graph));

  // Auto-Solve All means all visible pieces with a proof, independent of
  // whether the player could instead eliminate some using a copy shortcut.
  for (const { graph, target } of visible) {
    const hint = hintFor(graph);
    if (!hint?.proof) continue;
    plan.solvableTargets.push({
      ...target,
      optimalRank: hint.best_rank,
      proof: hint.proof,
      isOptimal: hint.is_optimal,
    });
    plan.maxResultingRank = Math.max(plan.maxResultingRank, graph.baseRank + hint.best_rank);
    plan.allStrictlyOptimal &&= hint.is_optimal;
  }

  // Group only by a returned canonical key. Keep the highest inherited rank;
  // ties preserve the active/recent/banked order. Check actual geometry too.
  const groups = new Map<string, Candidate[]>();
  for (const candidate of all) {
    const hash = hintFor(candidate.graph)?.hash;
    if (!hash) continue;
    const group = groups.get(hash) ?? [];
    group.push(candidate);
    groups.set(hash, group);
  }
  for (const group of groups.values()) {
    group.sort((a, b) => b.graph.baseRank - a.graph.baseRank);
    const keep: Candidate[] = [];
    for (const candidate of group) {
      let image = null;
      for (const representative of keep) {
        if (candidate.graph.vertices.length !== representative.graph.vertices.length) continue;
        image = findImage(candidate.graph.vertices, representative.graph.vertices);
        if (image) break;
      }
      if (image) plan.duplicateTargets.push({ ...candidate.target, image });
      else keep.push(candidate);
    }
  }

  // Delete Subgraphs is independent of Delete Duplicates. Strictly larger
  // witnesses may themselves be copied later, so execute smallest first.
  for (const small of visible) {
    for (const large of visible) {
      if (
        small.graph.vertices.length >= large.graph.vertices.length ||
        small.graph.baseRank > large.graph.baseRank
      )
        continue;
      const image = findImage(small.graph.vertices, large.graph.vertices);
      if (image) {
        plan.subgraphTargets.push({ ...small.target, image });
        break;
      }
    }
  }
  return plan;
}
