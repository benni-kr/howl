# Identity, credit and historical records

A verified replay establishes the score. It cannot prove who thought of the moves or exclude outside assistance. The [verification rules](SCORING_RULES.md) govern mathematical evidence. The [standings service](../backend/services/standings.py) separately decides who receives credit.

## Permissions

Anyone can start a guest session, register or sign in. The server requires an active bearer session on every data route.

| Operation                                       | Guest                  | Player     | Evaluator | Administrator |
| ----------------------------------------------- | ---------------------- | ---------- | --------- | ------------- |
| Read verified results, replays and shape proofs | Yes                    | Yes        | Yes       | Yes           |
| Submit for verification                         | Yes                    | Yes        | AI        | Yes           |
| Earn competitive credit                         | Until logout or expiry | Persistent | No        | No            |
| Rename own display name                         | No                     | Yes        | No        | No            |
| Read and report community issues                | Yes                    | Yes        | No        | Yes           |
| Edit, reopen or delete issues                   | No                     | No         | No        | Yes           |
| Hold or restore competitive credit              | No                     | No         | No        | Yes           |
| Replace, delete or bulk import scores via HTTP  | No                     | No         | No        | No            |

Issues are visible to anyone with a guest session. Keep personal information, credentials and confidential appeals out of issue reports. The server records reporter and editor display names at the time of each action. Only a fixed event label and issue number go to Discord, via HTTPS to `discord.com/api/webhooks/` with redirects disabled.

## Sessions and names

- `POST /api/auth/guest` starts an eight-hour session with a fresh UUID and server-assigned name. `?guest=1` opens one-click play. The old public demo query still opens guest play. The client strips `token` and `access` before making API requests and never exchanges URL values for credentials. Retire old links and rotate any credentials distributed through them.
- `POST /api/auth/register` creates a player and starts a 24-hour session. `POST /api/auth/login` signs in with the original username. Use 2–20 ASCII letters, numbers, underscores or hyphens, including at least one letter or number. Passwords have 15–128 characters. The server hashes each with a separate random 16-byte salt and scrypt (N = 32768, r = 8, p = 3). Two concurrent hashes per process limit memory consumption. Password recovery and account merging are unavailable.
- `GET /api/auth/me` returns the actor. `PATCH /api/auth/alias` changes the display name. Names are case-insensitive, reserved to their first account, and separate from the server-generated ID. Earlier names remain reserved. Score views use the current display name. Each original replay retains its submission name. Historic aliases confer no account rights.
- The [client](../frontend/src/api/session.ts) holds the opaque token only in memory. Refreshing or closing a tab loses the token. Sign out explicitly with `POST /api/auth/logout` to revoke it immediately. Otherwise the server session lasts until its absolute expiry. A new guest session has a new identity and cannot claim earlier guest scores. The database holds only token digests and cleans expired rows at session issuance.
- Admin and evaluator sessions last one hour. Use separate credentials for the reserved `admin` and `evaluator` logins. Use a player account for persistent play. A session identifies an actor, with no assurance of a unique natural person. Multiple registrations and guest sessions are possible. Review suspicious activity before awarding anything of value.

## Which results count

Both writers use [the same run fields](../backend/run_record.py). Each `verified_runs` row pins the rules, canonical board, score, action log with embedded proofs, actor, role, submission name and optional parent. Shape discoveries and the compatibility best commit in the same transaction. The original `grid_solutions` table can still contain unverified histories. Never calculate standings from it.

