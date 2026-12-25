import { useEffect, useMemo, useState } from "react";
import { checkShapes } from "../api/api";
import { useSession } from "../api/session";
import { getLocalGraphFingerprint, type Graph, type ShapeHint } from "../state/gameSlice";

const EMPTY_HINTS = new Map<string, ShapeHint>();

/**
 * One coordinate-keyed cache per board/record revision and session. A result
 * has meaning only for the exact coordinates requested, even on a hash hit.
 * Failed/omitted rows remain uncached; a dictionary miss may still identify a
 * duplicate. Retired requests cannot write into the cache or publish hints.
 */
export function useShapeHints(
  activeGraph: Graph | null,
  recentGraphs: Graph[],
  bankedGraphs: Graph[],
  gridSize: { m: number; n: number },
  recordRevision: number,
) {
  const session = useSession();
  const scope = useMemo(
    () => ({ gridSize, recordRevision, session, cache: new Map<string, ShapeHint>() }),
    [gridSize, recordRevision, session],
  );
  const graphs = useMemo(
    () => [...(activeGraph ? [activeGraph] : []), ...recentGraphs, ...bankedGraphs],
    [activeGraph, recentGraphs, bankedGraphs],
  );
  const [published, setPublished] = useState<{
    scope: typeof scope;
    graphs: Graph[];
    hints: Map<string, ShapeHint>;
  } | null>(null);

  useEffect(() => {
    let current = true;
    const { cache } = scope;
    const publish = () => {
      const hints = new Map<string, ShapeHint>();
      for (const graph of graphs) {
        const key = getLocalGraphFingerprint(graph);
        const hint = cache.get(key);
        if (hint) hints.set(key, hint);
      }
      setPublished({ scope, graphs, hints });
    };
    publish();

    const missing = graphs.filter((graph) => !cache.has(getLocalGraphFingerprint(graph)));
    if (missing.length) {
      void checkShapes(missing).then((results) => {
        if (!current) return;
        for (const [index, hint] of results) {
          cache.set(getLocalGraphFingerprint(missing[index]), hint);
        }
        publish();
      });
    }
    return () => {
      current = false;
    };
  }, [graphs, scope]);

  // Never keep a previous board's hint map visible while awaiting this request.
  return published?.scope === scope && published.graphs === graphs ? published.hints : EMPTY_HINTS;
}
