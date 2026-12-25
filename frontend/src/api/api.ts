import type { Graph, CutHistoryAction, SavedCuts, Fork, ShapeHint } from "../state/gameSlice";

import { API_BASE_URL, apiFetch } from "./session";

export type ShapeResult = {
  index: number;
  hash: string;
  found: boolean;
  best_rank: number | null;
  is_optimal: boolean | null;
  discovered_by?: string | null;
  best_cut_sequence?: unknown[];
  proof?: SavedCuts | null;
  shape_str?: string;
};

export function shapeHint(result: ShapeResult): ShapeHint {
  const { hash, proof, best_rank, is_optimal, discovered_by } = result;
  if (
    result.found !== true ||
    !Array.isArray(proof) ||
    !proof.every(
      (cut) =>
        cut?.t === "c" &&
        Array.isArray(cut.v) &&
        cut.v.length > 0 &&
        cut.v.every(
          (cell) => Array.isArray(cell) && cell.length === 2 && cell.every(Number.isInteger),
        ),
    ) ||
    best_rank == null ||
    !Number.isInteger(best_rank) ||
    best_rank < 1 ||
    best_rank > 10000
  ) {
    return { hash, is_optimal: false };
  }
  return { hash, proof, best_rank, is_optimal: is_optimal === true, discovered_by };
}

// Match the API's explicit request indexes, never its response order. An
// absent, repeated or malformed index is not evidence for any other piece.
export const checkShapes = async (graphs: Graph[]): Promise<Map<number, ShapeHint>> => {
  try {
    const response = await apiFetch(`${API_BASE_URL}/check_shapes`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        subgraphs: graphs.map((g, i) => ({
          index: i,
          vertices: g.vertices.map((v) => ({ x: v.x, y: v.y })),
        })),
      }),
    });

    if (!response.ok) {
      throw new Error(`checkShapes failed with status ${response.status}`);
    }

    const data = await response.json();
    const hints = new Map<number, ShapeHint>();
    const seen = new Set<number>();
    if (!Array.isArray(data?.results)) return hints;
    for (const result of data.results as ShapeResult[]) {
      if (!result || !Number.isInteger(result.index) || !graphs[result.index]) continue;
      const { index, hash } = result;
      if (seen.has(index)) {
        hints.delete(index);
        continue;
      }
      seen.add(index);
      if (typeof hash !== "string" || !hash) continue;
      const hint = shapeHint(result);
      const size = graphs[index].vertices.length;
      hints.set(
        index,
        hint.proof && (hint.best_rank > size || (size > 1 && hint.proof.length === 0))
          ? { hash, is_optimal: false }
          : hint,
      );
    }
    return hints;
  } catch (error) {
    console.error("checkShapes failed:", error);
    return new Map();
  }
};

export type SubmitResponse = {
  run_id: number;
  updated: boolean;
  outcome:
    | "first_solution"
    | "grid_record"
    | "own_record_improved"
    | "grid_record_tied"
    | "own_record_tied"
    | "personal_best"
    | "personal_best_tied"
    | "personal_best_kept";
  solution: {
    id: number;
    m: number;
    n: number;
    rank: number;
    solver_name: string;
    cut_sequence: CutHistoryAction[];
  };
};

export const compactSequence = (actions: CutHistoryAction[]) =>
  actions.map((action) => {
    const v = action.vertices.map(({ x, y }) => [x, y]);
    if (action.type === "cut") return { t: "c", v };
    if (action.type === "vaporize" && action.proof)
      return { t: "v", v, r: action.optimal_rank, proof: action.proof };
    if ((action.type === "subgraph" || action.type === "ignore") && action.image)
      return { t: action.type === "subgraph" ? "s" : "i", v, image: action.image };
    throw new Error(
      "This replay lacks shortcut evidence. Fork before the first unsupported shortcut to submit a new score.",
    );
  });

export const submitScore = async (
  m: number,
  n: number,
  rank: number,
  cutSequence: CutHistoryAction[],
  fork?: Fork,
): Promise<SubmitResponse> => {
  const response = await apiFetch(`${API_BASE_URL}/submit_solution`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      m,
      n,
      achieved_rank: rank,
      fork,
      cut_sequence: compactSequence(cutSequence),
    }),
  });

  if (!response.ok) {
    if (response.status === 401) throw new Error("Your session expired.");
    if (response.status === 409)
      throw new Error("The stored evidence or attribution conflicts with this run.");
    if (fork && response.status === 400)
      throw new Error("A fork needs a verified prefix and a new continuation.");
    throw new Error(`Submit score failed with status ${response.status}`);
  }

  const data = await response.json();
  if (data?.solution?.cut_sequence) {
    data.solution.cut_sequence = decompactSequence(data.solution.cut_sequence);
  }
  return data as SubmitResponse;
};

export type TopScoreResponse = {
  source: string;
  assisted: boolean | null;
  parent_id: number | null;
  parent_alias: string | null;
  prefix_steps: number;
  id: number;
  m: number;
  n: number;
  rank: number;
  solver_name: string;
  cut_sequence: CutHistoryAction[];
};

/**
 * Decompacts the network-optimized cut sequence back into the verbose format used by the frontend.
 *
 * Architecture Note (DTO Pattern):
 * The frontend relies on a verbose format (e.g. { type: "cut", vertices: [{x, y}] }) for readability
 * in React components and Redux state. However, to save bandwidth and DB storage, the data is compacted
 * over the network to { t: "c", v: [[x, y]] }. This helper safely expands it back for UI consumption,
 * while maintaining backwards compatibility with any legacy uncompacted data in the database.
 */
