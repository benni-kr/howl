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

## Deferred checks before rollout

1. Confirm the hosted Chromium and PostgreSQL 17 jobs on the consolidated branch. Locally macOS denied the Chromium process registration and PostgreSQL shared memory initialization.
2. Rehearse the same evidence checks, role isolation, concurrent publication, backup and rollback on a staging copy of the deployment schema. Keep writable production credentials out of these checks.
3. Review the [combined candidate](CONSOLIDATION.md) and reconcile any writes since the Supabase capture. Confirm shared-name continuity and the exclusion of test identities. Keep every unsupported result out.
4. Complete desktop and physical phone checks, including old replay links, a 1×1 start, a missed shape lookup, nested proof playback and a fork. Follow the [deployment checklist](ATTRIBUTION.md#deployment-checklist) before switching services. No automatic import or deletion is authorized.
