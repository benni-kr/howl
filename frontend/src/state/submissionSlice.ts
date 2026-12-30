import { createSlice, nanoid, type PayloadAction } from "@reduxjs/toolkit";
import { submitScore, type SubmitResponse } from "../api/api";
import { isGridSide } from "../utils/gridBoundLookup";
import { getSession } from "../api/session";
import { forkGame, initializeGame, selectIsGameWon, type GameState } from "./gameSlice";
import type { AppDispatch, RootState } from "./store";

export type Attempt = {
  key: string;
  requestId: string;
  actorId: string;
  alias: string;
} & (
  | { status: "submitting" }
  | { status: "success"; outcome: SubmitResponse["outcome"] }
  | { status: "error"; message: string }
);

type SubmissionState = {
  current: Attempt | null;
  recordRevision: number;
};

const initialState: SubmissionState = { current: null, recordRevision: 0 };

const submissionSlice = createSlice({
  name: "submission",
  initialState,
  reducers: {
    started(state, action: PayloadAction<Attempt>) {
      state.current = action.payload;
    },
    succeeded(
      state,
      action: PayloadAction<{ requestId: string; outcome: SubmitResponse["outcome"] }>,
    ) {
      // Even a retired request may have published new community evidence.
      state.recordRevision++;
      const current = state.current;
      if (current?.requestId === action.payload.requestId) {
        state.current = { ...current, status: "success", outcome: action.payload.outcome };
      }
    },
    failed(state, action: PayloadAction<{ requestId: string; message: string }>) {
      const current = state.current;
      if (current?.requestId === action.payload.requestId) {
        state.current = { ...current, status: "error", message: action.payload.message };
      }
    },
  },
  extraReducers: (builder) => {
    builder.addCase(initializeGame, (state, { payload: { m, n } }) => {
      if (isGridSide(m) && isGridSide(n)) state.current = null;
    });
    builder.addCase(forkGame, (state) => {
      state.current = null;
    });
  },
});

// This is an exact local replay identity, not a mathematical or canonical hash.
// Undo/redo copies the arrays, so their references alone cannot identify a run.
export function completedRunKey(board: GameState): string | null {
  if (!selectIsGameWon(board) || board.maxRank < 1) return null;
  return JSON.stringify([
    board.gridSize.m,
    board.gridSize.n,
    board.maxRank,
    board.cutsApplied,
    board.fork,
  ]);
}

export function submitCompletedRun(board: GameState, retryAs?: string) {
  return async (dispatch: AppDispatch, getState: () => RootState) => {
    const state = getState();
    const actor = getSession()?.actor;
    if (state.game !== board || board.victoryDismissed || !actor) return;
    if (retryAs !== undefined && retryAs !== actor.id) return;
    const key = completedRunKey(board);
    if (!key) return;
    const previous = state.submission.current;
    if (previous?.key === key) {
      // Only an explicit retry of a failed attempt can send a second
      // request, including an explicit submission under a newly chosen name.
      if (retryAs === undefined || previous.status !== "error") return;
    } else if (retryAs !== undefined) {
      return;
    }

    const requestId = nanoid();
    const { started, succeeded, failed } = submissionSlice.actions;
    dispatch(
      started({ key, requestId, actorId: actor.id, alias: actor.alias, status: "submitting" }),
    );
    try {
      const { outcome } = await submitScore(
        board.gridSize.m,
        board.gridSize.n,
        board.maxRank,
        board.cutsApplied,
        board.fork,
      );
      dispatch(succeeded({ requestId, outcome }));
    } catch (error) {
      dispatch(
        failed({
          requestId,
          message: error instanceof Error ? error.message : "Failed to submit score.",
        }),
      );
    }
  };
}

export default submissionSlice.reducer;
