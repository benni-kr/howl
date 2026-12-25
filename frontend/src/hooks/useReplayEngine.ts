import { useState, useEffect, useMemo, useCallback } from "react";
import type { Graph, CutHistoryAction } from "../state/gameSlice";
import { compileReplay } from "../utils/replay";

export type PlaybackContext = {
  id: string;
  title: string;
  m: number;
  n: number;
  sequence: CutHistoryAction[];
  savedStep: number;
  initialGraph?: Graph;
};

/**
 * Strips 1x1 ghost operations (vaporize or duplicate actions on single vertices).
 * In HOWL, single vertices (1x1) have intrinsic rank 1 and require 0 cuts.
 * They are automatically auto-solved by the engine, so explicit 1x1 vaporize/ignore
 * steps are redundant and produce no visual change on the canvas.
 */
export const sanitizeCutSequence = (sequence: CutHistoryAction[]): CutHistoryAction[] => {
  if (!sequence || !Array.isArray(sequence)) return [];
  return sequence.filter((action) => {
    if (!action) return false;
    if (
      (action.type === "vaporize" || action.type === "ignore") &&
      action.vertices &&
      action.vertices.length <= 1
    ) {
      return false;
    }
    return true;
  });
};

export const useReplayEngine = (
  initialM: number,
  initialN: number,
  globalSequence: CutHistoryAction[],
) => {
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentStep, setCurrentStep] = useState(0);
  const [playbackSpeed, setPlaybackSpeed] = useState(1000);

  const cleanGlobalSequence = useMemo(() => sanitizeCutSequence(globalSequence), [globalSequence]);

  // The playback stack starts with the Main Run
  const [stack, setStack] = useState<PlaybackContext[]>([]);

  // A parent link can change the run without unmounting the replay route.
  useEffect(() => {
    setCurrentStep(0);
    setIsPlaying(false);
    setStack([
      {
        id: "root",
        title: "Main Run",
        m: initialM,
        n: initialN,
        sequence: cleanGlobalSequence,
        savedStep: 0,
      },
    ]);
  }, [initialM, initialN, cleanGlobalSequence]);

  const activeContext = useMemo(() => {
    if (stack.length > 0) return stack[stack.length - 1];
    return {
      id: "root",
      title: "Main Run",
      m: initialM,
      n: initialN,
      sequence: cleanGlobalSequence,
      savedStep: 0,
    };
  }, [stack, initialM, initialN, cleanGlobalSequence]);

  const totalSteps = activeContext.sequence.length;

  useEffect(() => {
    let interval: ReturnType<typeof setInterval>;
    if (isPlaying && currentStep < totalSteps) {
      interval = setInterval(() => {
        setCurrentStep((prev) => prev + 1);
      }, playbackSpeed);
    } else if (currentStep >= totalSteps) {
      setIsPlaying(false);
    }
    return () => clearInterval(interval);
  }, [isPlaying, currentStep, totalSteps, playbackSpeed]);

  const frame = useMemo(() => compileReplay(activeContext), [activeContext]);
  const boardState = useMemo(() => frame(currentStep), [frame, currentStep]);

  const play = useCallback(() => setIsPlaying(true), []);
  const pause = useCallback(() => setIsPlaying(false), []);
  const setStep = useCallback(
    (step: number) => {
      setCurrentStep(Math.max(0, Math.min(step, totalSteps)));
      setIsPlaying(false);
    },
    [totalSteps],
  );

  const diveIn = useCallback(
    (title: string, m: number, n: number, sequence: CutHistoryAction[], initialGraph?: Graph) => {
      setIsPlaying(false);
      setStack((prev) => {
        const updatedPrev = [...prev];
        if (updatedPrev.length > 0) {
          updatedPrev[updatedPrev.length - 1] = {
            ...updatedPrev[updatedPrev.length - 1],
            savedStep: currentStep,
          };
        }
        return [
          ...updatedPrev,
          {
            id: `dive_${Date.now()}`,
            title,
            m,
            n,
            sequence: sanitizeCutSequence(sequence),
            savedStep: 0,
            initialGraph,
          },
        ];
      });
      setCurrentStep(0);
    },
    [currentStep],
  );

  const diveOut = useCallback((targetIndex: number) => {
    setIsPlaying(false);
    setStack((prev) => {
      const sliced = prev.slice(0, targetIndex + 1);
      setCurrentStep(sliced[sliced.length - 1].savedStep);
      return sliced;
    });
  }, []);

  return {
    boardState,
    currentStep,
    totalSteps,
    isPlaying,
    playbackSpeed,
    play,
    pause,
    setStep,
    setPlaybackSpeed,
    diveIn,
    diveOut,
    stack,
    activeContext,
  };
};
