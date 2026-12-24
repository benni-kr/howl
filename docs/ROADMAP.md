# HOWL development roadmap

Planning baseline · 18 December 2026 · `master` at `7d79464` · AlphaWolf 2.3

**A player should be able to discover a better cut, explain why it works, and give someone else everything needed to check the result years later.** The same standard applies to AlphaWolf. That gives the math, interface, infrastructure and AI a common goal.

This is a proposed sequence of releases. Check a box only when the evidence described in its section exists. Keep the next few changes detailed and revise the later experiments after each release. The observations below concern the repository at the planning baseline. They do not establish the state of any deployed database.

For the immediate work, jump to [the first eight changes](#the-first-eight-changes). For choices that affect players or research claims, see [decisions to make](#decisions-to-make).

## Order of work

| Phase                                 | Main outcome                                          | Why it comes here                                     | Evidence for moving on                                 |
| ------------------------------------- | ----------------------------------------------------- | ----------------------------------------------------- | ------------------------------------------------------ |
| [0. Baseline](#phase-0)               | Safe tests, backups and measurements                  | Changes need a point of comparison                    | Reproducible checks and a tested restore               |
| [0.5. Tooling](#phase-05)             | Consistent local and hosted checks                    | Make failures reproducible before changing the rules  | Both Python runtimes and browser jobs pass             |
| [1. Mathematical integrity](#phase-1) | Independently checkable scores, shortcuts and records | Every later feature depends on the meaning of a score | Every published verified result has checkable evidence |
| [2. Reliability](#phase-2)            | Predictable gameplay, replays and submissions         | Stable behavior makes redesign safer                  | Critical journeys survive interruptions and retries    |
| [3. Design](#phase-3)                 | A distinctive, understandable puzzle experience       | Real interactions define what needs to feel fast      | Players can explain a split and improve a replay       |
| [4. Performance](#phase-4)            | Responsive 100×100 play across the stack              | The redesigned journeys now have measurable costs     | Repeatable timings within agreed budgets               |
| [5. AlphaWolf](#phase-5)              | Better verified rankings per unit of compute          | Reliable evidence and timing make research comparable | A reproducible challenger beats a frozen baseline      |
| [6. Ongoing work](#phase-6)           | Reliable releases and a usable research archive       | Improvements need to survive later changes            | Each release can be reproduced and rolled back         |

Use one primary phase at a time. Start measurement, backups, accessibility checks and regression tests in phase 0. Keep them running throughout. Interrupt the sequence for a credible risk to scores, saved games, data or access control. A serious input freeze also warrants an early fix. Save broad optimization and visual changes for their own phases.

## Phase 0

### Establish a baseline that is safe to repeat

[Phase 0 runbook and results](PHASE_0.md) · [Baseline data](baselines/phase-0.json) · [Issue backlog](BACKLOG.md)

Local checks and the SQLite restore drill passed on 18 December 2026. Browser automation is wired into CI. The first Chromium run and physical-device observations remain open.

- [x] **0.1 · Protect data first.** Map the actual database used by each process. The API defaults to a working-directory-relative SQLite file, also supports PostgreSQL, and AlphaWolf defaults to the backend SQLite file. Record schema, row counts, seed version and checkpoint fingerprints. Test a consistent backup and restore on a disposable instance. Make test, benchmark and training destinations explicit. Keep production credentials and webhooks out of tests.
- [x] **0.2 · Make a clean checkout testable.** Pin compatible Python, Node and development dependencies. Document the shared environment. Run backend and AlphaWolf tests in separate processes immediately. Resolve the `backend/models.py` and `alphawolf/models` import collision using package-qualified imports. Prevent tests from writing project checkpoints or databases. Add frontend unit, browser and visual tests alongside TypeScript and the production build.
- [x] **0.3 · Create a small shared collection of examples.** Give each example a stable ID, board, moves, expected intermediate components, inherited ranks, final score or rejection reason, and source. Include older replay formats, transposed grids, the recent 1×1 ghost-action fix, symmetric and asymmetric pieces, deep branches, bank swaps and incomplete runs. Use synthetic or anonymized data.
- [ ] **0.4 · Capture current behavior.** Record the main player journeys on desktop and a real phone. Time small and large grids, long replays, API requests and database work. Preserve AlphaWolf 2.3 weights, code revision, settings, seeds, hardware and a read-only tablebase snapshot. Mark old scores provisional until independently checked.
- [x] **0.5 · Open a prioritized backlog.** Record steps, expected behavior, observed behavior, impact, frequency, environment, minimal example and the regression test for each confirmed issue. Keep suspected bottlenecks separate from measured ones. Track mathematical incidents separately from visual defects.

**Exit check.** One documented command runs the isolated checks from a fresh checkout. A restore drill recovers an example run and its dependencies. A second run reproduces the score and benchmark inputs without touching live data.

## Phase 0.5

### Make repository checks consistent across development and deployment

[Contribution and branch guide](../CONTRIBUTING.md) · [Verification record](PHASE_0_5.md)

- [x] Run Pyright against the shared Python configuration. Keep Ruff and editor settings in sync.
- [x] Enforce ESLint, TypeScript, Prettier, Markdown linting and workflow validation.
- [x] Test Render's startup command and schema on the deployment interpreter. Detect version drift in CI.
- [x] Establish `integration/pre-alphawolf` from the Phase 0 tip. Review one topic branch at a time through Phase 4. Keep `master` releasable.
- [x] Record the [first green hosted workflows and screenshot review](PHASE_0_5.md#verification-and-remaining-evidence). The real-device journeys in 0.4 still require observed results.

**Exit check.** The local command runs the new checks on a clean checkout. Both Python jobs pass on the hosted runner, and the Chromium artifacts show the expected state. Keep device evidence separate from static analysis.

## Phase 1

### Make every published result defensible

Start with [the problem description](Problem_Description.md), [the replay engine](../core_engine/core_engine/replay_engine.py), [the submission route](../backend/routes/game.py) and [AlphaWolf's tablebase](../alphawolf/db/tablebase.py). Keep the core pure Python. The API and AI can supply evidence and persist results through adapters. Neither needs its own definition of validity.

Review the [scoring rules](SCORING_RULES.md) and [concrete constructions](../tests/test_scoring_rules.py) before changing a write path. Historical playback tests cover the older policy separately.

#### 1.1 · Write the rules before changing the implementation

- [x] **One owner for scoring.** The API, AlphaWolf and [history audit](SCORING_RULES.md#whole-snapshot-rehearsal) share the core verifier. The previous duplicate scorer in `sanitize_db.py` has been retired. Keep independent test oracles.

- [x] Define grid orientation, orthogonal adjacency, connected components, inherited cost, legal cut sets, terminal cases, simultaneous actions and completion. Resolve contradictions in code, documentation and project guidance. For example, cutting every remaining vertex yields a valid but potentially poor ranking if each gets a distinct label. Separately decide whether the game permits that move and how old replays behave.
- [x] Distinguish an **achieved score** (constructive upper bound), a **best verified score** (lowest accepted so far), a **proven lower bound**, an **exact rank** and an **AI estimate**. Require a traceable justification for each exact claim. A training target, missing lookup or small numeric value alone cannot prove optimality.
- [x] Specify the recurrence for a particular cut tree. An empty remainder contributes 0, a singleton contributes 1, disconnected components combine by maximum, and a cut costs its number of distinct vertices plus the largest child score. For example, a cut of 3 leaving scores 4 and 6 costs 9. Improving 4 to 3 leaves the score at 9. Improving 6 to 5 reduces it to 8. See the [learner guide](../frontend/src/pages/DocsPage.tsx), [core tests](../tests/test_scoring_rules.py) and [benchmark regression](../alphawolf/tests/test_benchmark_evidence.py).
- [x] Version the rules, action protocol, canonical coordinates and bound sources separately. Define explicit outcomes for incomplete, invalid, valid and unverifiable historical records. Keep compatibility conversion separate from strict validation of new submissions. Only the offline compatibility scorer retains its historical incomplete sentinel.

#### 1.2 · Build two independent ways to catch mistakes

- [x] Check [plain cut certificates](SCORING_RULES.md#running-the-independent-checks) on rectangles and standalone shapes. Shortcut expansion and write enforcement remain in 1.3.
- [x] Exhaust all 512 subsets of 3×3 and all 65,536 subsets of 4×4 in the regular test run. Compare 3×3 with the independent seed generator.
- [x] Verify the [tracked seed](SCORING_RULES.md#seed-evidence) for connected rank-2 and rank-3 shapes. Keep runtime lookup evidence separate.

- [x] **One versioned source for bounds.** Use the [reviewed catalog](GRID_BOUNDS.md) in AlphaWolf and the leaderboard. Check every supported rectangle and transpose and document each change.
- [x] **Eliminate rank-4 inference from misses.** The [runtime proof](SCORING_RULES.md#small-shape-optimality) checks the construction and rules out ranks 1–3 directly on the same connected cells. Test partial seeds and absent, stale or mismatched records.

1. **Check a proposed ranking at any supported size.** Expand a replay into a certificate, such as a parent for each vertex in an elimination forest. Turn each multi-vertex cut into a deterministic chain above its children. A small independent checker reconstructs the original grid, checks vertex coverage, parents, roots and acyclicity, verifies that each original edge joins an ancestor and descendant, and counts the maximum depth. Compare that depth with the stated score. The checker should have no dependency on replay scoring, the database, or model predictions. See the [PACE treedepth specification](https://pacechallenge.org/2020/td/).
2. **Check the optimum on small graphs.** Build a deliberately simple exact solver in tests using independent graph representation and exhaustive single-vertex removal with memoization. Review the existing [seed generator](../backend/scripts/seed_generator.py) as a second comparison. Include disconnected and empty shapes. A full 4×4 check including witness replay took about ten seconds locally. Require lower bound ≤ exact rank ≤ verified score. Equality is required for claims of optimality.

**Regression covered.** The previous formula dropped from 8 on 4×5 to 7 on 4×6. The [exact checks](../tests/test_grid_bounds.py) establish 8 for both. [Catalog 1](GRID_BOUNDS.md) raises 120 of the 5,050 rectangle bounds through 100×100 by one level.

#### 1.3 · Enforce the rules on every write path

The [live action protocol](SCORING_RULES.md#live-action-protocol-v2) requires pinned cuts or a rigid image. Legacy playback alone is insufficient. Every new submission is a proposed construction until the shared verifier checks all cells and edges.

| Operation              | Evidence required before accepting a new result                                                                                                                                                                 |
| ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cut                    | A nonempty set of distinct in-range vertices in one live component. Recompute the split and cost.                                                                                                               |
| Magic Wand or Abacus   | Exact match to the whole active shape and an immutable verified solution revision. Resolve its score from that evidence and transform the solution back to the board. Reserve the Abacus for proven optimality. |
| Mirror                 | Identify a retained representative, verify the rotation or reflection and translation, then apply its actual solution to the duplicate.                                                                         |
| Subset                 | Check an explicit embedding, restrict the representative's ranking to the target, and account for inherited costs.                                                                                              |
| Finish, fork or import | Resolve all references, reject circular or missing dependencies, cover every original vertex and reconstruct the final score. Recheck a fork from its original grid.                                            |

- [x] For the existing ignore shortcut, require the ignored piece's inherited cost to be no higher than its representative's, or compute and charge the actual expanded contribution. Verify the whole dependency chain. A shortcut across banked branches can preserve a root maximum while leaving a local subtree unjustified. Save an intermediate shape only when its own proof stands alone.
- [x] Keep local fingerprints for transient client state. For persistence, check canonical geometry as well as the hash. Test all eight symmetries, translations, coordinate ordering, rectangular transposition and inverse replay transforms. Preserve canonical byte compatibility or ship a tested migration.
- [x] Share typed verification results across API submissions, AI evaluations, self-play, seed imports and offline recovery. Full submissions carry a `VerifiedCuts` certificate and standalone checks return one directly. Validate input structure and resource limits before expensive work. Reject extra, ambiguous, stale and incomplete actions with a step number and useful reason. Keep unverified attempts out of record tables and training targets.

#### 1.4 · Separate mathematical validity from fair attribution

See [identity, credit and historical records](ATTRIBUTION.md) for decisions and rollout checks. The Phase 1.8 candidate carries forward verified player bests under shared names.

- [x] Keep name-only play easy. Give persistent competitive identities a server-owned ID. Use an open name to resume its standings. Define permissions for player, evaluator and administrator across submissions, replays, issues, imports, moderation and deletion. Check permissions on the server for each operation. Follow the [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html).
- [x] Record provenance independently of display names. Distinguish original runs, assisted runs, forks, AI runs and imported records. Preserve parent and contributor credit. Decide which appear together in research results and competitive standings. A verified decomposition proves score validity. A replay alone cannot establish that a human received no outside assistance.
- [x] Define a policy for ties, shared player names, legacy aliases, duplicate submissions and appeals. Keep valuable verified solutions even if competitive attribution is under review. Consider a separate challenge mode with explicit allowed tools only if players want it.
- [x] Review session lifetime, retired demo links, production secret configuration, allowed origins, webhook transport, request limits and safe public errors. Keep diagnostics private and redact sensitive fields. Test allowed and denied operations with isolated fixtures.

#### 1.5 · Preserve discoveries, then recheck history

See [evidence storage and historical recovery](HISTORY_RECOVERY.md) for reproduction commands, proof requirements and the review queue.

- [x] **Verify both writers.** The API and AlphaWolf share one transactional publication path. Phase 1.7 narrows retention to personal grid bests and global shape bests.
- [x] **Test SQLite concurrency and rollback.** Race competing submissions and both writers. Verify atomic rollback, retries and useful discoveries from weaker runs.
- [x] **Audit and rehearse on copies.** Recheck seed proofs, standalone shapes and historical grids. Rebuild a research preview, compare every board and verify restoration. Preserve all originals. Of 568 grid records, 23 verify directly, 488 have checked reconstructions and 57 remain unresolved.
- [x] **Confirm PostgreSQL parity.** [Rehearsed the full candidate](INTEGRITY.md#release-rehearsal-on-23-december-2026) on local PostgreSQL and ran isolated PostgreSQL 17 tests on GitHub. Hosted role and network checks remain deployment tasks.

#### 1.6 · Automated integrity audit

See the [integrity report](INTEGRITY.md) for reproduction commands, results and deferred checks.

- [x] Compare generated cuts, permutations, saved and copied pieces in both orientations. Check every frame, score, canonical replay and training decision.
- [x] Reject corrupted candidates and exercise deliberate rule errors on disposable source copies. Schedule larger generated runs alongside concurrency checks.
- [x] Check benchmark outcomes before model promotion and require verified run IDs for playback.
- [x] Confirm hosted CI jobs, including PostgreSQL 17 and Chromium on desktop and narrow viewports.

#### 1.7 · Consolidate verified history

- [x] Recheck the [local candidate](CONSOLIDATION.md). Support all 568 current grid scores, 25 additional older attempts and all but one standalone shape in each local source.
- [x] Capture the deployed Supabase scores and compare them with both local sources. Check all personal bests against the [combined review](CONSOLIDATION.md).
- [x] Enforce one personal best per canonical board and one best proof per canonical shape. Retire the duplicate grid cache and archive tables in fresh schemas.
- [x] Rehearse a clean restore on isolated PostgreSQL databases. Confirm race behavior, indexes, public grants and local read performance.

#### 1.8 · Simplify after migration

- [x] Apply [shared player names](ATTRIBUTION.md), separate reserved system identities and exclude SQLite-only test names. Recheck the [final rehearsal](CONSOLIDATION.md), including restored proofs.
- [x] Separate [PostgreSQL and worker SQLite](DATABASES.md), rehearse repeat transfers and retire obsolete in-place migration scripts. Benchmark caches require proof replay and the current rules.
- [x] Verify the release on disposable databases, test backup and rollback, and exercise desktop and narrow browser journeys. Fix the 1×1 review loop and stale record display.
- [x] Carry forward the approved open community report. Verify its attribution, exclude closed reports, and rehearse the import and issue permissions on isolated PostgreSQL.
- [ ] Before deployment, complete [the remaining device and hosting checks](INTEGRITY.md#deferred-checks-before-rollout). Reconcile late submissions and issue changes and approve the verified-only cutover.
- [ ] After a successful switch, retire temporary capture, staging and history recovery tools. Keep the independent verifier, current proof regressions and worker exchange.

**Exit check.** Every trusted grid and reusable subgraph can be rechecked from its own evidence. All writes use the same rules. Generated invalid cases leave no trusted writes. Every exact claim has a reviewed basis. Replayed examples agree across Python, TypeScript and AlphaWolf. Nightly tests exercise generated cuts, permutations, shortcut expansion, symmetries, transpositions and concurrency. Periodically introduce deliberate scoring mistakes in a disposable test run and confirm the suite catches them.

## Phase 2

### Make the game reliable and the code easier to change

Use the same cycle for each journey. Observe it, reduce a failure to a repeatable case, write the failing test, fix the smallest responsible unit and replay the entire journey. Prioritize lost work and incorrect results, then blocked interactions, confusing behavior and cosmetic issues. Allow urgent fixes in any phase.

#### 2.1 · Exercise full player journeys

| Journey           | Cases to exercise                                                                                              | Expected behavior                                             |
| ----------------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| Enter and start   | Name-only entry, expired session, custom sizes, reload, invalid dimensions, new game over a draft              | Clear recovery, valid sizes, no accidental loss               |
| Play and split    | Fast drag, pointer loss, zoom, touch, resize, rapid cut, singleton cleanup, switch bank, undo during animation | Selection stays with its component and one input commits once |
| Use shortcuts     | Duplicate groups, subsets, stale or failed lookup, updates during play, undo and redo a batch                  | Available actions and score previews agree with the verifier  |
| Finish and submit | Slow response, offline completion, repeated tap, retry after timeout, concurrent records                       | Preserve the run and report the server's actual outcome       |
| Explore and fork  | Matrix filters, ties, transpose, replay step 9/10/11, nested dive, jump, back, fork and resume                 | Same board and score at the same step, intact original replay |
| Manage the app    | Palette changes, settings migration, onboarding, docs, issue reports, permission errors, empty states          | Consistent navigation, accessible controls and useful errors  |

#### 2.2 · Remove sources of recurring bugs

- [ ] **Unify grid construction and replay updates.** Reuse the frontend graph builder from `graphUtils.ts` in `useReplayEngine.ts`. Extract the common transition for constructing snapshots and seeking between them. Compare play, linear replay, steps 9/10/11 and a fork against the shared examples. The server still determines whether a result is trusted.
- [ ] **Separate API responsibilities.** Keep HTTP parsing in routes. Put submission policy, transaction ownership and persistence behind explicit interfaces. Exercise retries and atomic failure from the API and a local evaluation.

- [ ] **One transition per action.** The [cut hook](../frontend/src/hooks/useCutExecution.ts) coordinates game changes with fixed delays. Introduce explicit game phases and cancellable presentation effects. A restart, page change or undo must invalidate old callbacks. Re-enabling input must work with animations disabled.
- [ ] **One replay step function.** The [replay hook](../frontend/src/hooks/useReplayEngine.ts) applies actions in separate snapshot and seek loops. Extract one deterministic transition. Reuse it for playback, seeks, deep dives and forks. Compare replay from the beginning with direct seek at every step. Cover the last vertex and whole-component cuts.
- [ ] **One account of each piece.** Use stable component IDs across the active board, recent pieces and bank. Centralize shortcut eligibility and status so hints, buttons and Pixi overlays agree. Model loading, missing, available, proven and failed explicitly. Tie responses to the board revision and discard stale results.
- [ ] **One account of each record.** The [standings policy](ATTRIBUTION.md) counts verified ties and handles exact retries. Surface server-confirmed first place, personal best, tied and unchanged outcomes after submission. Preserve an unsent run until acknowledged. Add versioned drafts with clear resume and discard options.
- [ ] **Simpler boundaries.** Keep state changes in pure functions, UI orchestration in hooks and drawing in Pixi. Split the rendering engine by input, camera, layout, drawing and effects as tests cover each part. Generate or check TypeScript contracts against API schemas. Replace loosely typed action arrays, duplicate graph constructors, stray debug paths and repeated inline styles incrementally. Remove old paths after parity tests pass.

**Exit check.** No known unresolved issue loses progress, changes a score or blocks a primary journey on the supported device matrix. Browser tests cover the table above, including offline and slow responses. Review remaining lower-impact issues and assign a next step. Document state transitions, protocol examples, common failures and how to add a new action.

## Phase 3

### Give HOWL a recognizable character

**Design proposal.** Keep the purple checkerboard, warm cut color and wolf silhouette as starting points. Try an after-dark palette with an ink background, moonlit edges and a warm line through selected tiles. Explore a lighter paper-and-ink version alongside it. Give the grid the most space, use sharp numeric typography, and reserve the strongest color for the next meaningful decision. The wolf can react quietly to a split or a discovery. It should never obscure a tile.

#### 3.1 · Prototype the moment that makes HOWL memorable

- [ ] **Separate player interaction from rendering.** Move input handling out of presentation components where it is shared. Confirm that mouse, touch and keyboard actions drive the same game transitions without introducing a second state store.

Build one playable sequence all the way from a cut to trying again. Test this before redesigning every page.

1. **Before the cut**, selected vertices form a continuous trace where adjacent. The player sees the cost and a preview of the pieces. Preview estimates and known values have visibly different treatments. A challenge setting can hide assistance.
2. **At the split**, the fragments separate from their actual positions. A shared cut cost follows each fragment into its place on the board or in the bank. Short optional tones follow the split. The same information is readable with motion and audio off.
3. **At the finish**, trace the branch or tied branches that determined the result. For the phase 1 example the explanation reads “3 tiles cut + 6 on the deepest branch = 9.” Show how a different cut could matter without promising an improvement.
4. **On replay**, point to a branch to illuminate the corresponding tiles, turn and elimination-tree path. Choose “Try from here” to fork just before that decision. Keep a small comparison with the original attempt.
5. **On a real discovery**, acknowledge the specific contribution. A personal best, new reusable shape, tie, community record and proven optimum each deserve different feedback. Show the previous record and give credit when another player's shape helped.

#### 3.2 · Extend the design to the whole app

- [ ] Compare two art directions on the same board, victory screen and phone layout. Select by legibility, recognizability and how confidently players act. Define typography, spacing, shape, elevation, motion, focus and semantic color tokens shared by CSS and Pixi. Replace mismatched emoji controls with a consistent illustrated family for the Wand, Abacus, Mirror and subset action.
- [ ] Make the first session a short interactive puzzle. Start with a path, show a split, then offer a small grid with two possible strategies. Explain why smaller is better. Let experienced players skip it and revisit it from help.
- [ ] Design the desktop layout around the board, bank and score. On phones, keep primary actions reachable, avoid conflicts between scrolling and drawing, and offer a deliberate way to zoom and inspect tiny cells. Test both orientations, keyboard navigation, focus restoration, equivalent text feedback, contrast, color-independent markers and reduced motion.
- [ ] Turn the matrix into a place to find a puzzle. Distinguish unexplored grids, open gaps, verified bests and proven optima. Offer “Find a grid I can improve”, direct links to interesting runs and a clear route back from each replay. Explain why a positive gap might reflect weak bounds. Align docs, settings, onboarding, empty states and errors with the same language.
- [ ] Run short playtests with new and returning players. Observe the first cut without coaching, ask them to predict which piece matters, then ask them to fork a replay. Record hesitation and wrong turns. Repeat after changes. Keep screenshot comparisons at small and large sizes in every theme.

**Exit check.** A first-time player can explain the objective and complete a small puzzle. A returning player can locate the score-setting decision, fork it and compare outcomes. As a starting target, at least four of five new testers complete the onboarding task without help in two successive rounds. Review accessibility and performance before rolling the design out to other screens.

## Phase 4

### Keep large grids responsive from input through storage

Start from phase 0 traces and repeat them after the redesign. Profile **input → state → graph work → drawing** separately from **shape lookup → network → API → SQL → response**. Time deliberate visual effects separately from compute and interaction lockout. Track slow cases as well as averages.

#### 4.1 · Measure before optimizing

Use fixed 5×5, 20×20, 50×50 and 100×100 boards, long thin rectangles, one large connected shape, a checkerboard cut producing many singletons, many repeated fragments, many distinct irregular pieces and a deep replay. Include 30 undo steps, repeated navigation, resize, a full matrix, cold and warm caches, throttled network and simultaneous submissions. Name the reference laptop, phone, browsers, network and database size in each report.

| Metric                                    | Proposed initial target                                 | How to check                                                                                        |
| ----------------------------------------- | ------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| Pointer or key input to visible selection | p95 ≤ 50 ms desktop, ≤ 100 ms phone                     | Repeated drag and keyboard traces on 100×100                                                        |
| Frame interval while selecting or panning | p95 ≤ 20 ms desktop, ≤ 34 ms phone                      | Frame traces during active input, including a dense selection                                       |
| Commit to usable local split              | p95 ≤ 200 ms desktop, ≤ 400 ms phone                    | Include time until another legal action is accepted, with network unavailable                       |
| Replay seek to correct visible state      | p95 ≤ 200 ms on the reference laptop                    | Random seeks in a fixed long replay, cold start reported separately                                 |
| Batched shape lookup                      | Warm end-to-end p95 ≤ 300 ms for a defined common batch | Record network, server, SQL, bytes and cache hits separately. Report worst-case batches separately. |
| Long-session memory                       | No continuing climb after warm-up                       | Compare retained graphs, listeners, textures and heap after 20 restart and replay cycles            |

These targets are provisional. Calibrate them against the baseline. Record the sample count, median, 95th percentile and worst case. Add budgets for startup, submission, peak memory and transferred bytes once the first profiles exist. Recheck on slower hardware before relaxing any target.

#### 4.2 · Work in measured order

- [ ] **Separate Pixi layout, hit testing, camera and drawing.** Use the measured workloads to decide where to split `PixiEngine.ts`. Preserve selection and screenshots. Compare frame times and memory before accepting the changes.

| Area                | Inspect first                                                                                                                                | Candidate change if confirmed expensive                                                                                                                                |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Board rendering     | Pixi draw calls, geometry uploads, pointer hit tests, resolution and idle frames                                                             | Separate static board from selection, update changed cells, batch draws, simplify detail when zoomed out, budget effects by visible area                               |
| Frontend graph work | String coordinates and rebuilt edges in [local cuts](../frontend/src/utils/graphUtils.ts), repeated containment scans in page and action bar | Compact integer cell IDs, typed buffers, shared analysis per board revision, size and bounding-box filters before exact embedding checks                               |
| Scheduling          | Main-thread stalls and cost of copying data to workers                                                                                       | Offload only proven heavy jobs. Support cancellation and response revision checks. Keep selecting responsive while optional hints compute.                             |
| History and replay  | Array copies, eager snapshots and JSON cloning of entire trees                                                                               | Immutable shared data, move deltas, bounded lazy checkpoints and incremental tree updates. Verify every seek against linear replay.                                    |
| Startup and matrix  | Bundle composition, formula evaluator, offscreen matrix cells and scrolling                                                                  | Split routes, defer custom formula code, render visible ranges and keep keyboard navigation intact                                                                     |
| Network             | Shape batches include full stored sequences even when the board needs only status                                                            | Request compact summaries for board play, fetch a versioned solution on demand for replay, deduplicate requests, compress and bound caches, retry safely               |
| Python verifier     | Eight orientations, repeatedly scanning the full sequence per subtree, recursion depth and allocation                                        | Index actions by component while replaying, use iterative traversals where needed, batch lookups and compare optimized output with the reference implementation        |
| Database            | Full solution rows for summaries, query plans, per-shape AI commits and contention                                                           | Select only required fields, use measured indexes, batch related writes, paginate large results and load-test SQLite and PostgreSQL against the same correctness cases |

**Exit check.** Record before-and-after traces for each material change and rerun every scoring and replay invariant. Weigh the measured improvement against maintenance cost. Reject changes that lose input, weaken checks, alter canonical keys without migration or turn stale data into a verified result. Test an extended mixed session on a phone and laptop before release.

### Release checkpoint before Phase 5

Review the integrated diff against `master`. Rehearse migration and rollback on a restored copy, audit score and attribution changes, and review the physical-device journeys. After approval, merge the tested integration branch through one release pull request, record the release revision and start AlphaWolf work from that baseline.

## Phase 5

### Make AlphaWolf a better solver

**Primary objective.** Find lower verified scores on difficult grids within a fixed amount of time. Track speed at equal quality, training cost, and discoveries beyond the existing tablebase separately. A version can be a better research solver, a faster interactive assistant or both. Preserve the current solver as a baseline until a replacement earns promotion.

#### 5.1 · Repair the measuring instruments

- [ ] **Separate the AlphaWolf training pipeline.** Extract MCTS, self-play workers, network updates and orchestration from `train.py` in individually reviewed steps. Reproduce seeded move sequences, resume a generation and compare scores with identical weights and tablebase snapshots before changing the search algorithm.

- [ ] Freeze the [2.3 configuration](../alphawolf/config.json), model, seed data, executable code and hardware profile. Give the candidate and baseline identical read-only evidence. Record cache state. Include rule version, search implementation, feature schema, effective flags, tablebase fingerprint, board set and budgets in cache keys. Invalidate results if any relevant input changes.
- [ ] In [the benchmark](../alphawolf/benchmark.py), distinguish played moves from actual expansions. The worker currently returns `len(traj)`, which is accumulated as expanded nodes and used to break ties. Measure expanded positions, neural evaluations, tablebase hits, wall time, peak memory and validated outcomes directly. Test the promotion decision itself, including failure, tie, invalid result and rollback.
- [ ] In [training](../alphawolf/train.py), separate verification from persistence. Trajectories currently enter the buffer before the database validation call. Require verified targets for supervised updates, curriculum statistics and reported records. Track rejected trajectories separately for diagnosis. Handle storage failures without misclassifying the math.
- [ ] Confirm every configuration switch reaches training, worker construction and evaluation. Begin with the virtual node, perimeter mask, search allocation and fractured-board settings. Verify that resume restores the intended curriculum, optimizer and sample format. Log the effective configuration and stop an unintended fresh run when resume fails.
- [ ] Freeze generation targets before collecting its games. Compare a seed-only tablebase with a frozen full one. Include previously unseen shapes, remove symmetry duplicates across splits and report how much each result depended on known answers. Evaluate fractured boards on their actual remaining vertices. Define disconnected starts explicitly and score their components by maximum.

#### 5.2 · Define a fair contest

| Evaluation set                                                | Purpose                                         | Report                                                                       |
| ------------------------------------------------------------- | ----------------------------------------------- | ---------------------------------------------------------------------------- |
| Small shapes with exact answers                               | Catch scoring drift and search errors           | Invalid runs, exact match rate, excess rank                                  |
| 4–10, 11–15 and 16–20 side-length groups                      | Compare the four-stage curriculum by difficulty | Paired rank differences, wins, ties, losses and worst regression per group   |
| Thin rectangles, near-squares, symmetric and fractured shapes | Find weaknesses hidden by totals                | Results by shape family, failed or timed-out boards                          |
| Locked holdout plus larger exploratory boards                 | Measure generalization and scaling              | Verified rank at equal time, time to target, memory and new verified records |

Use the larger dimension for grouping. Keep tuning, model selection and final evaluation sets separate. Start with a quick fixed suite, then use repeated paired runs over several training seeds. Report both a fixed-time contest and a fixed-search-budget diagnostic. Compare typical play with best-of-several attempts at the same total cost. Count timeouts and invalid results explicitly. Freeze the scoring rule, tolerated regressions and minimum useful gain before running the final comparison.

#### 5.3 · Run competing experiments in order of information gained

| Experiment                  | Question                                       | First comparison and decision                                                                                                                                                                                                                                                                                           |
| --------------------------- | ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A · Simple baselines        | How much does learning add?                    | Compare current 2.3 with balanced line cuts, simple separator heuristics, greedy network play and exact small endgames. Save the boards where simpler methods win.                                                                                                                                                      |
| B · Search efficiency       | Where is time spent?                           | Profile environment cloning, connected components, feature construction, transfer to workers, batching, inference and SQL. Try persistent workers, reusable graph buffers, batched lookups and subtree reuse one at a time.                                                                                             |
| C · Search quality          | Does search miss good cuts?                    | Compare hard perimeter restriction, a soft preference and unrestricted moves on small exact cases. Test simulation allocation around the highest predicted child rank, especially near ties. Keep valid interior moves available in the comparison.                                                                     |
| D · Solve for a target      | Can a known record guide search more directly? | Given a record of 20, test reaching 19. A proposed 5-vertex cut leaves a budget of 14 for **every** child. Discard that cut if a proven child lower bound exceeds 14. Reuse verified child solutions meeting 14. Focus further work on unresolved children. A failed heuristic attempt proves nothing about optimality. |
| E · Search whole separators | Can one decision replace many vertex choices?  | Compare vertex MCTS with proposals for lines, staircases, bent separators and local changes to good cuts. Rank proposals by cut cost plus hardest remaining piece. Retain a vertex fallback for irregular fragments.                                                                                                    |
| F · Improve learning        | Which training signals improve real rankings?  | Compare verified expert examples, exact small graphs, hard failures and self-play. Test policy quality, remaining-rank prediction, probability of meeting a target, and prediction error near tied branches. Check scaling and rotation/reflection behavior.                                                            |
| G · New architecture        | Does 2.3 lose important global information?    | Compare the current GNN with virtual-node and pooling ablations, then multiscale or global-attention candidates. Measure benefit per training hour. Test invariant value and correctly transformed vertex policy under all board symmetries.                                                                            |
| H · Competing solver        | Would replacing the approach pay off?          | Prototype a hybrid of separator search, exact small-component solving, cached verified bounds and learned move ordering. Benchmark a purely algorithmic variant too. Keep replay, certificates, datasets and scoring fixed.                                                                                             |

**The first ambitious bet is D plus E.** HOWL's objective rewards reducing the most expensive remaining branch. A model can propose whole separators while a reliable search procedure checks whether their children fit the budget. This is worth testing even if the current architecture remains the best network. Cache mathematical results by canonical shape and evidence revision. Include action history features, legal moves, model revision and remaining budget where they affect the search state.

**Decision on a rewrite.** Replace an individual bottleneck first if profiles isolate it. Fund a wider rewrite only when a small competing solver repeatedly improves verified quality or time to target on unseen boards enough to justify migration. Keep the existing implementation callable for comparison. Record unsuccessful experiments and stop scaling a candidate once the evidence rules out a useful gain.

**Exit check.** A candidate produces independently verified rankings, demonstrates a repeatable gain on the locked evaluation and stays within the agreed limits for each size group. A suggested first research target is a one-rank improvement on at least 20% of the difficult holdout with no deterioration in average rank in any group, or twice the speed at equivalent quality. Revisit this target after baseline measurement and freeze it before evaluation. Promote through the benchmark only. Archive the former model, evaluation manifest and rollback instructions.

## Phase 6

### Keep the results useful over time

Put these practices in place as their respective phases begin. This phase is the recurring work after the first pass through all five goals.

| When                             | Review                                                                                                           | Evidence to keep                                                                    |
| -------------------------------- | ---------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| Each change                      | Reproduction, impact, tests, documentation, budget changes and rollback                                          | Small reviewable diff with a linked example and before-and-after evidence           |
| Each merge                       | Core invariants, cross-language examples, API tests, frontend build, browser smoke tests and small AI evaluation | Continuous integration results using disposable data                                |
| Nightly or on a dedicated runner | Larger exact cases, generated replays, migration rehearsals, browser stress tests and performance trends         | Smallest failing case, trace and last known good revision                           |
| Each release                     | Restore test, supported client versions, staged rollout, accessibility, known issues and rollback triggers       | Release notes, schema version, verification report and performance comparison       |
| Each research cycle              | Recheck leading records, review bound references, audit training data and evaluate new methods                   | A portable, versioned set of boards, solutions, certificates and experiment results |

- [ ] **Operate the service.** Monitor verification rejections by reason, inconsistent records, failed saves, API latency, database contention, cache behavior, browser crashes and training failures. Track versions and anonymized request IDs. Avoid collecting raw sessions or player identifiers by default. Write short response guides for a wrong score, bad migration, outage and failed model promotion.
- [ ] **Maintain the project.** Assign ownership by component even if the same person owns several. Keep the README, architecture notes, project rules and test instructions consistent with the code. Review dependencies, unused code, database growth, storage of checkpoints, hosting cost and compute limits at each milestone. Keep design decisions short and explain why a discarded approach lost.
- [ ] **Make discoveries reproducible.** Offer a standalone verifier and export format containing the grid, evidence, rule version, source, attribution permissions and relevant references. Track what changed since a previous record. Use “best verified in HOWL” unless external records have been checked. Consider a formal proof of the small certificate checker if HOWL becomes a source for published mathematical claims.

## The first eight changes

Treat these as ordered work items. Each should be reviewable on its own. Split a large item into smaller pull requests before implementation. Emergency containment can move ahead of the queue.

| Order | Work                                                                                                                   | Acceptance example                                                                                                                       |
| ----- | ---------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| 1     | Isolate tests, snapshots and writes. Map which processes can publish records.                                          | A clean run leaves developer databases, logs and checkpoints untouched. A restored copy opens correctly.                                 |
| 2     | Contain unverified results. Separate pending evidence from trusted views and AI consumption.                           | A run with unresolved shortcut evidence remains recoverable and cannot become a trusted dependency. Rehearse on a copy first.            |
| 3     | Resolve Python import conflicts and add continuous integration plus a frontend test harness.                           | Both suites collect in either order. The main browser journey runs automatically.                                                        |
| 4     | Agree on scoring rules and create a shared set of example replays.                                                     | A short example explains every action, including unnecessary singleton operations in old replays and cuts that remove a whole component. |
| 5     | Add the independent exact solver, bound checks and source catalog.                                                     | Reproduce 4×5 and 4×6 at 8, check all 3×3 subsets, and report the 120 weak-bound cases before changing the formulas.                     |
| 6     | Verify plain cuts end to end using a typed action format and an independent certificate checker.                       | A valid 2×2 diagonal cut scores 3 in live play, replay, the API and the checker. A malformed or incomplete run leaves no trusted writes. |
| 7     | Add Wand and Abacus evidence, then mirrors and subsets, one shortcut at a time.                                        | A rotated, banked or nested shortcut expands to a valid ranking. A missing dependency has a clear recovery path.                         |
| 8     | Connect the API and AI to the same verification and persistence policy. Run a read-only comparison on historical data. | Report changed results, affected dependencies, missing evidence and proposed remedies. Review the report before any live migration.      |

During these changes, capture the performance traces and 2.3 baseline in phase 0. Next complete attribution, historical reconciliation and the phase 1 exit check. Then move the detailed backlog to the player journeys in phase 2.

## Decisions to make

| Decide by            | Question                                      | Recommended starting position                                                                                                  |
| -------------------- | --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Rules specification  | Does removing every remaining vertex count?   | Accept the explicit distinct-label construction if the game permits it. Document any stricter gameplay restriction separately. |
| Ranked submissions   | Which contributions receive credit?           | Players keep credit after logout or expiry. AI and declared forks contribute to research.                                      |
| Leaderboard redesign | Who gets first place on a tie?                | Credit every tied best score and label the earliest verified discovery separately.                                             |
| Historical migration | What happens when proof is missing?           | Archive the original, attempt reconstruction, label the status and publish a correction log.                                   |
| Design prototype     | How much guidance should the board give?      | Keep explanations available, distinguish forecasts from verified scores and let advanced players hide hints.                   |
| Performance baseline | What hardware and operating cost matter most? | Choose a real everyday phone, laptop and representative server deployment. Set budgets from repeatable traces.                 |
| AlphaWolf selection  | What constitutes a worthwhile gain?           | Prioritize lower verified rank at equal time on difficult boards. Track faster play and training cost separately.              |

**First milestone demo.** Solve a small board, reuse a mirrored fragment, submit it, open it from the matrix and verify the exported result in isolation. Change the best known solution for that fragment in a disposable database. The old replay should still explain exactly how the original score was earned. That demonstration establishes the contract the rest of the roadmap builds on.
