import type { Graph, CutHistoryAction, SavedCuts } from "../state/gameSlice";

const API_BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api";

const apiFetch = async (input: RequestInfo | URL, init?: RequestInit) => {
  const token = localStorage.getItem("howl_auth_token");
  const headers = new Headers(init?.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  return fetch(input, { ...init, headers });
};

export const login = async (username: string, password: string): Promise<boolean> => {
  try {
    const response = await fetch(`${API_BASE_URL}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    if (response.ok) {
      const data = await response.json();
      localStorage.setItem("howl_auth_token", data.token);
      return true;
    }
    return false;
  } catch {
    return false;
  }
};

export type ShapeResult = {
  hash: string;
  found: boolean;
  best_rank: number | null;
  is_optimal: boolean | null;
  discovered_by?: string | null;
  best_cut_sequence?: unknown[];
  proof?: SavedCuts | null;
  shape_str?: string;
};

export const checkShapes = async (graphs: Graph[]): Promise<ShapeResult[]> => {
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
    return data.results || [];
  } catch (error) {
    console.error("checkShapes failed:", error);
    return [];
  }
};

type SubmitResponse = {
  updated: boolean;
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
  solverName: string,
  cutSequence: CutHistoryAction[],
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
      solver_name: solverName,
      cut_sequence: compactSequence(cutSequence),
    }),
  });

  if (!response.ok) {
    const errorBody = await response.text();
    console.error("FastAPI Validation Error:", errorBody);
    throw new Error(`Submit score failed with status ${response.status}`);
  }

  const data = await response.json();
  if (data?.solution?.cut_sequence) {
    data.solution.cut_sequence = decompactSequence(data.solution.cut_sequence);
  }
  return data as SubmitResponse;
};

type TopScoreResponse = {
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
  solverName?: string,
): Promise<TopScoreResponse | null> => {
  try {
    const url = solverName
      ? `${API_BASE_URL}/solution/${m}/${n}?solver_name=${encodeURIComponent(solverName)}`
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
  is_ai?: boolean;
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
  first_places: number;
  total_grids: number;
};

export const fetchTopSolvers = async (
  squareOnly: boolean = false,
  solverType: "all" | "humans" | "ai" = "all",
): Promise<TopSolverData[]> => {
  const params = new URLSearchParams();
  if (squareOnly) params.append("square_only", "true");
  if (solverType !== "all") params.append("solver_type", solverType);
  const query = params.toString() ? `?${params.toString()}` : "";
  const response = await apiFetch(`${API_BASE_URL}/leaderboard/top_solvers${query}`);
  if (!response.ok) {
    throw new Error(`fetchTopSolvers failed: ${response.status}`);
  }
  return response.json();
};

export type GridLeaderboardEntry = {
  rank_position: number;
  solver_name: string;
  achieved_rank: number;
  created_at: string;
};

export async function fetchGridLeaderboard(m: number, n: number): Promise<GridLeaderboardEntry[]> {
  const url = `${API_BASE_URL}/leaderboard/grid/${m}/${n}`;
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
  created_by: string,
): Promise<Issue> {
  const url = `${API_BASE_URL}/issues/`;
  const payload = {
    type,
    description,
    influenced_runs,
    created_by,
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
