# How HOWL verifies a score

Phase 1.1 · Proposed rules v1 · [Roadmap](ROADMAP.md#phase-1) · [Examples](../fixtures/replays.json)

This is the proposed contract for new verification work. The current [replay engine](../core_engine/core_engine/replay_engine.py) reproduces historical scores and does not yet enforce this contract. No records change when adopting this document.

## What a score proves

On a three-cell path, cutting the middle leaves two singletons. Give the middle label 2 and both ends label 1. Every path between equal labels crosses a larger label. The score is 2. At least two labels are necessary because adjacent vertices cannot share a label. Here the upper and lower bounds meet.

Cutting from one end twice scores 3. That is a valid construction on the same board. Calling it optimal contradicts the middle cut, even on an empty database. See [MATH-01](BACKLOG.md#math-01).

| Claim               | Required evidence                                                                                  |
| ------------------- | -------------------------------------------------------------------------------------------------- |
| Achieved score U    | A complete checked construction on the stated graph using U levels. The minimum rank is at most U. |
| Best verified score | The smallest accepted U for this geometry and compatible rules at a recorded revision.             |
| Lower bound L       | A reviewed proof that every ranking needs at least L levels, with its domain checked.              |
| Exact rank          | A verified construction and matching lower bound, or an independently checked exact calculation.   |
| AI estimate         | A search prediction. It conveys no guarantee in either direction.                                  |

A table lookup can locate evidence. A small score, an optimality flag, a matching fingerprint or an absent entry cannot establish exactness alone. If a checked construction scores below a claimed lower bound, stop publishing the conflicting claim and retain both pieces of evidence for review.

## Board and moves

- A rectangle has integer width `m` and height `n`. A position `[x,y]` uses zero-based integer coordinates with `0 ≤ x < m` and `0 ≤ y < n`. The proposed public game profile supports each dimension from 1 through 100. Reject booleans, fractional values, strings and implicit rounding. A standalone shape specifies its exact occupied cells.
- Two occupied cells share an edge exactly when their Manhattan distance is one. Diagonal contact never creates an edge. A piece is a maximal connected component. Each live cell belongs to exactly one piece.
- Begin with inherited cost zero. A singleton finishes immediately, including a 1×1 start with no moves. Selecting, banking, reordering or displaying a piece changes no cost. Undo and redo select a history prefix. A fork needs the complete prefix or an immutable reference that expands to it.
- A cut removes a nonempty set of distinct cells from one live piece simultaneously. Validate all coordinates against that piece before removing anything. Duplicate, stale or mixed-piece coordinates invalidate the entire move. Recompute the resulting components from the remaining cells. Cutting a piece need not disconnect it.
- **Proposed game policy.** Keep the [Cut button](../frontend/src/pages/GamePage.tsx) rule that a new player cut must leave at least one cell. Removing every cell is mathematically valid with one distinct label per cell. Accept it in a historical construction if all other evidence checks out. Record that distinction explicitly. The [state reducer](../frontend/src/state/gameSlice.ts) and historical replay already handle an empty remainder.
- Independent pieces may be worked in any order. A batch of simultaneous actions must target disjoint live pieces in the same pre-action state. Reject conflicting actions atomically. Actions on children of a cut belong to a later step.
- A successful finish accounts for every original cell exactly once. Ending with even one unresolved live piece is incomplete, including when another piece already determines a high score.

## Scoring a particular construction

Let `C` be the number of levels used locally, excluding inherited cost. An empty remainder costs 0 and a singleton costs 1. Disconnected components use the maximum of their costs because labels can be reused between them. For a cut `S` with child constructions on the remaining components,

$$
C = |S| + \max(\{0\} \cup \{C_i\}).
$$

Each child inherits the parent's inherited cost plus `|S|`. Count each ancestor cut once. When saving a solved child on its own, save its local cost. A three-cell cut leaving child scores 4 and 6 costs 9. Improving 4 to 3 leaves the result at 9. Improving 6 to 5 instead lowers it to 8. With inherited cost 2, the original branch contributes 11 to the root maximum.

To construct labels, reuse low labels among siblings. Give cut cells distinct labels above the highest child label in a deterministic order. Two equal labels in different children are separated by a higher cut label. Two in the same child satisfy the rule inside it, and any path leaving the child crosses a higher cut label. This proves an upper bound for the chosen cuts. Minimizing over all valid constructions is a separate problem.

The [scoring regressions](../tests/test_scoring_rules.py) realize these numbers on a thirteen-cell path. Cut cells 4, 5 and 6 together, leaving paths of four and six cells. On either path, cutting from the end until one cell remains costs its length. Starting one cell in instead isolates a singleton and saves one level. The tests play both sides in either order and transpose the board.

## Reusing a solution

Resolve every shortcut against the **whole** target piece. A single matching coordinate is insufficient. Verify exact geometry after translation, rotation or reflection. Apply the inverse mapping to the evidence before checking the target in its own coordinates.

| Shortcut   | What the verifier needs                                                                                                                                                                                                         |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Magic Wand | An immutable verified solution revision for that exact shape. Derive cost from that construction and check any submitted value against it.                                                                                      |
| Abacus     | The same construction plus independent evidence of exactness.                                                                                                                                                                   |
| Mirror     | A bijection onto the representative preserving the grid shape and a checked construction for that representative. Transfer its local labels.                                                                                    |
| Subset     | An explicit embedding into the representative preserving all target edges. Restrict its verified labels to the image and compress unused levels in order. Verify the resulting target ranking and charge its actual local cost. |

Restricting a ranking works because every target path maps to a path in the representative. The target can cost less. For example, restricting labels `[1,2,1]` to the first two cells costs 2, while taking just the center costs 1 after compression.

Every piece keeps its own inherited cost. Two identical pieces with local cost 2 and inherited costs 1 and 4 contribute 3 and 6. Hiding the second because the first is visible would undercount the result. A shortcut can refer to a piece solved later in the same run if the dependency is explicit, acyclic and fully resolved before acceptance. A cycle cannot justify either piece. Do not publish a child independently until its evidence is reproducible outside the parent.

## Verification and compatibility

The pure Python core owns the decision. The API, imports, maintenance jobs and AlphaWolf supply evidence and persist the result. Keep an independent checker outside the production scoring path. A valid construction can be checked without knowing the optimum.

| Outcome      | Meaning                                                                                  | Example                                                   |
| ------------ | ---------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| Valid        | Complete, independently checked construction with a matching claimed score when supplied | `diagonal` on 2×2 scores 3                                |
| Incomplete   | Legal prefix still has work to do                                                        | `unfinished` leaves three cells connected                 |
| Invalid      | A rule or claim is contradicted                                                          | `absent-vertex` cuts the same cell twice                  |
| Unverifiable | Required evidence or a supported historical interpretation is unavailable                | `saved-path` records a rank without a pinned construction |

Only a valid result can enter verified records. Return the failing step and reason where applicable. Persist neither a placeholder score nor partial discoveries on failure. Distinguish a temporarily unavailable evidence store from a missing revision so the caller can retry. Preserve original history and keep any repaired version separately.

Record four independent identifiers with each decision.

1. **Scoring rules** specify component transitions, terminal costs and the applicable game or historical profile.
2. **Action protocol** specifies exact fields and types. New submissions must reject unknown, ambiguous and malformed actions. Legacy conversion is separate and must retain the original input. For example, `legacy-singletons` contains redundant final actions. Verify the targets really were completed singletons before omitting those actions. Recompute the construction from the middle cut alone.
3. **Coordinate convention** defines board orientation, shape normalization and inverse transforms. Under the existing storage convention, transpose `m < n` boards and every coordinate together. Keep the original frame for playback.
4. **Bound catalog** identifies the reviewed theorem or exact computation and applicable graph family. Changing a bound can change an optimality claim without changing the historical achieved score.

A verifier must be able to reproduce the original decision even after a dictionary improvement. A recheck under newer rules creates a new decision. The compact legacy actions `v`, `i` and `s` alone do not identify their evidence. Never silently substitute the latest best row.
