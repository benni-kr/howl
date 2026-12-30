import { useState, useEffect, useMemo, useCallback } from "react";
import type { Graph, CutHistoryAction } from "../state/gameSlice";
import { compileReplay } from "../utils/replay";

export type PlaybackContext = {
  title: string;
  m: number;
  n: number;
  sequence: CutHistoryAction[];
  frame: ReturnType<typeof compileReplay>;
};

/** Compile once, and refuse to show a completed replay whose display disagrees
 * with the saved score. Mathematical proof verification remains server-side. */
export function prepareReplay(
  title: string,
  m: number,
  n: number,
  sequence: CutHistoryAction[],
  expectedRank: number,
  initialGraph?: Graph,
): PlaybackContext {
  const frame = compileReplay({ m, n, sequence, initialGraph });
  const end = frame(sequence.length);
  if (end.activeGraph || end.recentCutGraphs.length || end.maxRank !== expectedRank)
    throw new Error("Replay does not finish at its saved rank.");
  return { title, m, n, sequence, frame };
}

type Entry = { context: PlaybackContext; step: number };
type Playback = { stack: Entry[]; playing: boolean; speed: number };

/** The root is fixed for this mounted replay viewer. A new run mounts a new viewer. */
export function useReplayEngine(root: PlaybackContext) {
  const [playback, setPlayback] = useState<Playback>({
    stack: [{ context: root, step: 0 }],
    playing: false,
    speed: 1000,
  });
  const { stack, playing: isPlaying, speed: playbackSpeed } = playback;
  const entry = stack[stack.length - 1];
  const { context: activeContext, step: currentStep } = entry;
  const totalSteps = activeContext.sequence.length;

  // A single scheduled tick belongs to the exact playback state. It cannot
  // advance a replacement context, a scrubbed step, or a paused replay.
  useEffect(() => {
    if (!isPlaying || currentStep >= totalSteps) return;
    const timer = setTimeout(() => {
      setPlayback((previous) => {
        if (previous !== playback) return previous;
        const step = currentStep + 1;
        return {
          ...previous,
          stack: [...stack.slice(0, -1), { context: activeContext, step }],
          playing: step < totalSteps,
        };
      });
    }, playbackSpeed);
    return () => clearTimeout(timer);
  }, [playback, stack, activeContext, currentStep, totalSteps, isPlaying, playbackSpeed]);

  const boardState = useMemo(() => activeContext.frame(currentStep), [activeContext, currentStep]);

  const setStep = useCallback(
    (step: number) => {
      if (!Number.isInteger(step)) return;
      setPlayback((previous) => {
        if (previous.stack[previous.stack.length - 1] !== entry) return previous;
        return {
          ...previous,
          stack: [
            ...previous.stack.slice(0, -1),
            { context: activeContext, step: Math.max(0, Math.min(step, totalSteps)) },
          ],
          playing: false,
        };
      });
    },
    [entry, activeContext, totalSteps],
  );

  const setPlaybackSpeed = (speed: number) => {
    if (Number.isFinite(speed) && speed > 0) setPlayback((previous) => ({ ...previous, speed }));
  };
  const play = () =>
    setPlayback((previous) =>
      previous.stack[previous.stack.length - 1] === entry && currentStep < totalSteps
        ? { ...previous, playing: true }
        : previous,
    );
  const pause = () => setPlayback((previous) => ({ ...previous, playing: false }));

  const diveIn = (context: PlaybackContext) =>
    setPlayback((previous) =>
      previous.stack[previous.stack.length - 1] === entry
        ? { ...previous, stack: [...previous.stack, { context, step: 0 }], playing: false }
        : previous,
    );
  const diveOut = (index: number) =>
    setPlayback((previous) =>
      previous.stack[previous.stack.length - 1] === entry &&
      Number.isInteger(index) &&
      index >= 0 &&
      index < previous.stack.length - 1
        ? { ...previous, stack: previous.stack.slice(0, index + 1), playing: false }
        : previous,
    );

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
}
