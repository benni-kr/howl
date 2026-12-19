# HOWL backlog

18 December 2026 · [Roadmap](ROADMAP.md) · [Environment and measurements](PHASE_0.md)

P0 means address before treating records or permissions as trustworthy. P1 affects decisions or a primary journey. P2 needs measurement or has a workaround. Evidence below comes from the working tree based on `7d79464`, Python 3.14.2, local SQLite and Node 26.13.1 on Darwin arm64. Frequency describes the stated input, never a count of affected users. Reproduce on disposable data only. Keep the fixture and link the passing regression when closing an item.

## Mathematical incidents

### MATH-01

**P0 · AlphaWolf on an incomplete tablebase · Phase 1.** A better witness disproves an optimality flag.

1. Run `python -m pytest -q -rx tests/test_optimality.py`. Each writer starts from an empty schema.
2. On the 3×1 path, cut the middle vertex. The two remaining singletons give rank 2. Starting at the end and then cutting the center gives rank 3.
3. Save only the second replay via each writer. Both record rank 3. The [API service](../backend/services/subgraph_service.py) stores `is_optimal=false`. [AlphaWolf](../alphawolf/db/tablebase.py) stores `true` for the new row because the rank is at most 4.

A rank-3 solution cannot be optimal on this path. This is deterministic for the empty-table fixture. A false flag can propagate to players and search. Database-wide prevalence is unknown. The [regression](../tests/test_optimality.py) reports an expected failure only for the reproduced AlphaWolf outcome. Remove that exception when fixed.

**Acceptance.** Use a single evidence rule for both writers, seed imports and rank-4 maintenance. Test an empty dictionary, an incomplete seed, both insertion orders and an improved existing record. Rehearse a non-destructive inventory of existing flags before any repair. Preserve historical solutions and original attribution.

**Seeded control, 18 December 2026.** The tracked SQL seed contains five rank-2 and 2,216 rank-3 entries. All 2,221 match the private Phase 0 snapshot by key, geometry and rank. The snapshot also contains a singleton. On a seeded disposable database the three-cell example retained rank 2. The empty-table failure demonstrates reliance on an unchecked prerequisite. It does not show a corrupted row in the snapshot.

The rank-4 inference requires complete, correct coverage of all smaller ranks for the supported graph family, separate singleton handling, an exact geometry match and a verified construction. Establish seed identity and coverage before relying on a miss. Test incomplete seeds and incorrect geometry alongside the seeded control. Record the evidence version with the resulting claim.

### MATH-02

**P0 · Replay evidence gap · Phase 1.** Run the `saved-path`, `mirror` and `subset` cases from [the shared examples](../fixtures/replays.json) without any database. They each return 3. [The replay engine](../core_engine/core_engine/replay_engine.py) uses a supplied rank for a saved shape and assigns zero to an ignored branch. It can select a branch from one vertex when the whole shape differs. This behavior applies whenever those paths are taken. A matching final number alone cannot justify the dependencies or an extracted subtree.

**Acceptance.** Keep historical playback available. Require a verified revision and exact geometry for saved shapes, a valid mapping and inherited cost for ignored ones. Test missing, partial and circular evidence and a banked representative with different inherited cost. Unresolved results stay out of trusted records and training. Re-run the recovery drill with the same evidence resolver.

### MATH-03

**P1 · Confirmed weaker bound · Phase 1.** Compare 4×5 and 4×6 in [the reference bounds](../alphawolf/bounds.py) and [the matrix](../frontend/src/components/leaderboard-page/MatrixView.tsx). The raw bound falls from 8 to 7 despite containment. Among 5,050 rectangles with sides through 100 the Python scan reproduced 120 weaker bounds. This can inflate the displayed gap and misdirect training. These counts describe the formulas, not corrupt records.

