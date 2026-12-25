# Verified launch scores

## Phase 1.8 · Returning players

The private release rehearsal on 23 December 2026 assigned ordinary player IDs to the 28 names from Supabase, excluding the reserved 1×1 record. All 28 rejoined the same ID with different capitalization. An existing name carries forward its best verified score per canonical grid across both stores. Fourteen retained player scores came from SQLite without an equally good Supabase entry for that name and grid.

| Release set                                |  Count |
| ------------------------------------------ | -----: |
| Player bests                               |    821 |
| AlphaWolf bests across three version names |     47 |
| System records under `god`                 |      1 |
| Total verified grid scores                 |    869 |
| Distinct canonical grids                   |    519 |
| Standalone subgraph bests                  | 22,341 |

Nine SQLite-only test names contributed 99 personal records. Removing them from the candidate excluded the 30×5 grid and left every other board minimum unchanged. The numeric name `010101` appears in Supabase and keeps all six scores. AlphaWolf versions remain separate. Only players and active guests receive competitive credit.

Thirty-seven retained logs validated directly. For 832 scores, including 786 player results, another checked construction achieves the recorded rank. A replay demonstrates a solution at that rank. It cannot certify who played those exact moves. The application uses one ruleset and one standings policy. It derives shortcut labels from the retained replay. The API smoke test signed in under all 28 names and repeated six submissions without creating a duplicate or changing standings. The private audit preserves the distinction.

Keep the strongest subgraphs independently of the parent scores. A matching original shape and rank preserves player credit where available (3,266). Automated or newly constructed proofs use `computer` (19,029). Forty-six proofs attributed only to test names have no display credit.

A restored SQLite copy matched every row and passed the independent verifier. The TypeScript and AlphaWolf checks covered all 869 replays. With 113 synthetic examples the parity suite passed 982 cases. The worker rehearsal copied all 47 AI grids and 22,341 verified shapes. A repeated pull and a publish preview each found zero improvements. The worker passed independent verification too. See [database operations](DATABASES.md) for staging and rollback. No hosted writes have been made.

## Phase 1.7 · Inputs before attribution

On 23 December 2026 the read-only review combined the current local SQLite file, its older backup and the deployed Supabase PostgreSQL scores. No production schema or data changed. The candidate is a private rehearsal for a clean deployment.

### Before test-name filtering

| Item                                  | Result |
| ------------------------------------- | -----: |
| Historical aliases                    |     41 |
| Canonical rectangles                  |    520 |
| Personal bests                        |    968 |
| Direct imports                        |     42 |
| Independently reconstructed scores    |    926 |
| Verified global shape bests           | 22,341 |
| Unresolved standalone shapes excluded |      1 |

Every recorded personal minimum and every board minimum has a checked construction. Examples include 20×20 at 43 and 100×100 at 233, improving the earlier local results of 44 and 241. These are upper bounds. The evidence does not establish optimality or prove who played a reconstructed sequence.

The private comparison grouped identical historical solver strings across the two sources. Different names remain separate. The Phase 1.7 intermediate file used neutral labels for the audit. The Phase 1.8 release set above supersedes it.

The new schema retains the first verified best per player and board and one global proof per canonical shape. Compare the lower rank first. Among tied historical candidates, prefer a directly verified original, then the earliest known timestamp. Five additional projections used during recovery tied or lost against verified player results and left the candidate after their discoveries were extracted.

## Supabase comparison

The connected project supplied 808 grids across 519 boards and 5,585 dictionary entries. Read only the original score tables, including the coordinates, logs, aliases and timestamps required for reconciliation. Both ordered exports matched server-side counts and SHA-256 digests in a single comparison query and a later repeat. This checks for changes across the paginated reads. The export omits accounts, reports and authentication data and cannot replace a full backup.

The first independent rehearsal verified 31 original grid logs and reconstructed 739 scores. The remaining 38 required additional evidence. Checked local proofs, recovered intermediate pieces and new separator searches closed all 38 gaps. Supabase contributed 243 board sizes missing from SQLite. The files overlapped on 408 personal board keys.

The final dictionary matches the recorded rank on 5,508 Supabase entries and improves 77. Where recorded geometry was missing, candidate cells came from logged actions and inferred automatic leaves. Check canonical geometry and identifier, require a connected shape and replay every proposed construction. The excluded local rank-4 entry is absent from the deployed dictionary as well.

## Recheck the combined candidate

Run from the working clone that contains the private data.

```bash
python -m tools.verify_evidence .howl/phase17/remote/candidate.db
python -m tools.integrity --snapshot .howl/phase17/remote/candidate.db --rounds 4
```

The combined rehearsal checked TypeScript parity and AlphaWolf training validation for all 973 candidate runs before dropping the five projections. This included all 968 final runs. The 113 generated games brought the parity total to 1,086. Both writers rejected 553 invalid variants. The compact database was checked again after the last standalone proofs were added. Backup and restore reproduced every schema entry and row. Three SQLite header bytes changed during restore. The files were identical after the 100-byte SQLite header.