export const decompactSequence = (sequence: unknown): CutHistoryAction[] => {
  if (!Array.isArray(sequence)) return [];

  return sequence.map((action) => {
    // Legacy / uncompacted format
    if (action.type && action.vertices && (!action.vertices.length || "x" in action.vertices[0])) {
      return action as CutHistoryAction;
    }

    // Compact format { t, v, r }
    const vertices = Array.isArray(action.v) ? action.v.map(([x, y]: number[]) => ({ x, y })) : [];

    if (action.t === "v") {
      return {
        type: "vaporize",
        vertices,
        optimal_rank: action.r !== undefined ? action.r : 0,
        proof: action.proof,
      } as CutHistoryAction;
    } else if (action.t === "c") {
      return {
        type: "cut",
        vertices,
      } as CutHistoryAction;
    } else if (action.t === "s") {
      return {
        type: "subgraph",
        vertices,
        image: action.image,
      } as CutHistoryAction;
    } else {
      return {
        type: "ignore",
        vertices,
        image: action.image,
      } as CutHistoryAction;
    }
  });
};

export const fetchTopScore = async (
  m: number,
  n: number,
  runId?: string,
): Promise<TopScoreResponse | null> => {
  try {
    const url = runId
      ? `${API_BASE_URL}/solution/${m}/${n}?run_id=${encodeURIComponent(runId)}`
      : `${API_BASE_URL}/solution/${m}/${n}`;
    const response = await apiFetch(url);
    if (response.status === 404) {
      return null; // no solution exists
    }
    if (!response.ok) {
      return null; // gracefully handle failure
    }
    const data = await response.json();
    if (data && data.cut_sequence) {
      data.cut_sequence = decompactSequence(data.cut_sequence);
    }
    return data || null;
  } catch (error) {
    console.error("fetchTopScore failed:", error);
    return null;
  }
};

export type MatrixCellData = {
  m: number;
  n: number;
  min_rank: number;
  solver_name: string;
  is_optimal: boolean;
  is_ai: boolean;
  ties: number;
  mine: boolean;
};

export const fetchMatrixLeaderboard = async (
  solverType: "all" | "humans" | "ai" = "all",
): Promise<MatrixCellData[]> => {
  const query = solverType !== "all" ? `?solver_type=${solverType}` : "";
  const response = await apiFetch(`${API_BASE_URL}/leaderboard/matrix${query}`);
  if (!response.ok) {
    throw new Error(`fetchMatrixLeaderboard failed: ${response.status}`);
  }
  return response.json();
};

export type TopSolverData = {
  solver_name: string;
  is_ai: boolean;
  first_places: number;
  total_grids: number;
  position: number;
};

export const fetchTopSolvers = async (
  squareOnly = false,
  solverType: "all" | "humans" | "ai" = "all",
): Promise<TopSolverData[]> => {
  const params = new URLSearchParams();
  if (solverType !== "all") params.append("solver_type", solverType);
  if (squareOnly) params.append("square_only", "true");

  const query = params.toString() ? `?${params.toString()}` : "";
  const response = await apiFetch(`${API_BASE_URL}/leaderboard/top_solvers${query}`);
  if (!response.ok) {
    throw new Error(`fetchTopSolvers failed: ${response.status}`);
  }
  return response.json();
};

export type GridLeaderboardEntry = {
  run_id: number;
  source: string;
  assisted: boolean;
  parent_id: number | null;
  prefix_steps: number;
  rank_position: number;
  solver_name: string;
  achieved_rank: number;
  created_at: string;
};

export async function fetchGridLeaderboard(
  m: number,
  n: number,
  solverType: "all" | "humans" | "ai" = "all",
): Promise<GridLeaderboardEntry[]> {
  const url = `${API_BASE_URL}/leaderboard/grid/${m}/${n}?solver_type=${solverType}`;
  const response = await apiFetch(url);
  if (!response.ok) {
    throw new Error("Failed to fetch grid leaderboard");
  }
  return response.json();
}

export interface Issue {
  id: number;
  type: string;
  description: string;
  influenced_runs: string | null;
  status: string;
  created_by: string;
  created_at: string;
  last_changed_by: string | null;
  updated_at: string | null;
}

export async function fetchIssues(): Promise<Issue[]> {
  const url = `${API_BASE_URL}/issues/`;
  const response = await apiFetch(url);
  if (!response.ok) {
    throw new Error("Failed to fetch issues");
  }
  return response.json();
}

export async function submitIssue(
  type: string,
  description: string,
  influenced_runs: string | null,
): Promise<Issue> {
  const url = `${API_BASE_URL}/issues/`;
  const payload = {
    type,
    description,
    influenced_runs,
  };
  const response = await apiFetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    throw new Error("Failed to submit issue");
  }
  return response.json();
}

export async function updateIssue(id: number, updates: Partial<Issue>): Promise<Issue> {
  const url = `${API_BASE_URL}/issues/${id}`;
  const response = await apiFetch(url, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(updates),
  });
  if (!response.ok) {
    throw new Error("Failed to update issue");
  }
  return response.json();
}

export async function deleteIssue(id: number): Promise<void> {
  const url = `${API_BASE_URL}/issues/${id}`;
  const response = await apiFetch(url, {
    method: "DELETE",
  });
  if (!response.ok) {
    throw new Error("Failed to delete issue");
  }
}
