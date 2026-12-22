# Phase 1.7 · Verified local candidate and Supabase review

The local SQLite database used by HOWL and the deployed Supabase PostgreSQL database are separate sources. This report covers **two local SQLite files only**. All work used copies. No source was migrated or deleted.

## Local result

| Source                           | Grid records | Direct imports | Reconstructed scores | Unresolved scores |
| -------------------------------- | -----------: | -------------: | -------------------: | ----------------: |
| Current SQLite                   |          568 |             23 |                  545 |                 0 |
| Additional older SQLite attempts |           25 |              4 |                   21 |                 0 |

The older database held 566 rows. A matching alias, timestamp, canonical dimensions, score and action sequence identified 541 copies across snapshots. Different timestamps or names count separately, even with identical moves. The private source map links all 1,134 rows to 593 results. Five additional replays restrict larger constructions to smaller rectangles. They are new results with separate provenance.

**The 598 replays demonstrate achievable scores.** Only the 27 direct imports carry sufficient evidence for their original histories. The 571 reconstructions include the five projections. A replacement child cannot establish which moves the player originally made. The candidate uses neutral labels and grants zero competitive credit. Retain every verifiable parent, including ties and weaker attempts. Test every reusable discovery on its own even if the parent fails.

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

The candidate supports 13,090 of 13,091 current dictionary entries and 11,081 of 11,082 older entries at their recorded ranks. These counts overlap. They exclude the same rank-4 claim, `4018544ed726fe5d575bfbeaa39caa6d`. It has no recorded geometry and the logged actions do not establish a matching connected shape. Check Supabase before closing it. The claim is unresolved.

For 20 of the 21 missing current geometries, the coordinates in the actions, sometimes with inferred automatic leaves, yielded a candidate shape. Require a matching canonical identifier, reconstruct the full geometry and replay the proof independently. An identifier alone cannot justify a lookup or a rank.

## Recheck the local candidate

The private directory `.howl/phase17/` contains `verified.db`, the source links in `coverage.json` and the one-time search inputs and outputs. Neither private data nor the search experiments belong in the repository. The [earlier rehearsal](HISTORY_RECOVERY.md) produces a smaller starting preview. Rechecking the finished constructions does not depend on the search code.

```bash
python -m tools.integrity --snapshot .howl/phase17/verified.db --rounds 4
```

The run checked 598 replays, 23,628 verified shape revisions, 16,061 shape bests and both compatibility caches. It passed AlphaWolf training validation and TypeScript parity for the 598 stored and 113 generated games. Both writers rejected 553 invalid variants. No archived revisions entered the candidate.

## Capture deployed scores

Use the Supabase project's **Session pooler** parameters on port 5432 from a private terminal. The [exporter](../tools/export_scores.py) uses the local PostgreSQL driver and CA bundle. It prompts for the pooler host, user and a hidden database password. Keep the password and connection URL out of commands, chat and files.

```bash
python -m tools.export_scores
```

Use a fresh output directory by moving any previous `.howl/supabase-scores` aside first. The exporter verifies the TLS server identity, requests one read-only repeatable-read transaction and checks its settings. It stops if it detects an account or evidence schema. It reads only the two legacy score tables, including historical aliases, timestamps and original JSON. The local snapshot omits exactness flags, issues and authentication data. Treat the snapshot as private, unverified input. It cannot replace a complete database backup.

Once the export succeeds, rehearse on a copy and compare with the local candidate.

```bash
python -m tools.rehearse_history .howl/supabase-scores .howl/supabase-review
python -m tools.integrity --snapshot .howl/supabase-review/preview.db
```

1. Compare individual source rows and intermediate shapes, including displaced records. Avoid matching independent attempts by board or alias alone. Retry unresolved dependencies in both directions using only checked evidence.
2. Keep the research matrix separate from [competitive standings](ATTRIBUTION.md). Historical names may describe the source of a verified original. Names cannot establish account ownership. Label new constructions separately.
3. Review any remaining losses and differences before importing. Confirm hosted PostgreSQL and Chromium tests, exercise a staging restore, race writers, verify roles and run the [manual checks](INTEGRITY.md#deferred-checks-before-rollout). Reconcile new writes since the export before any switch.
4. After a successful cutover and restore test, retire temporary exporters, legacy readers, migration and recovery code and stale benchmark artifacts. Remove archive-only storage from the active schema. Replace the duplicate grid cache only after indexed reads of verified runs agree on rankings, ties, concurrent writes and latency. Keep the independent verifier and its regression tests.
