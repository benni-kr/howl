# How HOWL verifies a score

Phase 1.6 · Scoring rules v1 · Live actions v2 · Canonical coordinates v1 · [Roadmap](ROADMAP.md#phase-1) · [Examples](../fixtures/replays.json)

The [submission verifier](../core_engine/core_engine/submission.py) checks new runs from the API and AlphaWolf. The [legacy replay engine](../core_engine/core_engine/replay_engine.py) remains available for playback comparisons. Never use a matching legacy replay score as a write check. Existing records stay in place pending the historical transition.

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

- A rectangle has integer width `m` and height `n`. A position `[x,y]` uses zero-based integer coordinates with `0 ≤ x < m` and `0 ≤ y < n`. The public game profile supports each dimension from 1 through 100. Reject booleans, fractional values, strings and implicit rounding. A standalone shape specifies its exact occupied cells.
- Two occupied cells share an edge exactly when their Manhattan distance is one. Diagonal contact never creates an edge. A piece is a maximal connected component. Each live cell belongs to exactly one piece.
- Begin with inherited cost zero. A singleton finishes immediately, including a 1×1 start with no moves. Selecting, banking, reordering or displaying a piece changes no cost. Undo and redo select a history prefix. A fork needs the complete prefix or an immutable reference that expands to it.
- A cut removes a nonempty set of distinct cells from one live piece simultaneously. Validate all coordinates against that piece before removing anything. Duplicate, stale or mixed-piece coordinates invalidate the entire move. Recompute the resulting components from the remaining cells. Cutting a piece need not disconnect it.
- **Live game policy.** Keep the [Cut button](../frontend/src/pages/GamePage.tsx) rule that a new player cut must leave at least one cell. Removing every cell is mathematically valid with one distinct label per cell. Accept it in a historical construction if all other evidence checks out. Record that distinction explicitly. The [state reducer](../frontend/src/state/gameSlice.ts) rejects a whole-piece cut. Offline recovery can preserve its final cell as a leaf.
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

## Live action protocol v2

The payload contains `m`, `n`, `achieved_rank` and `cut_sequence` with optional [fork metadata](ATTRIBUTION.md#which-results-count). The session supplies the actor. A submitted `solver_name` is invalid. The dimensions are strict integer side lengths from 1 through 100. Coordinates are zero-based integer pairs. A complete 1×1 game has no actions and scores 1. The top-level list is chronological. All keys in each action below are required, with no extras.

| Action            | Required fields        | Interpretation                                                                                                      |
| ----------------- | ---------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Cut (`c`)         | `t`, `v`               | Simultaneously cut these distinct live cells from one piece. Leave at least one cell.                               |
| Saved shape (`v`) | `t`, `v`, `r`, `proof` | The whole child, local score and an inline list of plain cuts in board coordinates. Nested shortcuts are forbidden. |
| Mirror (`i`)      | `t`, `v`, `image`      | Each discarded cell maps by position to a distinct cell of one other live piece. The image covers that piece.       |
| Subset (`s`)      | `t`, `v`, `image`      | Same correspondence, with a proper subset of the retained piece as the image.                                       |

The following 7×1 game scores 3. The cut creates two three-cell paths. The left path mirrors the right, and the saved middle cut finishes the right path. No later dictionary lookup is needed to verify this log.

```json
[
  { "t": "c", "v": [[3, 0]] },
  {
    "t": "i",
    "v": [
      [0, 0],
      [1, 0],
      [2, 0]
    ],
    "image": [
      [6, 0],
      [5, 0],
      [4, 0]
    ]
  },
  {
    "t": "v",
    "v": [
      [4, 0],
      [5, 0],
      [6, 0]
    ],
    "r": 2,
    "proof": [{ "t": "c", "v": [[5, 0]] }]
  }
]
```

**Saved cuts.** The shape endpoint checks the stored construction and projects it back onto the requested coordinates. The client includes that snapshot in its history. The server independently checks it again and attaches the child forest under the actual parent. A player can supply a mathematically correct construction directly. Identifying its original author or an assistance source requires separate provenance. The Abacus is an interface indication for proven exactness. It does not introduce a trusted flag into the wire format.

**Copies.** Check one translation and a grid rotation or reflection for the entire correspondence. Reject self-reference and a higher inherited cost on the discarded piece. A removed target cannot later serve as a representative. Resolve the dependency list in reverse so chains always end in checked cuts. The shallowest source cell in a connected image is unique because original edges join comparable vertices in the source forest. Remove that cell and repeat on each remaining component. This implements the restricted ranking as plain cuts, dropping unused levels independently per branch. No source path gets longer. Reattach under the target's own parent, then check every original edge and the total height independently. Batch Subset removals are recorded smallest first.

**Storage.** Validate before transposing. For `m < n` transpose targets, images and embedded cuts together. Preserve the assisted actions for playback. Derive standalone dictionary entries from plain cuts and local subtree heights. The grid and its discoveries commit together. The API also commits useful discoveries when the personal record stays unchanged. A tie can restore missing evidence without changing credit. Both writers retain [one replay per personal grid best and one proof per global shape best](HISTORY_RECOVERY.md#rules-for-ongoing-writes).

**Resource limits.** At most one outer action per cell. A shared budget permits 2,000,000 component-cell visits across cuts, embedded proofs and projected pieces. Exceeding it rejects the run before publication. This can reject an unusually long valid game. The optional discovery pass retains at most 50,000 cells of intermediate geometry in chronological order, including the root of any nonsingleton board. Shapes that do not fit are skipped without changing the root proof. Revisit these limits using measured large-board workloads in Phase 4.

**Deployment.** Update the web client, API and AlphaWolf together. Replay links require a current-rule run ID. Name-only links cannot load archive data. Only the main replay supports forks. A deep dive always uses its embedded proof.

## Verification and compatibility

The pure Python core owns the decision. The API, imports, maintenance jobs and AlphaWolf supply evidence and persist the result. Keep an independent checker outside the production scoring path. A valid construction can be checked without knowing the optimum.

| Outcome      | Meaning                                                                                  | Example                                                   |
| ------------ | ---------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| Valid        | Complete, independently checked construction with a matching claimed score when supplied | `diagonal` on 2×2 scores 3                                |
| Incomplete   | Legal prefix still has work to do                                                        | `unfinished` leaves three cells connected                 |
| Invalid      | A rule or claim is contradicted                                                          | `absent-vertex` cuts the same cell twice                  |
| Unverifiable | Required evidence or a supported historical interpretation is unavailable                | `saved-path` records a rank without a pinned construction |

Only a valid result can enter verified records. Return the failing step and reason where applicable. Persist neither a placeholder score nor partial discoveries on failure. Distinguish a temporarily unavailable evidence store from a missing revision so the caller can retry. Preserve original history and keep any repaired version separately.

The [stored profile](../core_engine/core_engine/profile.py) `howl-1` identifies scoring v1, live actions v2, coordinates v1 and bound catalog v1. Allocate a new identifier whenever one of those versions changes. Keep previous mappings immutable.

1. **Scoring rules** specify component transitions, terminal costs and the applicable game or historical profile.
2. **Action protocol** specifies exact fields and types. New submissions must reject unknown, ambiguous and malformed actions. Legacy conversion is separate and must retain the original input. For example, `legacy-singletons` contains redundant final actions. Verify the targets really were completed singletons before omitting those actions. Recompute the construction from the middle cut alone.
3. **Coordinate convention** defines board orientation, shape normalization and inverse transforms. Under the existing storage convention, transpose `m < n` boards and every coordinate together. Replay the canonical board and its transformed actions together.
4. **Bound catalog** identifies the reviewed theorem or exact computation and applicable graph family. Changing a bound can change an optimality claim without changing the historical achieved score.

A verifier must be able to reproduce the original decision even after a dictionary improvement. A recheck under newer rules creates a new decision. The compact legacy actions `v`, `i` and `s` alone do not identify their evidence. Never silently substitute the latest best row.

## Running the independent checks

The [cut verifier](../core_engine/core_engine/cut_verifier.py) checks compact `c` actions on a rectangle or a supplied set of occupied cells. The caller supplies the original geometry from a trusted source. Use it before any permissive normalization, which could discard invalid actions. Small dictionary decisions now use this checker. The submission verifier uses the same component walker and adds the evidence checks above.

From the repository root with the development environment active, run the focused suite.

```bash
python -m pytest -q tests/test_scoring_rules.py tests/test_certificate.py \
  tests/test_cut_verifier.py tests/test_small_rankings.py tests/test_seed_evidence.py
```

A complete construction returns its score and a read-only parent map. This example certifies the middle cut on a path.

```python
from core_engine.cut_verifier import verify_grid_cuts

result = verify_grid_cuts(3, 1, [{"t": "c", "v": [[1, 0]]}], claimed_score=2)
assert result.parents == {(1, 0): None, (0, 0): (1, 0), (2, 0): (1, 0)}
```

The default rejects removing a whole piece. A trusted historical adapter may explicitly set `allow_full_cut=True` for a nonsingleton piece. Cutting all but one gives the same cost as removing the entire piece. Never let a submission choose this switch. The raw verifier takes no legacy aliases or implicit conversions. Unsupported shortcuts raise `MissingEvidence`. A legal prefix raises `IncompleteReplay`. An illegal cut or score mismatch raises `InvalidReplay`. An invalid forest raises `InvalidCertificate` and warrants investigation of the producer.

The verifier turns each cut into a chain ordered by coordinates. Each remaining component hangs from the last cell in that chain. The [checker](../core_engine/core_engine/certificate.py) independently reconstructs all horizontal and vertical edges from the supplied cells and rejects any edge whose endpoints are incomparable in the forest. Iterative traversal checks coverage, parents, cycles and depth. Assign a cell at depth `d` the label `height + 1 - d`, with roots at depth one. Distinct cells at the same depth lie in separate subtrees. Any grid path between them must pass through a shallower ancestor because no edge can cross between incomparable subtrees. This establishes a valid ranking of the stated height.

The checker takes linear time and memory in the number of cells. The current producer can revisit a large remaining component at every cut. A long history can therefore take quadratic time. Measure and bound that work before connecting it to a public endpoint.

The [small exact oracle](../tests/test_small_rankings.py) tries every possible highest cell for each connected shape. Deleting it leaves independent components with one fewer available level. Conversely a new highest label joins any such solutions. Minimizing over all choices gives the optimum. The tests rebuild witnesses and compare the resulting parents on every nonempty subset of the 3×3 and 4×4 boards. They also check the empty forest, compare the 3×3 results with the seed generator, and test the existing Python bounds for rectangles through 4×4. The [rectangle catalog](GRID_BOUNDS.md) covers the full supported range and records the independent 4×5 and 4×6 checks.

## Seed evidence

The [seed tests](../tests/test_seed_evidence.py) load the tracked SQL into disposable in-memory SQLite. They check the stored keys and geometry, reconstruct all 2,221 cut histories and check the claimed ranks. A connected shape with at least two cells has rank 2 exactly when it is a star, including a single edge. Deleting the unique highest cell must leave only isolated vertices. Conversely a center adjacent to all others suffices on a triangle-free grid. The five rank-2 entries meet this test. The other 2,216 entries have constructions of height 3 and cannot use only two labels.

To test completeness, include the singleton separately and expand each representative by every possible neighboring cell. Compare exact coordinates under translation, rotation and reflection, independently of dictionary hashes. For an absent extension, try every possible highest cell. The remainder would have to be a union of stars and isolated vertices. This holds precisely when no two adjacent remaining vertices both have degree at least two. Every absent extension fails that test.

This finite check suffices for connected shapes. Any connected shape can be grown one cell at a time along a spanning tree. Restricting its ranking to a prefix preserves validity. The first missing connected shape of rank at most 3 would therefore appear among the tested extensions.

The tracked file covers the stated family. A runtime miss can still reflect a partial import, stale cache, unavailable store or different geometry. A rank-4 claim still needs a checked construction and a reason to exclude smaller ranks on that exact shape. See the [MATH-01 regression](BACKLOG.md#math-01).

## Small shape optimality

The [small-rank solver](../core_engine/core_engine/small_rank.py) computes the smaller of four and the exact rank for a connected grid shape. For a singleton it returns 1. For a star with an edge it returns 2. Otherwise try removing each possible highest cell. If all remaining pieces are stars or singletons, the construction needs three levels. If every choice fails, the rank is at least four. Four is only a lower bound until a complete construction of height four is independently checked.

One removed cell can touch at most four remaining components. A star in a grid has at most five cells. Therefore a connected shape with rank at most 3 has at most `1 + 4 × 5 = 21` cells. The analogous limit for rank 4 is 85 cells. These bounds keep small-rank decisions independent of the total dictionary size. The [exhaustive tests](../tests/test_small_rankings.py) compare the result with the exact oracle on all connected 3×3 and 4×4 subsets.

The [evidence policy](../core_engine/core_engine/optimality.py) requires a canonical key, exact geometry and a verified replay of that shape in isolation. Search and the shape API also compare the requested geometry. A row flag or lookup miss has no authority. The API and AlphaWolf apply the same policy to new dictionary entries. Read checks protect against stale historical flags without changing the database.

| Outcome         | Meaning                                                                        | Use                                                                             |
| --------------- | ------------------------------------------------------------------------------ | ------------------------------------------------------------------------------- |
| `EXACT`         | The checked construction meets the lower bound.                                | Eligible for the Abacus and exact search pruning.                               |
| `RECONSTRUCTED` | Independent recovery supplies a checked construction matching the lower bound. | Same mathematical guarantee. Keep the original history separate.                |
| `UPPER_BOUND`   | A checked construction supplies an upper bound. Optimality is unproven.        | Retain the achieved score without an optimality claim.                          |
| `UNVERIFIED`    | Missing geometry, missing evidence, unsupported moves or inconsistent claims.  | Withhold from small-shape reuse and pruning. Preserve existing rows for review. |
| `PROVISIONAL`   | The small classifier cannot verify a larger score.                             | Require a separate construction check before lookup or reuse.                   |

The default cut verifier still rejects shortcuts. The small dictionary adapter can consume one historical terminal marker per completed singleton. For a saved **proper child** of a height-four construction, at most three levels remain. Require the exact live child and construct its ranking directly from its cells. Check the submitted rank, verify those new plain cuts, attach the resulting tree under its real ancestors, then check the whole forest. This proves a score without asserting which original dictionary revision was used. Missing mirror or subset dependencies on live pieces remain unresolved.

Some historical rows use coordinates from the original board. On read only, retry with one transform when the union of all action coordinates exactly identifies the stored geometry under translation, rotation or reflection. Reject duplicate cells and partial matches. Recheck the entire transformed history, including every child. This compatibility step cannot authorize an arbitrary coordinate change on a new submission.

## Historical inventory

Run the following command against a separate SQLite snapshot. The former blanket promotion command now opens an explicit file read-only. It ignores the deployment database URL and reports only aggregate counts for ranks through four and any higher flagged records.

```bash
python -m backend.scripts.migrate_rank4_induction .howl/example-snapshot/howl.db
```

The Phase 0 snapshot matched its original checksum before and after the rehearsal. These counts describe that snapshot only.

| Stored flag | Exact | Reconstructed | Unverified | Total |
| ----------- | ----: | ------------: | ---------: | ----: |
| Set         | 2,223 |           830 |         39 | 3,092 |
| Clear       |     4 |             6 |          3 |    13 |

Of the 830 reconstructed flagged records, 194 worked in the stored frame and 636 required a single coordinate transformation. Five of the 39 unresolved flagged records lacked geometry. A missing proof is not evidence that the score is wrong. The inventory changes no records or credit. Preserve the remaining histories until their dependencies and coordinate frames can be established. Larger unflagged records are outside the inventory.

## Whole-snapshot rehearsal

For the follow-up reconstruction and board comparisons, see [Phase 1.5](HISTORY_RECOVERY.md). The earlier counts below describe the initial verification pass.

On 21 December 2026 the read-only [history audit](../backend/scripts/sanitize_db.py) reported the following outcomes on the Phase 0 SQLite snapshot. A separate restore produced identical counts. The snapshot still matched its manifest and the restored database checksum stayed unchanged during verification.

| Scope             | Verified constructions | Unverifiable | Incomplete | Invalid |  Total |
| ----------------- | ---------------------: | -----------: | ---------: | ------: | -----: |
| Full grids        |                     23 |          545 |          0 |       0 |    568 |
| Standalone shapes |                  6,534 |        6,557 |          0 |       0 | 13,091 |

For grids, 355 stopped at a missing saved construction and 190 at a missing representative image. These are first blocking reasons. Additional problems may exist beyond those points. An unresolved history says nothing about whether the original score was achievable. Shape recovery accepts one rigid change of frame only if the historical action cells cover the exact canonical geometry without overlaps. Missing or ambiguous frames stay unresolved. The separate small-rank inventory above asks whether optimality is provable, a stricter question than whether a score is achievable.

```bash
python -m backend.scripts.sanitize_db .howl/example-snapshot/howl.db
python -m pytest -q tests/test_submission.py tests/test_history.py tests/test_snapshot.py
```

The audit requires an explicit SQLite file. It reports aggregate results and has no deletion mode. A production transition still needs review of unresolved dependencies, comparisons of standings and tested rollback. No data migration accompanies this protocol change.
