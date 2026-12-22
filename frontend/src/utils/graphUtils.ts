import type { Graph, Vertex, Edge } from "../state/gameSlice";

// Helper to safely serialize a vertex for Set lookups
const getVertexKey = (v: Vertex) => `${v.x},${v.y}`;

/**
 * Replaces the backend `/api/cut` endpoint by performing a local BFS
 * to find the disconnected subgraphs after a cut.
 */
export const executeCutLocal = (activeGraph: Graph, cutSet: Vertex[]): Graph[] => {
  const cutKeys = new Set(cutSet.map(getVertexKey));
  if (!cutKeys.size || cutKeys.size !== cutSet.length)
    throw new Error("Choose distinct cells for the cut.");
  const activeKeys = new Set(activeGraph.vertices.map(getVertexKey));

  // Validate that all cut vertices are in the active graph
  for (const cutV of cutSet) {
    if (!activeKeys.has(getVertexKey(cutV))) {
      throw new Error(`Vertex (${cutV.x}, ${cutV.y}) is not in the active graph.`);
    }
  }

  if (cutKeys.size === activeKeys.size) throw new Error("Leave at least one cell in the piece.");

  // Filter out the cut vertices to get the remaining board
  const remainingVertices = activeGraph.vertices.filter((v) => !cutKeys.has(getVertexKey(v)));

  const remainingKeys = new Set(remainingVertices.map(getVertexKey));
  const visited = new Set<string>();
  const subgraphs: Graph[] = [];

  // 4-way grid adjacency
  const getNeighbors = (v: Vertex): Vertex[] => [
    { x: v.x + 1, y: v.y },
    { x: v.x - 1, y: v.y },
    { x: v.x, y: v.y + 1 },
    { x: v.x, y: v.y - 1 },
  ];

  for (const startVertex of remainingVertices) {
    const startKey = getVertexKey(startVertex);
    if (visited.has(startKey)) continue;

    const componentVertices: Vertex[] = [];
    const queue: Vertex[] = [startVertex];
    let head = 0;
    visited.add(startKey);

    // Run BFS to find all connected vertices in this subgraph
    // Uses index-based queue (O(1) dequeue) instead of Array.shift() (O(n))
    while (head < queue.length) {
      const curr = queue[head++];
      componentVertices.push(curr);

      for (const neighbor of getNeighbors(curr)) {
        const neighborKey = getVertexKey(neighbor);
        if (remainingKeys.has(neighborKey) && !visited.has(neighborKey)) {
          visited.add(neighborKey);
          queue.push(neighbor);
        }
      }
    }

    // Reconstruct valid grid edges for this specific component
    const edges: Edge[] = [];
    const componentKeys = new Set(componentVertices.map(getVertexKey));

    for (const v of componentVertices) {
      // Only check 'right' and 'down' to avoid duplicating bidirectional edges
      const rightNeighbor = { x: v.x + 1, y: v.y };
      const downNeighbor = { x: v.x, y: v.y + 1 };

      if (componentKeys.has(getVertexKey(rightNeighbor))) {
        edges.push({ from: { x: v.x, y: v.y }, to: rightNeighbor });
      }
      if (componentKeys.has(getVertexKey(downNeighbor))) {
        edges.push({ from: { x: v.x, y: v.y }, to: downNeighbor });
      }
    }

    subgraphs.push({
      vertices: componentVertices,
      edges,
      baseRank: 0, // Deserialization logic expects 0 (rank is additive in state)
    });
  }

  return subgraphs;
};

export const buildGridGraph = (m: number, n: number): Graph => {
  const vertices: Vertex[] = [];
  const edges: Edge[] = [];

  for (let x = 0; x < m; x += 1) {
    for (let y = 0; y < n; y += 1) {
      vertices.push({ x, y });
    }
  }

  for (let x = 0; x < m; x += 1) {
    for (let y = 0; y < n; y += 1) {
      const current = { x, y };
      if (x + 1 < m) {
        edges.push({ from: current, to: { x: x + 1, y } });
      }
      if (y + 1 < n) {
        edges.push({ from: current, to: { x, y: y + 1 } });
      }
    }
  }

  return { vertices, edges, baseRank: 0 };
};
