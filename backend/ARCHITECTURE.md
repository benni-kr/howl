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
2. On completion, `POST /api/submit_solution` receives the action history and claimed rank. The [game route](routes/game.py) canonicalizes the grid orientation and checks for a previous record for that solver.
3. [The subgraph service](services/subgraph_service.py) replays the run, rejects incomplete results, stages shape updates and flushes the session. A flush alone does not commit the transaction.
4. The route checks rank equality and commits a first or improved personal record. With an unchanged personal best the route returns the old record without committing pending shape updates. The database enforces one entry per grid and solver. No proof of global optimality is required.

## The [replay engine](../core_engine/core_engine/replay_engine.py)

### Purpose

When a player wins, the frontend sends a flat log of actions (`cutsApplied`). The backend replays this log on a fresh $m \times n$ grid to reconstruct the exact tree of intermediate subgraphs. This tree is then scored bottom-up.

### Input and scoring

The compact format stores `t` for the action type and `v` for coordinates. For example, the following 2×2 diagonal cut scores 3.

```json
[
  {
    "t": "c",
    "v": [
      [0, 0],
      [1, 1]
    ]
  }
]
```

The core also accepts verbose historical actions. See the [shared examples](../docs/PHASE_0.md#shared-examples) for expected components and inherited costs. Each step operates on the list of active tree nodes.

| Action              | Current matching and scoring                                                                                                                                                                                                                            |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cut (`c`)           | Select the component containing the cut set. Remove those vertices, split by four-way adjacency and attach the connected components as children. The node costs the number cut plus the largest child rank, or just the cut size when no child remains. |
| Vaporize (`v`)      | Try the exact set of coordinates, then a component containing the first target vertex. Use the submitted `r` value.                                                                                                                                     |
| Ignore (`i` or `s`) | Use the same target matching as vaporize. Score the ignored node as zero.                                                                                                                                                                               |
| Remaining leaf      | A singleton costs one. An unfinished larger leaf returns the sentinel `999999`.                                                                                                                                                                         |

**Validation limits.** A missing target can raise `ValueError`. The current shortcuts still depend on caller-provided information and skip proof of the referenced ranking or embedding. A replay match alone cannot certify the run. The frontend filters redundant historical singleton actions. Keep original data when testing compatibility with old recordings.

## Canonical Hash Algorithm

Every subgraph shape is identified by a **canonical hash** that is invariant under translation, rotation ($0^\circ/90^\circ/180^\circ/270^\circ$), and reflection.

[generate_canonical_data](../core_engine/core_engine/hashing.py) normalizes each of the eight orientations to minimum x and y of zero. It sorts coordinates, joins them as `x,y|x,y|...` and picks the lexicographically smallest string. It returns this `shape_str`, its MD5 digest and the transformation metadata. `generate_canonical_hash` returns only the digest. A 2×2 square yields `0,0|0,1|1,0|1,1`.

The `shape_str` is explicitly stored in the `subgraph_dictionary` database table alongside the hash. This allows the backend to retain the exact normalized geometry of every discovered subgraph, enabling features like visualization grids without requiring the frontend to re-calculate geometries from raw game replays.

The UI uses `getLocalGraphFingerprint` as a position-dependent key for its local shape cache. Database lookup uses the canonical key computed by the API.

## The subgraph dictionary and mathematical bounds

A dictionary entry stores the best reported rank for a shape and may include a supporting replay. The API matches the requested geometry and [rechecks small-shape evidence](../docs/SCORING_RULES.md#small-shape-optimality) before returning a hit. Unverified small records are withheld. Larger records are provisional and cannot trigger the Abacus. The stored flag alone never proves exactness.

The [leaderboard matrix](../frontend/src/components/leaderboard-page/MatrixView.tsx) and [AlphaWolf](../alphawolf/bounds.py) calculate reference bounds separately. A gap to a lower bound can remain positive even for an optimal score. The gap indicates uncertainty about possible improvement.

## Database Schema

### `grid_solutions`

| Column       | Type     | Description                        |
| ------------ | -------- | ---------------------------------- |
| id           | INTEGER  | Primary key                        |
| m            | INTEGER  | Grid width                         |
| n            | INTEGER  | Grid height                        |
| rank         | INTEGER  | Best achieved rank for this solver |
| solver_name  | TEXT     | Player alias                       |
| cut_sequence | JSON     | The full action log                |
| created_at   | DATETIME | Submission timestamp               |

**Unique constraint:** `(m, n, solver_name)` — one entry per player per grid.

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

Follow the [snapshot and restore procedure](../docs/PHASE_0.md#take-and-restore-a-sqlite-snapshot) before running maintenance on a disposable copy. The `sanitize_db.py` script compares stored runs with replay results. Its `--destructive` option can delete rows. The `sanitize_ghost_ops.py` script identifies redundant singleton actions. Use `--dry-run` for inspection. Its file copy during execution does not replace a tested SQLite backup.

## Authentication and permissions

[Login](routes/auth.py) supports shared admin and guest credentials. Game and leaderboard routes require a bearer token. The issue handlers currently have no matching token dependency. Review [the outstanding access-control work](../docs/BACKLOG.md#reliability-and-attribution) before relying on application permissions. Use local test credentials and disable outbound notifications for experiments.
