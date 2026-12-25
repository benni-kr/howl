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

Both directions preserve better destination records. Each transfer checks candidate proofs and commits the destination transaction together. A failed transfer can leave an initialized empty file. Investigate failure, preview again and retry. A concurrent improvement can change the preview count. Check that the next preview is empty. There is no background mirroring or deletion propagation. For a large publish, pause website score writes during the transfer to avoid competing locks across many boards. Back up unpublished worker discoveries before replacing a file.

## One-time launch

The launch candidate uses a fresh schema without the retired credit-decision table. The current production API still uses its previous schema. Keep it running until a coordinated switch. [Reviewed attribution and counts](CONSOLIDATION.md) cover scores. The maintainer approved retaining unresolved community reports and leaving closed reports in the existing private backup. Verify any late report changes alongside late score changes.

1. Recheck the two source exports for late writes. Rebuild the private candidate if either changed. Back up the deployment and test restoring to isolated storage. Use a staging database first.
2. Run the offline preview and the independent replay check below. Verify the name and score counts against the review. Save the SHA-256 printed by the preview privately.

   ```bash
   python -m tools.stage_scores .howl/phase19/reviewed-launch-simple.db
   python -m tools.integrity --snapshot .howl/phase19/reviewed-launch-simple.db
   ```

3. With a private staging connection selected, load the reviewed file using its exact digest. This creates a fresh `howl` schema. It refuses to overwrite an existing one. The tool copies players, best runs, the dictionary and reviewed unresolved issues. It allocates new replay and issue IDs in source order and checks attribution, every score, every shape and issue fields before commit. Old replay URLs are outside this migration; resolve issue references during review. Use the synthetic file in the hosting rehearsal below when a preview is publicly reachable.

   ```bash
   python -m tools.stage_scores .howl/phase19/reviewed-launch-simple.db --apply "$REVIEWED_SHA256"
   ```

4. Keep `howl` outside the public Data API. Restrict schema, table and sequence privileges to the appropriate server and maintenance roles. Test that anonymous and client roles cannot write. The API checks table and column names at startup. It creates tables only in an empty development SQLite database.
5. On staging, verify returning names, tied standings, the 1×1 record, AI filters, a new submission, concurrent improvements, proof lookups, backup and rollback. Check timings and query plans on the full dataset. Complete [rollout checks](INTEGRITY.md#deferred-checks-before-rollout).
6. After approval, pause submissions and repeat the source comparison and load for production. Switch the frontend and API together. Smoke-test before resuming writes. Roll back to the prior app and schema while writes remain paused if any check fails. After writes resume, preserve and reconcile new scores before a rollback.

After acceptance retire the temporary staging and recovery tools. Keep one private backup outside the checkout. Future schema changes should include a reviewed forward change, a restore test and checks against both database engines. Never replace the hosted database from a worker file.

## Local device preview

The local PostgreSQL restore and PostgreSQL 17 CI cover database correctness. The maintainer prefers to avoid a new hosted database. Use the same production frontend build and API with a disposable SQLite database for desktop and physical-device testing. Complete hosted configuration and Supabase role checks before the final production release.

From the Phase 1 checkout, activate the development environment and run:

```bash
python -m tools.device_preview
```

Open the printed URL on the computer. For testing on a phone, use `--host` with the computer's Wi-Fi IP address and connect both devices to the same trusted local network. Run the command in your own terminal and leave it running while testing. A connection refusal usually means the preview has stopped or the IP or port changed. Test using the phone's normal browser. Stop the server with Ctrl+C.

The [preview command](../tools/device_preview.py) builds the frontend with a relative API URL, seeds two tied synthetic players, a system best, a versioned AI best and an issue using the verified publication path, disables privileged logins and notifications, and removes its temporary files on normal exit. Existing databases and environment files are untouched. The [device checklist](PHASE_0.md#browser-and-device-checks) applies.

## Optional hosted preview rehearsal

The Supabase account's free project limit prevented creating an isolated staging project on 23 December 2026. No new hosted database is needed for Phase 1 device testing. If a separate hosted rehearsal becomes useful later, a [Render Free PostgreSQL database](https://render.com/docs/free#free-postgres) is an alternative if a free slot and included usage remain available. It expires after 30 days. Keep production on Supabase and perform the Supabase-specific role and Data API checks before cutover. Check available free usage before provisioning services.

1. In Render create a new PostgreSQL database named `howl-staging` in the same region as the planned preview API. Choose Free. Use only its own connection credentials. Restrict its external access to the operator IP while preparing it.
2. Select the reviewed synthetic SQLite file `.howl/phase19/staging-demo-simple.db` in the Phase 1 working checkout. It contains two synthetic players tied on a 3×1 board, the 1×1 system record, one versioned AI record and one synthetic issue. Preview it, then load it into the new database using the Render **external URL** and the printed digest. Enter the URL through a hidden terminal prompt, with a verified TLS connection. Do not copy it into chat or a Git file. For a dashboard URL without query parameters, the following zsh example uses libpq's TLS settings.

   ```bash
   python -m tools.stage_scores .howl/phase19/staging-demo-simple.db
   (
     read -rs "HOWL_POSTGRES_URL?Staging external URL (hidden): "
     echo
     export HOWL_POSTGRES_URL
     export PGSSLMODE=verify-full
     export PGSSLROOTCERT="$(python -m certifi)"
     python -m tools.stage_scores .howl/phase19/staging-demo-simple.db --apply "$REVIEWED_SHA256"
   )
   ```

   Use the provider's [connection instructions](https://render.com/docs/postgresql-creating-connecting#external-connections). Check that any URL query options also require certificate and hostname verification. Remove external access after the rehearsal.

3. Create a separate Render Python web service on `phase-1/mathematical-integrity`, using the full repository as its root. Set the build command to `cd backend && pip install -r requirements.txt` and the start command to `cd backend && uvicorn main:app --host 0.0.0.0 --port $PORT`. Choose Free and disable automatic deployment if the preview is temporary.
4. Configure that service only. Set `PYTHON_VERSION=3.11.9`, `HOWL_LOAD_DOTENV=0`, `DATABASE_URL` to the new database's internal URL and `HOWL_ORIGINS` to the exact Vercel preview origin. Generate an independent `AUTH_SECRET` (at least 24 characters) and keep `DISCORD_WEBHOOK_URL` empty until a test-only Discord destination is approved.
5. In Vercel scope `VITE_API_URL=https://<preview-api-host>/api` to the Preview environment and the Phase 1 branch only. Redeploy that branch. Keep the existing Production variables and domains unchanged. Choose the [branch-specific environment](https://vercel.com/docs/git) rather than changing the default Preview URL for every branch.
6. On the two preview origins confirm startup, name-only entry, tied standings, AI filters, replay lookup, invalid-score rejection, same-name retries, a new submission, issue permissions and CORS rejection from an unlisted origin. Check that the Render proxy reports distinct client addresses without accepting arbitrary forwarded addresses. Use a test-only webhook to verify notification delivery if available. Use a real phone for touch, rotation, pan, zoom, split, undo/redo, review and replay; follow the [device checklist](PHASE_0.md#browser-and-device-checks).

Keep the full reviewed launch set offline until a private rehearsal or approved production provisioning. A public preview only needs synthetic records to verify compatibility. Remove the preview resources after the rehearsal and retain the recorded results. The actual Supabase schema, Data API exposure and role privileges remain explicit checks at production provisioning.
