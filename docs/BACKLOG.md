# HOWL backlog

18 December 2026 · [Roadmap](ROADMAP.md) · [Environment and measurements](PHASE_0.md)

P0 means address before treating records or permissions as trustworthy. P1 affects decisions or a primary journey. P2 needs measurement or has a workaround. Evidence below comes from the working tree based on `7d79464`, Python 3.14.2, local SQLite and Node 26.13.1 on Darwin arm64. Frequency describes the stated input, never a count of affected users. Reproduce on disposable data only. Keep the fixture and link the passing regression when closing an item.

## Mathematical incidents

### MATH-01

**Resolved for small dictionary records · Phase 1.** On a three-cell path the middle cut scores 2. Cutting from one end twice scores 3. AlphaWolf previously marked the second construction optimal on an empty tablebase because its score was at most 4. A complete seed already held the better solution and masked the bug.

The [API](../backend/services/subgraph_service.py) and [AlphaWolf](../alphawolf/db/tablebase.py) now require [matching evidence](SCORING_RULES.md#small-shape-optimality). The [regression](../tests/test_optimality.py) runs without an expected failure. It exercises both writers, both insertion orders and empty, partial and seeded databases. Equal scores can repair missing evidence while retaining attribution. Search no longer prunes solely because a rank is at most 3 or assumes a lookup miss proves a lower bound.

**Historical follow-up.** The [inventory](SCORING_RULES.md#historical-inventory) found 39 flagged rows that still need evidence. Keep these out of optimality decisions. No original data was rewritten. Verify the unresolved shortcuts and coordinates individually before considering a repair. Full-grid scoring and larger provisional records remain under MATH-02.

### MATH-02

**New submissions covered · historical transition pending.** Legacy playback treats saved scores as given and can ignore unsolved branches. The API and AlphaWolf now require [inline cuts and verified mappings](SCORING_RULES.md#live-action-protocol-v2). Tests cover transposition, unsupported, partial and circular evidence, inherited costs, recovery and rollback of both tables.

**P0 · Historical review.** The [recovery rehearsal](HISTORY_RECOVERY.md) reproduced 511 of 568 grid scores. Keep 57 grids and 22 standalone shapes unresolved. Review the 17 changed and 11 withheld board bests before any live import. Preserve original aliases and logs independently of research reconstructions.

### MATH-03

**Resolved for supported rectangles · Phase 1.** The independent optimum is 8 for both 4×5 and 4×6. The old bound dropped to 7 on 4×6. [Catalog 1](GRID_BOUNDS.md) corrects 120 weak bounds, including that example. Tests compare all 5,050 rectangles and their transposes. AlphaWolf imports the core function and the matrix consumes its generated output. Validating actual stored scores remains part of MATH-02.

## Reliability and attribution

| ID        | Priority and evidence                    | Minimal check, expected outcome and impact                                                                                         | Closing regression                                                                                                                                                                                                                                                              |
| --------- | ---------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ACCESS-01 | P0 · Local regression covered, Phase 1.4 | [Role checks](ATTRIBUTION.md#permissions) protect issue reporting, edits and deletion.                                             | [Permission tests](../backend/tests/test_identity.py) cover anonymous requests and every role. Confirm deployed origins and proxy configuration before rollout.                                                                                                                 |
| DATA-01   | P1 · SQLite covered, PostgreSQL pending  | Both writers commit a verified run and its discoveries together.                                                                   | [API rollback](../backend/tests/test_submissions.py) and [AlphaWolf rollback](../alphawolf/tests/test_replay_gatekeeper.py) use isolated SQLite. Confirm the PostgreSQL 17 [concurrency tests](../backend/tests/test_publication.py) in CI and rehearse restoration in staging. |
| CREDIT-01 | P1 · Local regression covered, Phase 1.4 | [Standings](ATTRIBUTION.md#which-results-count) credit every eligible tied solver. The research matrix selects one representative. | [Credit tests](../backend/tests/test_credit.py) cover orientation, ties, guest expiry, rename, review and ancestry.                                                                                                                                                             |
| AI-01     | P1 · Partially resolved, Phase 1.6       | The [benchmark](INTEGRITY.md#alphawolf-benchmark) now verifies results, labels played moves and replays both models for promotion. | Instrument search expansions and neural evaluations independently. Exercise an equal-rank promotion with known counts and test rollback.                                                                                                                                        |

## Player experience and design

| ID    | Priority and evidence                  | Reproduction and impact                                                                                                                                                                 | Acceptance                                                                                                                                                                        |
| ----- | -------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| UI-01 | P1 · Logic fixed, visual check pending | A [shape hint](../frontend/src/api/api.ts) without evidence keeps its duplicate key and has no score. [Unit tests](../frontend/tests/unit.mjs) cover missing proofs and unusable ranks. | Mount with all misses, one hit, a delayed response and a reset. Offer a shortcut only for a usable result on a current piece.                                                     |
| UI-02 | P1 · Hosted Chromium, Phase 2          | At 390 px the [full-page capture](https://github.com/benni-kr/howl/pull/44) measured 417 px wide. The canvas fits.                                                                      | Test long aliases and require the header, sidebar and document to fit the viewport.                                                                                               |
| UI-03 | P2 · Offline fixture, Phase 2          | Both screenshot sizes show a solid square in place of the logo.                                                                                                                         | Compare the SVG mask with the production build and confirm the wolf renders at both sizes.                                                                                        |
| UX-01 | P1 · Open evidence, Phase 0            | Run the [journeys](PHASE_0.md#browser-and-device-checks) on desktop and a real phone. Focus, touch targets, completion feedback and replay recovery remain unmeasured.                  | Review both recordings and the first CI visual artifacts. File each defect with device, revision, smallest board, observed frequency, impact, expected behavior and a regression. |
| UX-02 | P2 · Design research, Phase 3          | Ask a first-time player to explain which branch determined the score after `bank-swap`. Current comprehension is unknown.                                                               | Compare the existing experience with a branch explanation. Record comprehension, task success and reduced-motion behavior before adopting a design.                               |

## Performance

| ID           | Evidence                                                                                                                                   | Next experiment                                                                                                                                                                                    |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| PERF-01 · P1 | Measured 100×100 local split p95 of 24.81 ms and in-process shape request p95 of 23.51 ms in [the reference run](PHASE_0.md#measurements). | Repeat under controlled load. Profile the actual cut from input to next paint and separate graph operations, Redux, layout, rendering and asynchronous requests. Include a large fragmented board. |
| PERF-02 · P2 | Vite reports 480.32 kB gzip for the main JavaScript chunk.                                                                                 | Trace startup and route use on a constrained connection. Compare cold and warm starts before deciding how to split code.                                                                           |
| PERF-03 · P2 | Hypotheses only. Repeated geometry conversion, replay snapshots, shape payload size and remote database latency may contribute to stalls.  | Capture allocation, bytes, query counts and p50/p95 spans on a disposable deployment. Reuse identical boards and seeds, then change one factor per experiment.                                     |

## Phase 0 checks to retain

The package import collision, shared test writes, missing frontend checks, stale migration import and import-time seed generation have local regressions. Keep both collection orders, the read-only tablebase test, recovery drill, maintenance tests and repeated benchmarks in CI. The first hosted run, desktop and physical-device observations are still outstanding. Schedule a separate PostgreSQL recovery drill before changing a hosted schema.
