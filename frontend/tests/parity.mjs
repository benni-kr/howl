// Synthetic cases arrive on stdin. Exercise the same decoder, replay and fork
// serializer as the app, without a DOM, server or bundled copy of the fixtures.
import assert from "node:assert/strict";
import { createInterface } from "node:readline";
import { compactSequence, decodeReplayActions } from "../src/api/api";
import { compileReplay } from "../src/utils/replay";
import { getLowerBound } from "../src/utils/gridBoundLookup";

async function check() {
  let total = 0;
  for await (const line of createInterface({ input: process.stdin })) {
    const { m, n, moves, score, states, id } = JSON.parse(line);
    const sequence = decodeReplayActions(moves, m, n);
    const frame = compileReplay({ m, n, sequence });
    const end = frame(sequence.length);
    assert.equal(end.maxRank, score, id);
    assert.equal(end.activeGraph, null, id);
    assert.equal(end.recentCutGraphs.length, 0, id);
    assert.deepEqual(compactSequence(end.cutsApplied), moves, id);
    assert(score >= getLowerBound(m, n), id);
    if (states) {
      assert.equal(states.length, sequence.length + 1, id);
      for (let step = sequence.length; step >= 0; step--) {
        const board = frame(step);
        const live = [board.activeGraph, ...board.recentCutGraphs]
          .filter(Boolean)
          .map((g) => [g.baseRank, g.vertices.map(({ x, y }) => x * n + y).sort((a, b) => a - b)])
          .sort((a, b) => a[1][0] - b[1][0]);
        assert.deepEqual([board.maxRank, live], states[step], id + " step " + step);
      }
    }
    total++;
  }
  assert(total > 0);
  console.log(`TypeScript replay parity passed for ${total} cases`);
}
check().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