**Acceptance.** Review the domain of every theorem first. Independently solve the two examples. For every rectangle compare to the best reviewed bound of any contained rectangle in both orientations. Include the transposes and make the UI and training use the same reviewed data. See [the scan procedure](ROADMAP.md#phase-1).

## Reliability and attribution

| ID        | Priority and evidence                            | Minimal check, expected outcome and impact                                                                                                                                                                                                                                                                 | Closing regression                                                                                                                                                                     |
| --------- | ------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ACCESS-01 | P0 · Source review, Phase 1                      | Compare [issue routes](../backend/routes/issues.py) with [game routes](../backend/routes/game.py) and [router registration](../backend/main.py). The issue handlers lack the token dependency used by game routes. This applies to every issue operation in the app. Deployed access controls are unknown. | Define read, report, edit and delete permissions. Use a disposable client to check each role including anonymous. A rejected operation must leave storage and notifications unchanged. |
| DATA-01   | P1 · Source review, Phase 1                      | [AlphaWolf](../alphawolf/db/tablebase.py) commits shapes individually before saving the grid. A late write failure may leave partial results. The risk exists for each multi-write run, with no measured incident count.                                                                                   | Inject a failure after the first shape on a temporary database. Require atomic publication or an explicit recoverable pending state. Test retry and concurrent improvements.           |
| CREDIT-01 | P1 · Reproduced, Phase 2                         | Insert two 2×2 diagonal scores of 3 for distinct aliases at different times. [Top solvers](../backend/routes/leaderboard.py) promises all ties yet returns first-place counts of 1 and 0, consistently favoring the earlier row.                                                                           | Agree on credit and first-discovery policy. Test tied rows, swapped dimensions, equal timestamps and a later improvement across the grid, matrix and standings.                        |
| AI-01     | P1 · Source review, before promotion experiments | [The evaluation worker](../alphawolf/benchmark.py) returns `len(traj)` for every board. The aggregate labels played moves as expanded nodes and uses the number to break ties. One move can involve many expansions.                                                                                       | Count moves, expansions and neural evaluations independently. Exercise an equal-rank promotion with known counts, invalidate incompatible caches and test rollback.                    |

## Player experience and design

| ID    | Priority and evidence                      | Reproduction and impact                                                                                                                                                                                                                                                        | Acceptance                                                                                                                                                                        |
| ----- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| UI-01 | P1 · Logic confirmed, visual check pending | After a cut, supply one missing shape with a hash and null rank. [GamePage](../frontend/src/pages/GamePage.tsx) converts it to `999999` and tests for a non-null rank. This makes the availability test true for every such miss. Check whether a misleading Wand tip appears. | Mount with all misses, one hit, a delayed response and a reset. Offer a shortcut only for a usable result on a current piece.                                                     |
| UX-01 | P1 · Open evidence, Phase 0                | Run the [journeys](PHASE_0.md#browser-and-device-checks) on desktop and a real phone. Focus, touch targets, completion feedback and replay recovery remain unmeasured.                                                                                                         | Review both recordings and the first CI visual artifacts. File each defect with device, revision, smallest board, observed frequency, impact, expected behavior and a regression. |
| UX-02 | P2 · Design research, Phase 3              | Ask a first-time player to explain which branch determined the score after `bank-swap`. Current comprehension is unknown.                                                                                                                                                      | Compare the existing experience with a branch explanation. Record comprehension, task success and reduced-motion behavior before adopting a design.                               |

## Performance

| ID           | Evidence                                                                                                                                   | Next experiment                                                                                                                                                                                    |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| PERF-01 · P1 | Measured 100×100 local split p95 of 24.81 ms and in-process shape request p95 of 23.51 ms in [the reference run](PHASE_0.md#measurements). | Repeat under controlled load. Profile the actual cut from input to next paint and separate graph operations, Redux, layout, rendering and asynchronous requests. Include a large fragmented board. |
| PERF-02 · P2 | Vite reports 480.32 kB gzip for the main JavaScript chunk.                                                                                 | Trace startup and route use on a constrained connection. Compare cold and warm starts before deciding how to split code.                                                                           |
| PERF-03 · P2 | Hypotheses only. Repeated geometry conversion, replay snapshots, shape payload size and remote database latency may contribute to stalls.  | Capture allocation, bytes, query counts and p50/p95 spans on a disposable deployment. Reuse identical boards and seeds, then change one factor per experiment.                                     |

## Phase 0 checks to retain

The package import collision, shared test writes, missing frontend checks, stale migration import and import-time seed generation have local regressions. Keep both collection orders, the read-only tablebase test, recovery drill, maintenance tests and repeated benchmarks in CI. The first hosted run, desktop and physical-device observations are still outstanding. Schedule a separate PostgreSQL recovery drill before changing a hosted schema.
