import { useEffect, useRef, useState } from "react";
import { useDispatch } from "react-redux";
import { store } from "../state/store";
import {
  Graph,
  Vertex,
  applyCutResult,
  removeSolvedSubgraphs,
  pullFromBankIfNeeded,
} from "../state/gameSlice";
import { executeCutLocal } from "../utils/graphUtils";

export function useCutExecution() {
  const dispatch = useDispatch();
  const [isExecuting, setIsExecuting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const finishOnUnmount = useRef<(() => void) | null>(null);

  // Leaving the page must settle an already committed cut. Do not leave an
  // intermediate board in Redux, and do not update the unmounted component.
  useEffect(() => () => finishOnUnmount.current?.(), []);

  const handleCut = (
    activeGraph: Graph | null,
    pendingCutSet: Vertex[],
    setPendingCutSet: (set: Vertex[]) => void,
    setSelectedGraphIndex: (val: number | null) => void,
    setResetToken: React.Dispatch<React.SetStateAction<number>>,
  ) => {
    if (finishOnUnmount.current || !activeGraph || pendingCutSet.length === 0) return;

    setErrorMessage(null);
    try {
      const subgraphs = executeCutLocal(activeGraph, pendingCutSet);
      const before = store.getState().game;
      dispatch(applyCutResult({ subgraphs, cutSet: pendingCutSet }));
      if (before === store.getState().game) return;

      setPendingCutSet([]);
      setIsExecuting(true);
      let timer: ReturnType<typeof setTimeout>;
      let unsubscribe = () => {};
      let removedSingletons = false;

      const stop = () => {
        clearTimeout(timer);
        unsubscribe();
        finishOnUnmount.current = null;
      };

      // Redux replaces the game object on a restart, undo or other board change.
      // Invalidate this animation immediately, not when its next timer fires.
      const watchBoard = () => {
        const expected = store.getState().game;
        unsubscribe = store.subscribe(() => {
          if (store.getState().game !== expected) {
            stop();
            setSelectedGraphIndex(null);
            setResetToken((value) => value + 1);
            setIsExecuting(false);
          }
        });
      };

      const finish = (mounted: boolean) => {
        stop();
        if (!removedSingletons) dispatch(removeSolvedSubgraphs());
        dispatch(pullFromBankIfNeeded());
        if (mounted) {
          setSelectedGraphIndex(null);
          setResetToken((value) => value + 1);
          setIsExecuting(false);
        }
      };
      finishOnUnmount.current = () => finish(false);

      watchBoard();
      timer = setTimeout(() => {
        // Only our own transitions may change the intermediate board.
        unsubscribe();
        const { activeGraph, recentCutGraphs, bankedGraphs } = store.getState().game;
        const hasSingletons =
          recentCutGraphs.some((graph) => graph.vertices.length === 1) ||
          activeGraph?.vertices.length === 1;
        const willReplaceFromBank =
          activeGraph?.vertices.length === 1 &&
          recentCutGraphs.length === 0 &&
          bankedGraphs.length > 0;
        dispatch(removeSolvedSubgraphs());
        removedSingletons = true;

        if (hasSingletons) {
          watchBoard();
          timer = setTimeout(() => finish(true), willReplaceFromBank ? 1200 : 600);
        } else {
          finish(true);
        }
      }, 600);
    } catch (err) {
      console.error(err);
      setErrorMessage(err instanceof Error ? err.message : "An unexpected error occurred.");
      setIsExecuting(false);
    }
  };

  return { isExecuting, errorMessage, handleCut };
}
