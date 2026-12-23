# HOWL database operations

## Which database owns what?

| Use       | Store                                              | Writes                                                                                                                           |
| --------- | -------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Website   | Supabase PostgreSQL, schema `howl`                 | API submissions, standings, sessions, moderation and issues. Reviewed AlphaWolf improvements arrive through an explicit publish. |
| Local API | Separate SQLite file such as `.howl/dev.db`        | Development only. No path publishes local player data to the website.                                                            |
| AlphaWolf | SQLite at `.howl/alphawolf.db` or `HOWL_TABLEBASE` | Training and evaluation store versioned AI grid records and standalone proofs. Only two tables are needed.                       |

Keep `DATABASE_URL` on the API. Training ignores it. Give the exchange and staging commands `HOWL_POSTGRES_URL` only in a private operator environment. These commands do not load dotenv files. Use the intended project's session connection with TLS and server identity verification. Keep connection strings, database files and reports out of Git and logs.

[SQLAlchemy models](../backend/models.py) define both stores. Use a single canonical board per player and a single best proof per canonical shape. A lower rank wins. A tie keeps the existing proof. A losing game can still supply an independently verified improvement to a shape.

## Training cycle

Run these commands from the checkout root. The first command in each pair previews the transfer. Review the counts before applying it.

```bash
python -m tools.tablebase pull .howl/alphawolf.db
python -m tools.tablebase pull .howl/alphawolf.db --apply
```

Train or evaluate locally, with no PostgreSQL credentials in the worker environment. The default worker can also start offline from an empty file. To use another file, set `HOWL_TABLEBASE` to its absolute path and pass that path to the exchange commands. For evaluation without writes set `HOWL_TABLEBASE_READONLY=1`. Stop writers before verifying or exchanging a file.

```bash
python -m tools.verify_evidence .howl/alphawolf.db
python -m tools.tablebase publish .howl/alphawolf.db
python -m tools.tablebase publish .howl/alphawolf.db --apply
```

Pull copies checked shape proofs, their display credits and versioned AI grid bests. No player grid records, sessions, issues or moderation data cross into the worker. Keep the file private because shape credits can include names. Publish accepts verified AI improvements and credits computer-generated subgraphs to `computer`. Use a trusted worker. Replay verification establishes the rank, while the operator vouches for which model ran.

Both directions preserve better destination records. Each transfer checks candidate proofs and commits the destination transaction together. A failed transfer can leave an initialized empty file. Investigate failure, preview again and retry. A concurrent improvement can change the preview count. Check that the next preview is empty. There is no background mirroring or deletion propagation. Back up unpublished worker discoveries before replacing a file.

## One-time launch

The current production API still uses its previous schema. Keep it running until a coordinated switch. [Reviewed attribution and counts](CONSOLIDATION.md) cover scores only. Review any community issues separately before retiring old tables.

1. Recheck the two source exports for late writes. Rebuild the private candidate if either changed. Back up the deployment and test restoring to isolated storage. Use a staging database first.
2. Run the offline preview and the independent replay check below. Verify the name and score counts against the review. Save the SHA-256 printed by the preview privately.

   ```bash
   python -m tools.stage_scores .howl/phase18/launch.db
   python -m tools.integrity --snapshot .howl/phase18/launch.db
   ```

3. With the staging connection selected, load the reviewed file using its exact digest. This creates a fresh `howl` schema. It refuses to overwrite an existing one. The tool copies only players, best runs and the dictionary. It allocates new replay IDs in source order and checks attribution, every score and every shape before commit. Old replay URLs are outside this migration.

   ```bash
   python -m tools.stage_scores .howl/phase18/launch.db --apply "$REVIEWED_SHA256"
   ```

4. Keep `howl` outside the public Data API. Restrict schema, table and sequence privileges to the appropriate server and maintenance roles. Test that anonymous and client roles cannot write. The API checks table and column names at startup. It creates tables only in an empty development SQLite database.
5. On staging, verify returning names, tied standings, the 1×1 record, AI filters, a new submission, concurrent improvements, proof lookups, backup and rollback. Check timings and query plans on the full dataset. Complete [rollout checks](INTEGRITY.md#deferred-checks-before-rollout).
6. After approval, pause submissions and repeat the source comparison and load for production. Switch the frontend and API together. Smoke-test before resuming writes. Roll back to the prior app and schema while writes remain paused if any check fails. After writes resume, preserve and reconcile new scores before a rollback.

After acceptance retire the temporary staging and recovery tools. Keep one private backup outside the checkout. Future schema changes should include a reviewed forward change, a restore test and checks against both database engines. Never replace the hosted database from a worker file.