1. **Research matrix** includes all new verified runs, including AI, forks, expired guests and disputed credit. Filters use recorded roles. The matrix shows the earliest personal best among tied solvers, then the lowest run ID for equal timestamps. The tooltip counts additional ties. The grid view shows up to 50 personal bests with shared positions. Replay links use `?run=ID` in the browser and `?run_id=ID` on the API. The submission response identifies the exact attempt with `run_id` even when `solution` returns a better personal best.
2. **Competition** considers original player and active guest submissions. All in-game shortcuts are legal and recorded as assistance. AI, administrative runs, declared forks and accounts under review are excluded before computing the best. Each tied actor earns one first place per grid. A rectangle and its transpose count once. Square-only mode filters both wins and total grids. Equal first-place and solved-grid counts share a position. Alphabetical ordering only stabilizes display. Guest expiry or logout recomputes eligibility on the next query, preserving the underlying replay.
3. **Forks** carry `fork` with `parent_id` and `prefix_steps`. An intermediate step of an existing verified replay must match the canonical action prefix on the same board. The continuation must differ and the full result must verify. The parent stays available through its immutable ID and submission name. New rows can only point backwards to existing runs. Exact retries for the same actor and canonical action log reuse the run ID. Conflicting parent metadata is rejected. Two people may independently play identical moves, especially on small boards. Undisclosed copying can still occur.
4. **Appeals** go privately to the maintainer with the replay link, reason and supporting evidence. Review the submitted log, any parent, timing and player explanation. An administrator can post `{"held":true,"reason":"case reference"}` to `/api/leaderboard/review/{run_id}`. This suspends the **entire actor's** competitive credit, including future runs. Record the outcome with a new decision using `held: false` to release. Only the latest decision applies. Preserve the private audit trail, use case references without personal details and communicate the outcome to the appellant. A release cannot renew an expired guest session. No evidence is deleted.

## Historical recovery

Keep the original, including unverified and invalid records. Preserve a restricted snapshot, its manifest and the old names and timestamps. Maintain read-only alias links for playback. The client labels historical replays unverified and disables forks from them. Historical or imported rows cannot enter the new standings by registering the same alias. The initial matrix may be sparse until rechecking is complete.

The [snapshot audit](SCORING_RULES.md#whole-snapshot-rehearsal) found 545 unresolved grids out of 568. Of those, 355 first need a saved construction and 190 first need a representative image. Phase 1.5 should recover shared proofs first. Recheck each candidate against the original geometry, actions, dependencies and score. Record the source row, status, missing information and reason. Keep unresolved evidence out of trusted rankings, reusable proofs and training targets.

If a newly found construction proves the same rank, store it separately and credit the reconstruction. Only mark an original attempt verified when its evidence supports that exact history. Preserve original discovery credit separately from reconstruction and account ownership. Verified imports belong in research with source and version recorded. Require independent ownership review before assigning competitive credit. Rehearse on a copy, compare standings and test rollback before any live migration. There is no automatic pruning or migration in Phase 1.4.

## Deployment checklist

- Back up the database and test restoration. Snapshots now include password hashes, session digests, reports and private review reasons. Restrict access. Never publish a full database or use it as a public training artifact. Revoke restored sessions before serving a restored database.
- Deploy frontend and backend together. Set `VITE_API_URL` to the HTTPS API base ending in `/api`. Set `HOWL_ORIGINS` to an explicit comma-separated list of trusted frontend origins including scheme and port. Add preview origins individually. Development defaults to localhost and 127.0.0.1 on port 3000. CORS controls browser access. Authentication and permissions are enforced independently.
- Replace previously shared passwords. Set `AUTH_SECRET` and optionally `EVALUATOR_SECRET` only on the backend, using distinct random secrets of at least 24 characters each. Missing, short or identical credentials disable the affected logins. Remove `GUEST_SECRET` and `VITE_GUEST_SECRET`. Keep `DISCORD_WEBHOOK_URL` empty for testing. Rotate exposed credentials and revoke affected sessions in storage. Changing a password alone can leave existing tokens valid until expiry.
- API startup creates missing tables. The standalone SQLite writer can add `verified_runs` to an older tablebase. No historical rows are backfilled. Use separate writable copies for experiments. Offline writers and maintainers have direct database access outside the web role model. Restrict these credentials and review imports offline.
- [Write limits](../backend/services/request_policy.py) per client address in a rolling minute are 30 authentication requests (4 KiB each), 15 issue requests (16 KiB), 360 shape lookups and 60 other writes (2 MiB each). The last 4,096 address and bucket combinations are tracked per process. Configure trusted proxy addresses and shared ingress limits before scaling across workers. Keep access logs private and suppress query strings, passwords, bearer headers and request bodies. Disable debug tracebacks.
- Verify with `python -m pytest -q backend/tests alphawolf/tests/test_replay_gatekeeper.py` and `npm test --prefix frontend`. Before rollout, rehearse PostgreSQL transaction isolation, concurrent writes, the actual proxy and origins, notification delivery to a test channel and interactive browser journeys.

Further reading includes OWASP guidance on [authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html), [sessions](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html), [password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) and [REST APIs](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html).