The source map, candidate, snapshots and one-time search programs stay private under the ignored `.howl/` directory. The old previews use a retired schema. Use the release set for current checks.

## Earlier SQLite rehearsal

## Local result

| Source                           | Grid records | Direct imports | Reconstructed scores | Unresolved scores |
| -------------------------------- | -----------: | -------------: | -------------------: | ----------------: |
| Current SQLite                   |          568 |             23 |                  545 |                 0 |
| Additional older SQLite attempts |           25 |              4 |                   21 |                 0 |

The older database held 566 rows. A matching alias, timestamp, canonical dimensions, score and action sequence identified 541 copies across snapshots. Different timestamps or names count separately, even with identical moves. The private source map links all 1,134 rows to 593 results. Five additional replays restrict larger constructions to smaller rectangles. They are new results with separate provenance.

**The 598 replays demonstrate achievable scores.** Only the 27 direct imports carry sufficient evidence for their original histories. The 571 reconstructions include the five projections. A replacement child cannot establish which moves the player originally made. The candidate uses neutral labels and grants zero competitive credit. The earlier preview retained all supported attempts temporarily to extract reusable discoveries before selecting personal bests.

All 277 local board bests are supported. On 276 boards the minimum stayed the same. A restriction from 21×21 lowered the 20×20 minimum from 47 to 44. Both scores have checked replays. The final five gaps from the intermediate search closed as follows.

| Board   | Reproduced rank | How the evidence was completed                                                                                                                 |
| ------- | --------------: | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| 14×14   |              29 | Split the missing piece into independently verified children.                                                                                  |
| 19×13   |              32 | Search another level of splits before matching the checked children.                                                                           |
| 20×13   |              32 | Find a seven-cell separator of a 125-cell child, then replay both sides to verify rank 19.                                                     |
| 37×20   |              63 | Rebuild the missing child from smaller checked pieces.                                                                                         |
| 100×100 |             241 | A new rank-103 construction replaces an unsupported rank-99 shortcut. Its branch contributes 100 + 33 + 103 = 236. Another branch reaches 241. |

Search heuristics only propose moves. The normal verifier accepts a complete sequence of legal cuts at its actual score. The live shortcut checker still requires the exact claimed child rank. A valid score alone never implies optimality. Compute exactness from an independently supported lower bound and a matching construction.

### Shape coverage

The candidate supports 13,090 of 13,091 current dictionary entries and 11,081 of 11,082 older entries at their recorded ranks. These counts overlap. They exclude the same rank-4 claim, `4018544ed726fe5d575bfbeaa39caa6d`. It has no recorded geometry and the logged actions do not establish a matching connected shape. It remains excluded after the Supabase comparison.

For 20 of the 21 missing current geometries, the coordinates in the actions, sometimes with inferred automatic leaves, yielded a candidate shape. Require a matching canonical identifier, reconstruct the full geometry and replay the proof independently. An identifier alone cannot justify a lookup or a rank.

## Optional capture for a later refresh

Use the Supabase project's **Session pooler** parameters on port 5432 from a private terminal. The [exporter](../tools/export_scores.py) uses the local PostgreSQL driver and CA bundle. It prompts for the pooler host, user and a hidden database password. Keep the password and connection URL out of commands, chat and files.

```bash
python -m tools.export_scores
```

Use a fresh output directory by moving any previous `.howl/supabase-scores` aside first. The exporter verifies the TLS server identity, requests one read-only repeatable-read transaction and checks its settings. It stops if it detects an account or evidence schema. It reads only the two legacy score tables, including historical aliases, timestamps and original JSON. The local snapshot omits exactness flags, issues and authentication data. Treat the snapshot as private, unverified input. It cannot replace a complete database backup.

Use an unused output path for the first pass on any new snapshot. This single-source pass precedes the comparison and recovery work above.

```bash
python -m tools.rehearse_history .howl/supabase-scores .howl/supabase-next-review
python -m tools.integrity --snapshot .howl/supabase-next-review/preview.db
```

1. Compare individual source rows and intermediate shapes, including displaced records. Avoid matching independent attempts by board or alias alone. Retry unresolved dependencies in both directions using only checked evidence.
2. Apply [the shared-name policy](ATTRIBUTION.md) and preserve proof provenance in the private review.
3. Review any remaining losses and differences before importing. Confirm hosted PostgreSQL and Chromium tests, exercise a staging restore, race writers, verify roles and run the [manual checks](INTEGRITY.md#deferred-checks-before-rollout). Reconcile new writes since the export before any switch.
4. After a successful cutover and restore test, retire temporary exporters, legacy readers, migration and recovery code and stale benchmark artifacts. The new schema omits both duplicate tables. Confirm the staging query plans, concurrent writes and latency on representative data. Keep the independent verifier and its regression tests.
