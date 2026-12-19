# Phase 0 · Reproducing HOWL

18 December 2026 · [Roadmap](ROADMAP.md#phase-0) · [Backlog](BACKLOG.md) · [Measurement record](baselines/phase-0.json)

**Status** — The local verification command, cross-language examples, SQLite recovery and repeated CPU measurements passed. Chromium execution, a desktop playthrough and a physical phone recording remain open. No deployed service or production database was tested or changed. Results describe the implementation at this point in development. They cannot establish that an old result is valid or optimal.

This record preserves the original measurements and test counts. See [Phase 0.5](PHASE_0_5.md) for updated tooling and the [branch guide](../CONTRIBUTING.md) for the current process.

## Run the checks

After [installing the pinned development environment](../README.md#set-up-a-checkout), run from the project root.

```bash
python -m tools.check
```

| Stage            | What a pass establishes                                                                                                                                                                                     |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Ruff             | Lint, import order and formatting agree with [ruff.toml](../ruff.toml). No auto-fixes run in the check.                                                                                                     |
| Python           | Tests collect with either package first. Separate processes passed 19 backend, 60 AlphaWolf and 14 cross-project tests. The one expected failure is the [three-cell optimality defect](BACKLOG.md#math-01). |
| Frontend         | TypeScript accepts the app and browser fixture. Node runs 12 tests against bundled project modules. The browser fixture and production app both build.                                                      |
| Reproduction     | Two new Python processes independently rebuild the seed database, submit a synthetic solution, time the same workloads and replay the AI results. The command fails if their inputs or scores differ.       |
| Optional browser | `--browser` adds the [Chromium checks](#browser-and-device-checks). A successful build alone leaves this stage untested.                                                                                    |

Outputs are ignored under `.howl/`. To inspect the expected failure directly run `python -m pytest -q -rx tests/test_optimality.py`. The next check replaces `baseline-1.json`, `baseline-2.json` and generated browser files. The production build uses a temporary output directory. Review timings by workload. There is no wall-clock threshold and the two-run comparison does not enforce a fixed historical score. Preserve the reference JSON when a later change intentionally improves a score.

**Local verification environment.** Python 3.14.2, Node 26.13.1 and Ruff 0.17.6. A second working tree was assembled from tracked files plus the pending additions, excluding ignored files. It used the existing Python environment and `npm ci --offline` with a fresh dependency directory. The clean copy had no project database, developer configuration or checkpoint sidecars. It reproduced the inputs and scores and left no SQLite files. Dependency resolution was checked locally against installed Python packages. A fresh Linux install and the browser job await the first [CI run](../.github/workflows/check.yml).

### Code layout and editor behavior

The Python packages stay in their existing directories. API code uses `backend.models` and the network uses `alphawolf.models.net`. Package-qualified imports remove the dependency on which test suite first imported `models`. Direct CLI entry points still work, and the editable `core_engine` package remains independent of the API, database and Torch. From the root prefer `python -m alphawolf.train` and `python -m uvicorn backend.main:app`.

Use the same root `.venv` for the terminal and VS Code. This checkout links it to the existing `backend/venv`. New checkouts can create it directly. The Python formatter is `charliermarsh.ruff` with `ruff.path` pointing at `${workspaceFolder}/.venv/bin/ruff` on Unix. Let Ruff handle explicit fixes and import sorting on save. Keep generic import organization disabled to avoid competing edits. No personal editor settings are tracked. Ruff formats Python across all three packages. In [requirements-dev.txt](../requirements-dev.txt), update its pin alongside any formatting changes so CI agrees with the editor. Deployment dependencies remain separate.

## Data and output locations

Decide the target **before starting a process**. The API engine and auth settings are initialized at import time. Use absolute paths for experiments. A relative SQLite path resolves from the launch directory.

| Process      | Reads and writes                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| API          | [database.py](../backend/database.py) reads `DATABASE_URL` from the environment, with dotenv fallback unless `HOWL_LOAD_DOTENV=0`. Default `sqlite:///./howl.db` points to `backend/howl.db` from `backend/` and a different `howl.db` from the root. The API also supports PostgreSQL with the deployment driver. Startup creates missing tables. Submissions can update both solutions and reusable shapes. Issues and moderation have separate writes. |
| AlphaWolf    | [tablebase.py](../alphawolf/db/tablebase.py) uses `HOWL_TABLEBASE`, then the process's SQLite `DATABASE_URL`, then the absolute path to `backend/howl.db`. It does not load the API dotenv file. A non-SQLite URL requires an explicit SQLite tablebase. Training and evaluation can update scores and shapes. Set `HOWL_TABLEBASE_READONLY=1` for readers. `query_db` always opens read-only.                                                            |
| Artifacts    | `HOWL_RUN_DIR` selects `checkpoints/` and `logs/` within that directory. Otherwise training uses `alphawolf/models/checkpoints/` and `alphawolf/logs/`. Benchmark caches can be created beside model files. Run promotion only on copied checkpoints. Set the tablebase separately to isolate database writes.                                                                                                                                            |
| Maintenance  | `migrate_db` and `migrate_sequences` read the process URL directly. `migrate_md5`, `migrate_shapes`, `migrate_rank4_induction` and `sanitize_db` import the API database configuration. `migrate_canonical_grids` and `sanitize_ghost_ops` default to `backend/howl.db`. `seed_generator` emits SQL to stdout only when invoked. Review each script before use, especially those with fixed paths. Rehearse on a copy.                                    |
| Tests        | The [root test environment](../conftest.py) disables dotenv, substitutes test secrets, disables Discord and overrides inherited database locations before collection. Each API client and AI test gets disposable storage. The AI fixture resets cached connections and redirects checkpoints and logs. A test loading the tracked model disables its benchmark cache.                                                                                    |
| Measurements | [baseline.py](../tools/baseline.py) creates a disposable API database and a read-only copy of its seed data for AlphaWolf. No real player rows or configured webhook are needed. The frontend unit and browser fixtures use synthetic local inputs.                                                                                                                                                                                                       |

The populated local database for the backend-directory launch was `backend/howl.db`. The root `howl.db` and older `test.db` are separate files. The check never depends on any of them. A PostgreSQL deployment needs its own backup and restore rehearsal before a migration. The SQLite tool cannot snapshot PostgreSQL.

### Take and restore a SQLite snapshot

Use new paths for every invocation and keep the data private. From the root with an existing local database, run the following in a Unix shell. On a fresh checkout, start the [local API](../README.md#run-locally) once to create the schema and substitute `.howl/dev.db` for `backend/howl.db` below.

```bash
umask 077
python -m tools.snapshot backup backend/howl.db .howl/example-snapshot
python -m tools.snapshot restore .howl/example-snapshot .howl/example-restore.db
HOWL_TABLEBASE="$PWD/.howl/example-restore.db" python -m alphawolf.query_db
```

[The snapshot utility](../tools/snapshot.py) opens the source read-only and uses SQLite's online backup API to include committed data still in the write-ahead log. It checks integrity, foreign keys and required tables. The manifest contains schema SQL, row counts, user version and the snapshot SHA-256. The backup directory must be new. A restore verifies the checksum first, refuses existing files or SQLite sidecars, then compares the recovered inventory. An incomplete folder without a manifest cannot be restored. Keep copies in protected storage outside this working tree for actual disaster recovery. Git ignores are no protection against disk loss.

**Local drill.** A private snapshot in `.howl/phase0-local/` restored successfully to a fresh file. The temporary restore was removed after validation. The snapshot, its manifest, read-only copies of `best_model.pt` and `config.json`, and a private `research.json` with checkpoint hashes remain local. The SQLite user version was 0. Preserve the schema in the manifest to identify this layout.

| Table                 | Local snapshot | Reproducible seed | Identity                                                            |
| --------------------- | -------------: | ----------------: | ------------------------------------------------------------------- |
| `grid_solutions`      |            568 |                 0 | ID, unique grid dimensions and solver                               |
| `subgraph_dictionary` |         13,091 |             2,221 | Canonical hash, geometry, rank, optimality flag and optional replay |
| `issues`              |              6 |                 0 | ID, issue text, status, attribution and change history              |

[The recovery regression](../tests/test_snapshot.py) starts with a synthetic 5×1 solution and a referenced three-cell path in a WAL database. After backup the path is removed from the source. The test restores both tables, resolves the dependency by geometry, replays the path at rank 2 and recovers the grid at rank 3. Checksum failure and overwrite attempts must fail. [Maintenance tests](../tests/test_maintenance.py) also check quiet imports and two passes of the legacy sequence migration on both tables, keeping rows with unrecognized actions intact.

**Recovery procedure.** Stop writers before switching to a recovered database. Keep the original and the verified backup intact. Point the API and workers at the new absolute paths, restart to clear connections, verify counts and replay representative records before accepting writes. If validation fails, keep writes stopped and return to the previous configuration. Reconcile any intervening submissions before switching again.

### Run AlphaWolf on a copy

For a repeatable read-only evaluation use `python -m tools.baseline`. The regular evaluation CLI publishes discoveries. For training or evaluation, use a **new writable restore** and copied weights. These commands assume the example snapshot above and stop on an existing destination.

```bash
(
  set -eu
  umask 077
  export HOWL_RUN_DIR="$PWD/.howl/experiment-01"
  export HOWL_TABLEBASE="$HOWL_RUN_DIR/tablebase.db"
  export HOWL_TABLEBASE_READONLY=0
  mkdir "$HOWL_RUN_DIR"
  mkdir "$HOWL_RUN_DIR/checkpoints"
  python -m tools.snapshot restore .howl/example-snapshot "$HOWL_TABLEBASE"
  cp alphawolf/models/checkpoints/best_model.pt "$HOWL_RUN_DIR/checkpoints/"
  cp alphawolf/config.json "$HOWL_RUN_DIR/"
  python -m alphawolf.eval --m 4 --n 4 --games 1 --sims 20
  # Optional training in the same subshell
  # python -m alphawolf.train --resume best --generations 1 --games-per-gen 2 --workers 1
)
```

The copy of `config.json` records the settings. Training reads the project's `alphawolf/config.json` and CLI overrides. Record overrides with the run. Keep each experiment's replay buffer, checkpoints, cache and logs together. The normal evaluation CLI uses exploration and upserts, so its score can differ from the frozen greedy measurement.

This procedure was exercised on a disposable restore. One evaluation wrote a grid record, moving its count from 568 to 569. The original databases and best model retained their pre-check SHA-256 values.

## Shared examples

[replays.json](../fixtures/replays.json) is synthetic and versioned with the source. Keep IDs stable. [Python](../tests/test_examples.py) checks the original and canonical orientations and reconstructs component states. [Node](../frontend/tests/unit.mjs) uses the real TypeScript decoder, singleton filter and local graph operations. A separate Redux test follows a bank swap through undo and redo.

Each case records its origin, `grid` as `[m,n]`, compact or historical `moves`, and either `score` or `reject`. Coordinates use `0 ≤ x < m` and `0 ≤ y < n`. Each `states` entry lists the remaining components after one visible action, ordered by smallest cell. Each pair contains the inherited rank and a sorted list of cell IDs `x*n+y`. Singletons are already scored and removed. An empty list means no live component remains. `swapAfter` is a one-based UI step.

| Examples                           | What to keep stable                                                                                                                 |
| ---------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `diagonal`, `legacy-singletons`    | The 2×2 diagonal scores 3. A 1×3 middle cut scores 2 in one visible step even with historical singleton actions.                    |
| `transpose`, `bank-swap`, `nested` | Asymmetric geometry, preserved inherited ranks across branch changes and a three-level split                                        |
| `mirror`, `subset`, `saved-path`   | Current shortcut behavior and the dependency used for recovery. Phase 1 must verify the supporting evidence.                        |
| `unfinished`, `absent-vertex`      | Distinguish an incomplete board from an invalid target. The fixtures name outcomes even where current code uses a numeric sentinel. |

Add a case with manually checked states before fixing a rule. Run both suites. For new evidence requirements keep the historical input and add a separate expected outcome for strict validation.

## Measurements

The [reference JSON](baselines/phase-0.json) captures run 1 on Darwin arm64, 10 logical CPUs. Its base revision is `7d79464`. The source fingerprint includes relative paths and bytes of non-test Python files in the core package, backend, AlphaWolf and tools, including uncommitted changes. It excludes the frontend. The JSON separately identifies weights, config, seed SQL and replay examples by SHA-256. Compare those inputs before interpreting performance. Check out the matching source and use the exact package pins for a historical comparison.

| Square side | Local graph split p50 / p95, ms | In-process shape request p50 / p95, ms |
| ----------: | ------------------------------: | -------------------------------------: |
|           5 |                     0.05 / 0.07 |                            1.65 / 2.11 |
|          20 |                     0.56 / 0.78 |                            2.16 / 2.61 |
|          50 |                     3.83 / 4.68 |                            3.87 / 4.08 |
|         100 |                   13.97 / 24.81 |                           9.88 / 23.51 |

- Node times `executeCutLocal` on a center-line removal after three warmups. The app builds the graph outside the timed section. Rendering, animations, Redux and input latency are excluded.
- FastAPI's test client posts one full square to `/api/check_shapes`, including JSON processing, canonicalization and the database call. The test covers local SQLite. Network, deployed service latency and PostgreSQL are unmeasured.
- The SQLite single-key lookup took 0.007 / 0.009 ms. The 79-cut 80×1 core replay took 7.70 / 16.53 ms and returned 80. The synthetic 2×2 API submission returned 3.
- For each Python workload above the report separates the first timing from 20 additional samples. Both suites use the 10th and 19th sorted samples for p50 and p95. Short samples are noisy. Do not sum separate workloads or infer dropped frames from these timings.
- Vite reported a 1,588.69 kB main JavaScript chunk, 480.32 kB gzip. This exceeds the existing warning threshold. Track load time and actual usage before moving code between bundles.

### AlphaWolf 2.3 reference

The runner builds the SQLAlchemy schema, loads the tracked [seed SQL](../backend/scripts/seed.sql) with the PostgreSQL JSON cast removed, then takes a consistent read-only snapshot before writing the example grid. Seed identity is its digest. Historical provenance and optimality flags remain unverified. The larger private snapshot is reserved for recovery and research. Public runs need only repository inputs.

Python, NumPy and Torch use seed 42. CPU inference uses one thread, greedy selection, no exploration noise, 20 simulations and batch size 1. Each board runs once per process. The timer excludes model loading. Both processes returned the following provisional scores, including the same number of played moves. The current replay engine recomputed each score.

| Board | Rank | Moves | Run 1, ms |
| ----- | ---: | ----: | --------: |
| 4×4   |    7 |     5 |    144.60 |
| 4×5   |    9 |     6 |    155.05 |

This small sample checks repeatability. It cannot certify optimality, estimate strength across larger grids or justify promoting a model. Keep the weights fixed while measuring the verifier and expand the comparison set in Phase 5.

## Browser and device checks

```bash
python -m pip install -r requirements-browser.txt
python -m playwright install chromium
python -m tools.check --browser
```

On Linux CI installs Chromium with `--with-deps`. [The fixture](../frontend/tests/browser.tsx) uses a local store, synthetic responses and a memory router. [The runner](../tools/browser_check.py) intercepts requests, checks a 79-step replay and exercises center selection, cut, undo and redo on 5×5. It checks canvas bounds, both default tile colors and uncaught errors at 1440×1000 and 390×844. CI retains only the two reports and the explicitly named desktop and narrow screenshots for ten days.

The fixture compiled locally. This environment could not launch the isolated browser or open the fixture, and no physical phone was available. No screenshots, touch results or frame times are claimed. Treat the narrow viewport as a layout check. The following recordings are still needed on desktop and a real phone.

| Journey             | Evidence to collect using a disposable API and synthetic alias                                                                                                     |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| First play          | Start as guest, create a 2×2 board, select the diagonal, cut, finish at 3 and submit once. Record focus, visible score and server acknowledgement.                 |
| Split and return    | Follow `bank-swap`, switch the active piece, finish, undo and redo. Capture the selected piece and bank after each transition.                                     |
| Replay and fork     | Locate the submitted run, step back and forward, fork, continue and reopen the original. Check the original score and action history.                              |
| Large board         | On 20×20 and 100×100 pan, zoom, select, split and undo. Record first paint, interaction latency, long frames and peak memory where available.                      |
| Access and recovery | Check keyboard navigation, touch targets, orientation, contrast and reduced motion. Interrupt a submission, retry once and check saved work and duplicate records. |

For each capture include the revision, device, OS, browser, viewport, pixel ratio, input method, connection and repeat count. Store recordings under ignored `.howl/`, omit credentials and personal information, and add sanitized observations to the [backlog](BACKLOG.md). Close roadmap item 0.4 only after reviewing both device classes.
