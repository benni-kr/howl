# Phase 1.6 · Automated integrity checks

The release criterion is a reproducible construction for **every** score and reusable shape. Keep originals and unresolved claims in a separate private archive. Build new data in a clean database. An archived revision inside a release candidate fails verification, even if a better verified result hides it.

## Local checks

With the [development dependencies](../README.md) installed, run from the project root.

```bash
python -m tools.check
python -m tools.integrity --seed 20261222 --rounds 64
python -m tools.mutation_check
```

The first command includes a four-round run with seed 1601 and all eight mutation checks. The [workflow](../.github/workflows/check.yml) also runs the full suites, browser and PostgreSQL checks. Scheduled and manually dispatched runs add 64 rounds using the GitHub run ID as a reproducible seed. The schedule is 02:23 UTC on the default branch. The schedule starts after the workflow reaches that branch. Retain a failing seed and case number and add a focused regression before changing a rule.

### What the generated games cover

- The [generator](../tools/integrity.py) starts with a singleton. Each round generates a real AlphaWolf environment game, a simultaneous-cut game, an equal-piece copy and a proper-subset copy. The last three include the original and eight symmetry and coordinate-order variants. Some variants can coincide.
- An independent small-board implementation joins pairs at Manhattan distance one and computes the worst branch. It checks every intermediate live piece, inherited cost and completed score against the [TypeScript replay](../frontend/src/utils/replay.ts), seeking backwards from the last move. The [test driver](../frontend/tests/parity.mjs) also compares the decoded and serialized action log.
- The core checks the original and canonical logs, replay of the expanded plain cuts, matching parent maps, bounds and standalone discoveries. AlphaWolf checks training eligibility in read-only mode. The generator submits wrong ranks, truncated logs, repeated cells, missing evidence and inconsistent saved ranks through the API handler and training gate. All four score tables must remain empty.
- The [mutation check](../tools/mutation_check.py) first runs unmodified tests in a temporary directory. It changes one rule at a time and requires an assertion failure in the targeted regression. Missing targets, skipped tests, import failures or stale source replacements fail the command. The eight changes cover forest height, vertical edges, score equality, duplicate cells, whole-piece cuts, rigid copies, inherited costs and false small-rank optimality.

### Rehearsal and release checks

