# HOWL Backend Architecture

> **Audience:** Future contributors and AI agents working on the HOWL backend codebase.

## Overview

The FastAPI server receives game histories, uses the pure Python core for replay and canonical geometry, and stores records through SQLAlchemy. See [the data map](../docs/PHASE_0.md#data-and-output-locations) for database selection, backup and test isolation. [Open mathematical incidents](../docs/BACKLOG.md#mathematical-incidents) limit what the stored scores establish.

| Layer                                                                           | Responsibility                                                     |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| [main.py](main.py) and [routes](routes)                                         | Startup, authentication, game requests, leaderboard and issues     |
| [core_engine](../core_engine/core_engine)                                       | Graph operations, hashing, normalization and replay scoring        |
| [services](services)                                                            | Subgraph updates and notifications                                 |
| [database.py](database.py), [models.py](models.py) and [schemas.py](schemas.py) | Database engine and sessions, persistent models and API data types |

## Data flow

1. The frontend keeps the player's action history in Redux. It requests uncached shapes from `POST /api/check_shapes`.
2. [The game route](routes/game.py) checks the original log and claimed rank with [the core submission verifier](../core_engine/core_engine/submission.py) before writing evidence. See [live action protocol v2](../docs/SCORING_RULES.md#live-action-protocol-v2).
3. [The subgraph service](services/subgraph_service.py) stages independently replayable discoveries. The route commits these, a verified replay and any improved personal score together. SQLite serializes the comparison with `BEGIN IMMEDIATE`. PostgreSQL uses row locks and one retry on an insert conflict. Hosted PostgreSQL behavior still needs a staging rehearsal.
4. Playback retains the assisted log. Reusable dictionary entries contain plain cuts, so a saved solution remains reproducible when its dependencies change. The historical [replay engine](../core_engine/core_engine/replay_engine.py) remains available for comparison with legacy behavior.

## Canonical Hash Algorithm

Every subgraph shape is identified by a **canonical hash** that is invariant under translation, rotation ($0^\circ/90^\circ/180^\circ/270^\circ$), and reflection.

[generate_canonical_data](../core_engine/core_engine/hashing.py) normalizes each of the eight orientations to minimum x and y of zero. It sorts coordinates, joins them as `x,y|x,y|...` and picks the lexicographically smallest string. It returns this `shape_str`, its MD5 digest and the transformation metadata. `generate_canonical_hash` returns only the digest. A 2×2 square yields `0,0|0,1|1,0|1,1`.

The `shape_str` is explicitly stored in the `subgraph_dictionary` database table alongside the hash. This allows the backend to retain the exact normalized geometry of every discovered subgraph, enabling features like visualization grids without requiring the frontend to re-calculate geometries from raw game replays.

The UI uses `getLocalGraphFingerprint` as a position-dependent key for its local shape cache. Database lookup uses the canonical key computed by the API.

## The subgraph dictionary and mathematical bounds

A dictionary entry stores the best reported rank for a shape and may include a supporting replay. The API matches the requested geometry and [rechecks small-shape evidence](../docs/SCORING_RULES.md#small-shape-optimality) before returning a hit. Unverified small records are withheld. Larger records need a checked construction for reuse and cannot trigger the Abacus. The stored flag alone never proves exactness.

The [leaderboard matrix](../frontend/src/components/leaderboard-page/MatrixView.tsx) and [AlphaWolf](../alphawolf/bounds.py) calculate reference bounds separately. A gap to a lower bound can remain positive even for an optimal score. The gap indicates uncertainty about possible improvement.

## Database Schema

### Verified runs and identity

The [shared writer](run_record.py) stores a single verified replay in `verified_runs` for each unique `(m, n, actor_id)` with `m >= n`. It checks all discoveries even on a tie or loss. The [shape writer](services/subgraph_service.py) keeps one independently replayable proof per canonical geometry. Both updates commit together.

[Standings](services/standings.py) use server-owned identities, current player names, active guest sessions and the latest credit decisions. A strict improvement receives a fresh ID. Superseded links expire. Forks keep their own proof, prefix length and original parent label. See [retention and historical recovery](../docs/CONSOLIDATION.md).

The old `grid_solutions` mapping is confined to offline [legacy inputs](scripts/legacy.py). New application schemas have no grid cache or shape revision table.

### `subgraph_dictionary`

| Column            | Type     | Description                                  |
| ----------------- | -------- | -------------------------------------------- |
| hash              | TEXT     | Canonical hash (primary key)                 |
| shape_str         | TEXT     | Origin-normalized representation of geometry |
| best_rank         | INTEGER  | Best known intrinsic rank for this shape     |
| is_optimal        | BOOLEAN  | Provisional optimality flag                  |
| best_cut_sequence | JSON     | The sequence to achieve best_rank            |
| discovered_by     | TEXT     | Player or AI alias                           |
| last_updated      | DATETIME | Timestamp of last modification               |

---

## Database Sanitization (`scripts/sanitize_db.py`, `scripts/sanitize_ghost_ops.py`)

Follow the [snapshot and restore procedure](../docs/PHASE_0.md#take-and-restore-a-sqlite-snapshot) before running maintenance on a disposable copy. Run `python -m backend.scripts.sanitize_db PATH` on a SQLite snapshot for a read-only [history audit](../docs/SCORING_RULES.md#whole-snapshot-rehearsal). The former destructive mode has been retired. For singleton cleanup, `sanitize_ghost_ops.py` defaults to inspection. Execution creates an exclusive SQLite backup and changes only rows whose original and revised histories verify to the same parent map.

## Authentication and permissions

[Session issuance](routes/auth.py) and [role checks](services/identity.py) protect the data routes. [Identity and credit](../docs/ATTRIBUTION.md) documents the role matrix, session expiry, request limits, configuration and review procedures.
