# Rectangle lower bounds

**Catalog 1 · 19 December 2026.** The [core function](../core_engine/core_engine/grid_bounds.py) owns the lower bound for full orthogonal rectangular grids with integer sides from 1 through 100. AlphaWolf imports it directly. The leaderboard reads [generated data](../frontend/src/utils/gridBounds.json). Keep the version independent of the action format, canonicalization and scoring rules.

A lower bound says how many levels **every** ranking needs. A verified construction of the same height establishes optimality. A stored score by itself cannot. A positive gap can reflect a weak bound. The matrix flags impossible scores with an exclamation mark. Training falls back to a constructive bisection target if the record is impossible and excludes impossible results from mastery counts. A plausible target still needs its own evidence to become a verified result.

## Sources and domains

Write `m ≤ n` after sorting the sides. Write `R` for the optimum and `L` for the published lower bound. Sort again after each reduction. All arithmetic is integral.

| Rectangle     | Candidate             | Justification                                                                                                                                                                                                           |
| ------------- | --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1×n           | Bit length of n       | A path of height h has at most 2^h − 1 vertices by splitting at its highest vertex. Median removal attains this limit.                                                                                                  |
| 2×2, 3×3, 4×4 | 3, 5, 7 respectively  | [Exhaustive single-vertex elimination and checked witnesses](../tests/test_small_rankings.py).                                                                                                                          |
| 2×n, n ≥ 3    | `2 + L(2, ⌈(n−2)/2⌉)` | Ladder separation argument below.                                                                                                                                                                                       |
| 3×n, n ≥ 4    | `3 + L(3, ⌈(n−3)/2⌉)` | [Alpert, Rank numbers of grid graphs](https://doi.org/10.1016/j.disc.2010.07.022), recurrence as reported in [Chen, section 2](https://arxiv.org/pdf/1208.1814#page=2). The smaller increment is safe in both branches. |
| 4×5           | 8                     | [Exhaustive elimination and a checked construction](../tests/test_grid_bounds.py), consistent with [Chen, Appendix A](https://arxiv.org/pdf/1208.1814).                                                                 |
| 4×n, n ≥ 6    | `4 + L(4, ⌈(n−4)/2⌉)` | [Chen, Lemma 4](https://arxiv.org/pdf/1208.1814#page=3), using only the lower inequality.                                                                                                                               |
| m ≥ 5         | `⌈(15m−25)/9⌉`        | [Chen, section 5, Corollary 1](https://arxiv.org/pdf/1208.1814), applied to the contained m×m square.                                                                                                                   |

**Ladder separation.** Remove successive unique highest vertices until the graph first disconnects. If it never disconnects the ranking uses all 2n levels, enough for the bound. Otherwise the deleted set contains two vertices in a single column or diagonally opposite vertices in adjacent columns. Without such a pair every column is nonempty and connected and every consecutive pair of columns shares a surviving row. The graph would still be connected.

That pair leaves an untouched strip of length at least `⌈(n−2)/2⌉` on one side before considering other deletions. If k vertices were removed, at most k−2 additional deletions affect the strip. Each can reduce its rank by at most one, since a deleted vertex can be restored with a new highest label. Adding the k removed levels proves the stated inequality. This argument avoids relying on the rounding convention in the ladder formula printed in Chen's summary.

**Containment.** Restricting a ranking to a subgraph preserves the ranking condition. Each rectangle therefore inherits the largest applicable bound of every smaller rectangle it contains. The two immediate predecessors, dropping one row or one column, cover all proper subrectangles by induction. On a square they coincide after rotation. All recursive calls strictly reduce area.

## Reproduction and change control

From the repository root with the development environment active, run the following.

```bash
python -m tools.grid_bounds
python -m pytest -q tests/test_grid_bounds.py tests/test_small_rankings.py alphawolf/tests/test_bounds.py
npm test --prefix frontend
```

The [generator](../tools/grid_bounds.py) stores `L(m,n)` at `rows[m−1][n−m]`. Tests regenerate in memory, compare the checked-in catalog, check monotonicity and symmetry, and compare every entry to a constructive upper bound. Frontend tests exercise every position in both orientations. When changing a source or domain, document the reason, bump the version, regenerate and inspect the changed rectangles. Never hand-edit the JSON.

Compared with the functions at `bc9794e`, 120 of 5,050 bounds rose by one and the other 4,930 were unchanged. Each new value matched the maximum old bound over every contained rectangle. A separate bit-mask solver enumerates possible highest vertices for 4×5 and 4×6 and finds rank 8 for both. The old 4×6 bound was 7. These counts measure bounds, not solution quality.

On the fixed [Phase 0 workload](PHASE_0.md), two local runs after the small-shape changes returned 4×4 rank 7 in five decisions and 4×5 rank 8 in five decisions. The original 4×5 run had rank 9 in six. Replacing shortcut children with independent exact constructions produced checked plain-cut certificates for both new scores. The 4×5 construction is a regression fixture. This small sample does not establish a general improvement in model strength.
