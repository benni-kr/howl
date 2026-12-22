# Phase 1.5 · Evidence storage and historical recovery

The [rehearsal](../tools/rehearse_history.py) builds a **research preview** in a new directory. It has no production write mode. A reconstruction proves a score is achievable. It does not establish the player's exact historical moves, identity, first discovery or optimality.

## Results on 22 December 2026

The input was the private Phase 0 SQLite snapshot, with 568 grid records and 13,091 standalone shapes. Each of the 2,221 tracked seed constructions passed independent replay and optimality checks before use.

| Input  | Original evidence sufficient | Reconstructed and checked | Unresolved | Invalid |  Total |
| ------ | ---------------------------: | ------------------------: | ---------: | ------: | -----: |
| Grids  |                           23 |                       488 |         57 |       0 |    568 |
| Shapes |                        2,231 |                    10,838 |         22 |       0 | 13,091 |

The [earlier audit](SCORING_RULES.md#whole-snapshot-rehearsal) reported 6,534 supported shapes. It grouped 4,303 records that needed coordinate recovery or regenerated child proofs with directly verifiable records. The new report identifies these as reconstructions. Another 6,535 previously unresolved shapes now have checked constructions. Only the original historical logs retain historical attribution.

For grids, 400 scores were reproducible using the checked shape library and bounded search alone. Feeding verified intermediate discoveries back into the library recovered another 111. Across four passes the preview reproduced **511 of 568** grid scores. All 57 unresolved grids stopped at a missing same-rank child proof. Among standalone shapes, 21 lacked geometry and one lacked a matching child proof. These are first blocking reasons. Additional problems may remain hidden behind them.

Reopening the preview independently checked 511 runs, 20,923 verified shape revisions and 15,333 current shape bests. Grid submissions contribute intermediate shapes, so the number of usable bests can exceed the number of historical dictionary rows. No imported or reconstructed run earned competitive credit.

The Python 3.14.2 and 3.11.9 rehearsals agreed on every classification, dependency, verified proof ID, replay, shape best and board comparison. Both rollbacks restored all original grid, shape and issue rows. Different SQLite versions can write different header bytes during restore. Evidence IDs use the checked source snapshot digest so that difference cannot change attribution.

### Comparison by canonical board

The comparison uses the lowest recorded rank for each of 277 rectangles, counting transposes once. Lower scores are better. The research preview retained the old best on 249 boards, had only a higher supported rank on 17 and had no supported result on 11. No recorded rank was silently corrected.

| Board             | Previous best | Lowest supported rank | Review priority                                                |
| ----------------- | ------------: | --------------------: | -------------------------------------------------------------- |
| 37×20             |            63 |                   573 | Largest gap. Recover the original shortcut dependencies first. |
| 100×100           |           241 |                   290 | Review the largest board and its saved children.               |
| 15×14             |            31 |                   154 | A weaker witness survives. Keep the 31 claim archived.         |
| 12×9              |            21 |                    22 | A one-level change still requires review.                      |
| 24×3 through 28×3 |            13 |                  None | All five boards need supporting evidence.                      |

The other withheld boards are 17×9, 18×5, 19×5, 19×6, 19×13 and 20×6. The larger numbers above describe the evidence available to this rehearsal. They do not disprove the old records. Keep the original and the preview separate until the discrepancies and account ownership have been reviewed.

## How to reproduce the rehearsal

Use an existing [snapshot with a manifest](PHASE_0.md#take-and-restore-a-sqlite-snapshot) from before the account system. The command refuses an existing output directory and checks for account data or an existing evidence ledger. It ignores the API database setting. Keep the directory private because restored copies contain the original names and issue reports.

```bash
python -m tools.rehearse_history .howl/phase0-local .howl/review-001
python -m pytest -q tests/test_recovery.py tests/test_history.py tests/test_snapshot.py
```

| Output          | How to use it                                                                                                                                                                                  |
| --------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `original.db`   | Read-only restore. Locate the original grid by integer ID or shape by canonical hash.                                                                                                          |
| `records.jsonl` | One row per input with its source key, previous classification, recorded score, new classification, pass, dependency steps, first blocking reason if any, and preview run ID where applicable. |
| `preview.db`    | Fresh read-only research database. Contains checked proofs with synthetic import identities. Excludes accounts, sessions, issues and unresolved results.                                       |
| `boards.jsonl`  | Old and preview best rank for every canonical board. A null result means withheld.                                                                                                             |
| `rollback.db`   | A second independent restore. Its file digest must match the initial restore.                                                                                                                  |
| `summary.json`  | Completion marker written last. Contains counts, rules and checksums for the source, seed, restore, reports and preview. Treat a directory without it as incomplete.                           |

For a disputed result, start with `boards.jsonl`, find the relevant grid rows in `records.jsonl` and follow each dependency's `source` to a grid, shape, seed or generated construction. For an unresolved saved child, `waiting_for` records the required canonical geometry. Search the dependency list by shape and rank to identify affected records. Supply new proofs on a copy and repeat in a fresh directory. Compare board outcomes, source classifications and evidence. Database file hashes can differ across rehearsals because the preview includes creation timestamps. SQLite can also write its own version into the restored file header. The source identifier uses the original snapshot checksum so different SQLite versions assign the same proof IDs.

## What qualifies as evidence

1. **Validate the source.** [The snapshot tool](../tools/snapshot.py) checks the manifest, file checksum, schema, row counts, foreign keys and SQLite integrity. Recheck the seed in isolation. Process shapes by increasing cell count and boards by canonical size and then score.
2. **Reconstruct conservatively.** [Offline reconstruction](../core_engine/core_engine/recovery.py) accepts a coordinate change only when one rigid transform explains exact, non-overlapping coverage. A historical whole-piece cut can leave its last cell as the automatic leaf only if the resulting parent map is unchanged. The live policy still rejects whole-piece cuts.
3. **Resolve saved children.** Require the same canonical hash, full geometry and exact recorded rank. Embed the child cuts in board coordinates. If no witness is available, a deterministic bounded search can propose a new construction on at most 32 cells, with height at most seven and up to 512 search states per problem. A lower score cannot stand in for the recorded child. A failed search is inconclusive.
4. **Resolve copies.** For a missing image, try translations and the eight square symmetries against eligible live pieces. Choose the first valid deterministic embedding. Even when multiple embeddings work, this establishes only an alternative construction. Supplied proofs and images must pass the usual checks. Never replace a supplied bad proof.
5. **Verify independently.** Check the expanded forest, exact claimed score and every original edge. Replay the plain cuts again with current strict rules and require the same parent map. Admit discoveries to the library only after the parent and its derived witnesses pass. Retry a waiting row only when its missing geometry and rank become available. An unresolved dependency cycle cannot bootstrap itself. Stop when no new proof can unblock a row.
6. **Compare and roll back.** Reopen the preview, recheck every stored verified revision, current best and run, and verify competition is empty. Compare canonical board bests. Restore the original snapshot again and compare checksums. No preview database is substituted for a live one.

## Rules for ongoing writes

The [API and AlphaWolf publication path](../backend/run_record.py) uses one transaction for `verified_runs`, [shape revisions and current bests](../backend/services/subgraph_service.py), and the `grid_solutions` compatibility cache. The verified run contains its replay, rules and stable actor identity. Each shape revision stores its geometry, rank, plain cuts, contributor, source, rules and status. A `run:` source links to the immutable run fingerprint. A standalone import has an explicit source. Exact retries reuse revision IDs. SQLAlchemy rejects edits and deletions of individual verified runs and shape revisions. Update only the current caches. Direct SQL and bulk operations still require restricted database privileges.

The extraction budget and per-run best per shape remain as described in the [scoring protocol](SCORING_RULES.md#live-action-protocol-v2). A weaker full-grid run can contribute a new reusable shape. A lower number without reproducible evidence cannot block a verified discovery. When a verified revision already preserves the displaced proof and contributor, it remains in the ledger. An untracked legacy value goes into an archive revision and disqualifies that database from release. Use the [clean-candidate checks](INTEGRITY.md#rehearsal-and-release-checks) on a fresh build. Archived rows never establish a score. A tied proof may restore missing evidence while retaining the original display credit. All new discoveries, including ranks above four, must replay independently.

SQLite takes a write lock before comparison. PostgreSQL locks existing rows in a consistent order and the API retries a conflicting insert once. On failure the entire operation rolls back. AlphaWolf's read cache refreshes on commits by other connections. When switching to a rebuilt file, stop writers first and restart API and AlphaWolf workers so no process retains an old database handle. Never swap a database file underneath a live process.

## Remaining rollout checks

- [Publication tests](../backend/tests/test_publication.py) race six independent sessions and check retries, ties and retained proofs. [Mixed-writer tests](../tests/test_optimality.py) exercise the API and AlphaWolf together on SQLite. The workflow also provisions ephemeral PostgreSQL 17 for the API races. Confirm that job before deployment.
- Test backup, restoration, role isolation and concurrency with a staging copy of the actual deployment schema. A local SQLite restore does not validate hosted PostgreSQL operations.
- Review all changed and withheld records, preserve the original source for every reconstruction and follow the [credit policy](ATTRIBUTION.md). Require explicit review before any production import. Keep unresolved history available outside trusted rankings, training and reusable proofs.
