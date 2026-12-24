# Identity, credit and historical records

A verified replay establishes the score. It cannot prove who thought of the moves or exclude outside assistance. The [verification rules](SCORING_RULES.md) govern mathematical evidence. The [standings service](../backend/services/standings.py) separately decides who receives credit.

## Permissions

Anyone can play under a shared name without a password. The server requires an active bearer session on every data route.

| Operation                                       | Player     | Evaluator | Administrator |
| ----------------------------------------------- | ---------- | --------- | ------------- |
| Read verified results, replays and shape proofs | Yes        | Yes       | Yes           |
| Submit for verification                         | Yes        | AI        | Yes           |
| Earn competitive credit                         | Persistent | No        | No            |
| Rename a standings entry                        | No         | No        | No            |
| Read and report community issues                | Yes        | No        | Yes           |
| Edit, reopen or delete issues                   | No         | No        | Yes           |
| Hold or restore competitive credit              | No         | No        | Yes           |
| Replace, delete or bulk import scores via HTTP  | No         | No        | No            |

Issues are visible to any signed-in player or administrator. Keep personal information, credentials and confidential appeals out of issue reports. The server records reporter and editor display names at the time of each action. Only a fixed event label and issue number go to Discord, via HTTPS to `discord.com/api/webhooks/` with redirects disabled.

## Sessions and names

- There is no separate guest mode. Old demo and credential query parameters are stripped by the client before making API requests. Retire old links and rotate any credentials distributed through them.
- `POST /api/auth/player` accepts only `username` and issues a 24-hour session. Enter a name of 2–20 ASCII letters, digits, spaces, underscores or hyphens, including a letter or digit. Capitalization and repeated spaces do not create a second identity. The first spelling is preserved. Concurrent first visits share the same ID.
- Anyone can play under an existing name and improve its records. This is a trust decision for a small group of friends. The server verifies scores independently and refuses client-supplied roles, IDs and credit. Switching names leaves all previous scores in place. A competitive hold follows the shared name.
- `GET /api/auth/me` returns the actor. `POST /api/auth/login` is for administrators and evaluators only. Administrator, evaluator and system names are reserved. `god` is the noncompetitive 1×1 system record. `computer` credits generated subgraphs. AlphaWolf versions are separate AI identities.
- The [client](../frontend/src/api/session.ts) holds the opaque token only in memory. Refreshing or closing a tab loses the token. Sign out explicitly with `POST /api/auth/logout` to revoke it immediately. Otherwise the server session lasts until its absolute expiry. Player credit is independent of session lifetime. The database holds only token digests and cleans expired rows at session issuance.
- Admin and evaluator sessions last one hour. Use separate credentials for the reserved `admin` and `evaluator` logins. Use a player name for persistent play. A session identifies a name. Multiple people may play under one name and a person can use several names. Review suspicious activity before awarding anything of value.

## Which results count

Both writers use [the same run fields](../backend/run_record.py). Each `verified_runs` row pins the rules, canonical board, score, action log with embedded proofs, actor, role, submission name and optional parent. Grid and shape improvements commit in the same transaction. The first verified replay at a given best rank wins ties for that actor. Independently checked subgraph improvements survive a losing or tied attempt.

1. **Matrix** includes all verified bests, including AI, forks and disputed credit. Filters use recorded roles. The matrix shows the earliest personal best among tied solvers, then the lowest run ID for equal timestamps. The tooltip counts additional ties. The grid view shows up to 50 personal bests with shared positions. Replay links use `?run=ID` in the browser and `?run_id=ID` on the API. Both `run_id` and `solution` identify the retained personal best. A tie or loss returns `updated: false`.
2. **Top Solvers** considers original player submissions. All in-game shortcuts are legal. The stored shortcut flag describes actions visible in the saved replay. It makes no claim about outside help, so the UI does not distinguish shortcut users. AI, administrative runs, declared forks and accounts under review are excluded before computing the best. Each tied actor earns one first place per grid. A rectangle and its transpose count once. Square-only mode filters both wins and total grids. Equal first-place and solved-grid counts share a position. Alphabetical ordering only stabilizes display. Signing out or session expiry never affects competitive credit.
3. **Forks** carry `fork` with `parent_id` and `prefix_steps`. An intermediate step of an existing verified replay must match the canonical action prefix on the same board. The continuation must differ and the full result must verify. When a parent is superseded, its link expires. Existing forks keep the original parent alias and prefix length, so they remain ineligible for competition. An improved fork can replace the same actor’s competitive run. That actor then has no eligible run on the board until an original improves on the fork. New rows can only point backwards to existing runs. Exact retries for the same actor and canonical action log reuse the run ID. Conflicting parent metadata is rejected. Two people may independently play identical moves, especially on small boards. Undisclosed copying can still occur.
4. **Appeals** go privately to the maintainer with the replay link, reason and supporting evidence. Review the submitted log, any parent, timing and player explanation. An administrator can post `{"held":true,"reason":"case reference"}` to `/api/leaderboard/review/{run_id}`. This suspends the **entire actor's** competitive credit, including future runs. Record the outcome with a new decision using `held: false` to release. Only the latest decision applies. Preserve the private audit trail, use case references without personal details and communicate the outcome to the appellant. No evidence is deleted.