Use a **closed offline copy**. For historical data, first follow the [rehearsal procedure](HISTORY_RECOVERY.md#how-to-reproduce-the-rehearsal). The second command below repeats the first check and compares all saved games against the training verifier and TypeScript. Keep the database and reports private.

```bash
python -m tools.verify_evidence .howl/review-001/preview.db
python -m tools.integrity --seed 20261222 --rounds 64 --snapshot .howl/review-001/preview.db
```

[Verification](../tools/verify_evidence.py) checks SQLite integrity, foreign keys, each personal best, canonical dimensions, rules, fingerprints, fork metadata and every standalone shape proof and exactness flag. Each discovery from a retained replay must have a matching geometry with an equal or better verified score. Extra independent discoveries can come from losing attempts. The release checker rejects duplicate personal records and schemas containing either historical score table (`grid_solutions` or `shape_revisions`). Never use a raw SQL seed as a release database.

The report includes the file checksum and [version profile](../core_engine/core_engine/profile.py). Repeat verification if the file changes. These checks cover mathematical evidence and internal consistency. Ownership, actual model identity, authorization and database privileges need separate review. The live API trusts the accepted ledger between audits. Restrict direct SQL, including bulk writes.

### Results on 22 December 2026

| Check                                   | Result                                                                              |
| --------------------------------------- | ----------------------------------------------------------------------------------- |
| Synthetic games, seed 20261222          | 1,793 accepted, 8,833 invalid variants rejected by both gates                       |
| Historical preview                      | 511 runs, 20,923 verified shape revisions and 15,333 bests, zero archived revisions |
| TypeScript replay and action round trip | 2,304 passed including all 511 preview runs                                         |
| Deliberate scoring errors               | 8 of 8 detected                                                                     |
| Mutated SQLite candidates               | 13 of 13 rejected                                                                   |

The new rehearsal reproduced the earlier row classifications and board comparisons byte for byte. The original source remained unchanged. The 57 unresolved grids and 22 unresolved standalone shapes remain outside the preview. A reconstruction proves feasibility only. The preview confers no competitive credit and has no live import step.

### AlphaWolf benchmark

[Evaluation](../alphawolf/benchmark.py) solves disconnected starting components separately and charges the maximum. Sidecars retain the moves behind each score. Loading one checks model and gauntlet identifiers, replays the actual occupied cells and recomputes totals. Older sidecars without proofs are cache misses. The tie metric counts played cut actions, including explicit final singleton moves from the agent. Search expansions are a separate future measurement.

Promotion runs both models afresh. A cache can demonstrate a construction without proving which network generated it. This choice increases promotion time. A first model must finish verification before it can become the incumbent.

## Release rehearsal on 23 December 2026

The [Phase 1 branch](https://github.com/benni-kr/howl/tree/phase-1/mathematical-integrity) is based on the merge of #45. CI runs on each push. The [first successful PostgreSQL and Chromium run](https://github.com/benni-kr/howl/actions/runs/51385313646) includes two fixes. The API explicitly selects its installed PostgreSQL driver. The launch tool accepts SQLAlchemy's additional internal schema mapping on retry only if every mapping still resolves to the private application schema.

### PostgreSQL and SQLite

- Loaded the [reviewed SQLite file](CONSOLIDATION.md) into a fresh private schema in an isolated local PostgreSQL 14.25 database. Used `pg_dump` and `pg_restore` to restore it into a second empty database. Compared all 28 player rows, 869 grid rows and 22,341 shape rows across both databases and SQLite. Only the expected assignment of new PostgreSQL replay IDs differed. The restored database passed independent attribution and proof verification.
- Confirmed the unique personal best index and its use for a 5×5 result query. Neither database granted schema or table privileges to `PUBLIC`. The 30 isolated PostgreSQL tests passed with both local Python environments, including simultaneous writers, failed import rollback, retry, existing schema protection and the next generated replay ID. [CI](https://github.com/benni-kr/howl/actions/runs/51386526662) exercises PostgreSQL 17 with synthetic data.
- Exercised the API on the first PostgreSQL copy. All 28 names rejoined 821 competitive personal bests across a matrix of 519 board sizes. Six exact retries kept their replay IDs and standings. Previewing a pull and a publish against the prepared AlphaWolf file found no changes.
- Ten local TestClient requests per route took about 13 ms for standings, 19 ms for the matrix and 3 ms for the 5×5 listing at the lower median. These numbers include API serialization and local database access. Measure network and hosted database latency separately before optimizing.
- Compared ordered checksums for both original Supabase score tables. All 808 grid records and 5,585 shape rows still matched the captured input. Repeat the check immediately before any cutover.

### Browser journeys

Tested a production frontend build against a disposable SQLite API with synthetic names. The 1×1 review previously tried to undo a nonexistent move and repeatedly reopened victory. Reviewing it now keeps the solved board at rank 1. Canceling new game setup keeps the existing submission. The current record refreshes after a successful submission. The [browser fixture](../frontend/tests/browser.tsx) covers the single submission, new record, cancellation and dismissal, followed by cut, undo and redo at desktop and phone widths.

Manual browser checks covered a fresh 3×1 grid with no shape hint, a middle cut scoring 2, rejection of a name-only replay URL, and a 7×1 replay with a duplicate and embedded proof. The embedded three-cell construction completed at depth 2, returned to step 2 of 3 and finished the parent at depth 3. A different continuation of a 3×1 replay saved as a research fork. The 390 px viewport still showed horizontal overflow. Track that under [UI-02](BACKLOG.md#player-experience-and-design).

The [final hosted CI run for the browser fixes](https://github.com/benni-kr/howl/actions/runs/51388071228) passed all four jobs. Chromium completed both viewports after the Pixi animation cancellation fix.

### Community reports and staging preparation

The maintainer approved retaining unresolved reports. The one open feature request has no legacy replay references. Its original description, author and creation timestamp were added to a fresh private snapshot, `.howl/phase19/reviewed-launch.db`. Four closed reports remain in the original backup. The original source and previous score-only candidate were unchanged.

- Offline verification and a full isolated PostgreSQL import both reported 28 players, 869 grid bests, 22,341 shape bests and one open issue.
- The imported issue was readable through the API. A guest could not change its status; a subsequent synthetic issue received the next ID. The PostgreSQL regression suite passed 31 tests, including rejection and rollback for a closed report and sequence allocation after migration.
- The separate synthetic staging file has two players, four grid bests, three shape proofs and one issue. It contains no production names or submissions. Both files passed independent evidence verification.
- Supabase refused the requested free staging project because the account has reached its active free project limit. No project was created and neither production service was changed. The maintainer prefers to avoid an extra database. [The local device preview](DATABASES.md#local-device-preview) uses synthetic SQLite data, and the optional hosted procedure remains available for final rollout. Hosting checks remain open.
- A later Chromium run reproduced a narrow-viewport crash despite the earlier animation fix. GSAP's partial target cancellation left delayed, uninitialized tweens queued when the removal target list included extra objects. A direct regression reproduced both queued tweens. Retiring a tile now cancels each whole tween explicitly before destroying its graphics. The browser fixture checks cancellation before the first render, and the local browser passed three narrow and one desktop runs after the fix.
- On 24 December the reusable device preview built and served the real UI. Local HTTP checks covered static assets, SPA navigation, guest entry, tied standings, the synthetic report, rejected privileged login and invalid score, and an accepted verified score. Guest play also loaded in the local browser. Physical-phone reachability and interaction still require the maintainer's device.
- A subsequent [CI run](https://github.com/benni-kr/howl/actions/runs/51601133351) passed Chromium and exposed a separate race when six PostgreSQL writers discovered overlapping missing shapes. A row lock cannot protect the absence of a row. One retry could encounter a second unique-key conflict. The shared writer now checks candidates, inserts missing shapes in hash order with conflict handling, and locks and compares the resulting proofs in the same transaction. The new synchronized regression fails against the old implementation with a duplicate-key error and passes with the fix. All 32 PostgreSQL tests and 16 further repetitions of the three simultaneous-write tests passed locally. The independent seed 20261224 checked 1,793 generated games and rejected 8,833 invalid attempts with both writers.

### Phase 1 feedback and scope review

The maintainer accepted name-only play without a distinct guest mode, clearer record messages and removal of redundant leaderboard labels after testing the local preview. The retired guest endpoint and temporary credit path are removed. A player's verified standings survive logout and expiry. The fresh reviewed launch file contains no guest accounts.

The victory response now compares the verified attempted score against the saved records at publication time. It does not derive record claims from the client's previously loaded record or from the retained best after a losing attempt. The concurrency tests include simultaneous first solutions of a fresh path and a singleton, where only one submission can receive the first-solution outcome.

In addition to scoring fixes, the Phase 1 branch changes application behavior. The following policies are distinct from mathematical correctness and should be reviewed before merging:

- Public name-only sessions replace the former shared credential and arbitrary client-supplied aliases. The token stays in memory; a page refresh requires entering the name again. Normal names are case-insensitive and restricted to a short character set. Reserved names protect AI, system and administrator attribution.
- The initial Phase 1 implementation excluded AI and declared forks from Top Solvers and introduced administrative credit holds. The maintainer subsequently chose simpler rules: include verified player and AI bests (including forks), restore the solver filter and remove the credit-hold endpoint and table. System and administrative records remain in the Matrix. Equal bests share credit. These changes do not weaken the independent score verifier.
- The issue board now permits named players to report issues, while administrative credentials are required to edit, close or delete them. The author is assigned by the server.
- Superseded personal-best replay links expire rather than silently redirect to different moves. The launch import creates new replay IDs. Unverified results, SQLite-only test players and closed issues are excluded according to the agreed retention rules.
- The API now limits request frequency and size, removes credentials from URLs, restricts notification destinations and rejects untrusted role and author fields. Service credentials must be configured separately at deployment.
- The local preview fixes the singleton victory loop, stale record display and Pixi animation retirement crashes. The obsolete database migration notice on the issue page was removed. The matrix uses the reviewed lower bounds and shows tied records. There is no general visual redesign in this phase.

Both private launch inputs were copied into the simplified schema on 24 December. The only removed table was the empty credit-decision table. Every row of every remaining table, including SQLite sequence state, compared equal to its source. The independent stage preview verified `reviewed-launch-simple.db` (28 players, 869 grid bests, 22,341 shape bests, one open issue) and `staging-demo-simple.db` (two synthetic players, four grid bests, three shape proofs, one issue). The originals and live services remain unchanged. The real local browser confirmed that the migration notice was absent and that the All, Humans and AI filters displayed the expected synthetic solvers.

## Deferred checks before rollout

1. Exercise the same build on a physical phone. Desktop emulation cannot confirm touch gestures, device WebGL or the mobile browser chrome.
2. Before switching services, test the actual hosting environment, role restrictions, proxy and origins on a separate deployment. Validate the notification path with an approved test destination only.
3. Recheck the community report snapshot for late changes before loading production. Retain the reviewed open report, exclude closed ones and verify the imported report through the API.
4. Follow [database operations](DATABASES.md) and the [deployment checklist](ATTRIBUTION.md#deployment-checklist). Pause writes, compare fresh inputs, back up and test rollback before an approved production switch. No live migration or deletion is part of the rehearsal.