## Victory result

The API returns an `outcome` for the submitted, verified rank, even if an existing personal best is retained. The [shared publisher](../backend/run_record.py) compares the rank with the previous grid minimum across all current-rule verified runs and the previous personal best inside the same transaction. SQLite uses its write transaction; PostgreSQL serializes publication by canonical board, including an empty board. The response is returned only after commit. This does not claim a mathematical optimum or an exclusive competitive first place.

| Outcome              | Message                                 |
| -------------------- | --------------------------------------- |
| First solution       | First to solve this grid!               |
| Better grid record   | New grid record!                        |
| Better own record    | You beat your own record!               |
| Equal grid record    | You tied the record!                    |
| Equal own record     | You matched your own record!            |
| Personal improvement | New personal best!                      |
| Equal personal best  | You matched your personal best!         |
| Worse personal best  | Well played! Your personal best stands. |

The grid record takes precedence over personal-best messages. A newly saved fork also says that it was saved for research. Repeating a submission after it was saved can return a tie instead of the original record announcement. This is intentional: no duplicate result or new achievement is awarded. A later submission can improve the grid record before the UI refreshes.

## Returning players

The [reviewed launch set](CONSOLIDATION.md) uses ordinary player records. Enter the same name to see existing standings and improve a personal best. A recovered proof establishes feasibility. It may show a different route than the original play. Only the private comparison retains that distinction. No unsupported score enters the application. Test names are excluded.

## Deployment checklist

- Back up the database and test restoration. API snapshots can include session digests, reports and private review reasons. Restrict access. Never publish a full database or use it as a public training artifact. Revoke restored sessions before serving a restored database.
- Deploy frontend and backend together. Set `VITE_API_URL` to the HTTPS API base ending in `/api`. Set `HOWL_ORIGINS` to an explicit comma-separated list of trusted frontend origins including scheme and port. Add preview origins individually. Development defaults to localhost and 127.0.0.1 on port 3000. CORS controls browser access. Authentication and permissions are enforced independently.
- Replace previously shared passwords. Set `AUTH_SECRET` and optionally `EVALUATOR_SECRET` only on the backend, using distinct random secrets of at least 24 characters each. Missing, short or identical credentials disable the affected logins. Remove `GUEST_SECRET` and `VITE_GUEST_SECRET`. Keep `DISCORD_WEBHOOK_URL` empty for testing. Rotate exposed credentials and revoke affected sessions in storage. Changing a password alone can leave existing tokens valid until expiry.
- Follow [database operations](DATABASES.md) to prepare a fresh schema and verify the evidence. Keep direct SQL and maintenance credentials out of the web client and worker processes.
- [Write limits](../backend/services/request_policy.py) per client address in a rolling minute are 30 authentication requests (4 KiB each), 15 issue requests (16 KiB), 360 shape lookups and 60 other writes (2 MiB each). The last 4,096 address and bucket combinations are tracked per process. Configure trusted proxy addresses and shared ingress limits before scaling across workers. Keep access logs private and suppress query strings, passwords, bearer headers and request bodies. Disable debug tracebacks.
- Verify with `python -m pytest -q backend/tests alphawolf/tests/test_replay_gatekeeper.py` and `npm test --prefix frontend`. Before rollout, rehearse PostgreSQL transaction isolation, concurrent writes, the actual proxy and origins, notification delivery to a test channel and interactive browser journeys.

Further reading includes OWASP guidance on [authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html), [sessions](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html), [password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) and [REST APIs](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html).
