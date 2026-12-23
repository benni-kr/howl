# HOWL - Hyper Optimizing Wolf's Logic

> 🎮 **Live Web App:** [https://howl-lovat.vercel.app/?guest=1](https://howl-lovat.vercel.app/?guest=1) _(1-Click Instant Guest Access)_

A highly responsive, web-based crowdsourcing game designed to solve the vertex $k$-ranking problem on grid graphs. By disguising rigorous mathematical bounding as a spatial puzzle, HOWL lets humans use their innate pattern recognition to contribute to open graph theory research.

<div align="center">
  <img src="docs/images/gameplay.png" alt="Gameplay Screenshot" width="600" />
</div>

## Features

- **Interactive Grid Visualizer**: High-performance PixiJS-based WebGL renderer featuring cut selection, split-view pane layouts, and responsive dynamic resizing.
- **Custom Grid Sizes**: Create or restart any grid up to $100 \times 100$.
- **Cut Set Management**: Toggle vertices for removal and explore permutations with full undo/redo history.
- **Batch Actions** let players reuse a solution for identical or contained shapes. The Abacus uses [checked optimality evidence](docs/SCORING_RULES.md#small-shape-optimality). Larger stored records and full-grid submissions still require separate verification.
- **The Magic Wand**: Encounter a shape the community has already solved? Click the magic wand icon to instantly "vaporize" it using the best known solution from our database.
- **Game Replays**: A full VCR-style replay engine. Watch community solutions, step through cut-by-cut, and observe the dynamic elimination tree construct the rank. Fork any replay to branch off and find a better score.
- **Leaderboard Matrix**: A robust matrix view of best scores across all grid sizes, including perfection gap analytics, linear density scaling, and top-solver standings.
- **Theming & Palettes**: Personalize your puzzle experience with customizable block color palettes and full light/dark mode support.

<div align="center">
  <img src="docs/images/leaderboard.png" alt="Leaderboard Screenshot" width="400" />
</div>

## Working on HOWL

Start with the [contribution and branch guide](CONTRIBUTING.md), [roadmap](docs/ROADMAP.md), [Phase 0 runbook and measurements](docs/PHASE_0.md) and [prioritized backlog](docs/BACKLOG.md). New games use [verified shortcut evidence](docs/SCORING_RULES.md#live-action-protocol-v2). Existing standings remain provisional until historical reconciliation in Phase 1.

| Area                                               | Responsibility                                                              |
| -------------------------------------------------- | --------------------------------------------------------------------------- |
| [core_engine/core_engine](core_engine/core_engine) | Pure Python graph operations, canonical symmetry hashes and replay          |
| [backend](backend)                                 | FastAPI routes, database sessions, models, services and maintenance scripts |
| [frontend](frontend)                               | React, Redux and PixiJS game, replay and leaderboard                        |
| [alphawolf](alphawolf)                             | Search, training, evaluation, model checkpoints and SQLite tablebase        |
| [fixtures](fixtures) and [tests](tests)            | Shared replays, recovery and maintenance checks                             |
| [tools](tools)                                     | Project checks, offline measurements, browser checks and SQLite snapshots   |

### Set up a checkout

Use Python 3.14.2 (`.python-version`), Node 26.13.1 (`.nvmrc`) and npm. Run from the repository root. One Python environment serves the API, AlphaWolf and editable core. On Linux the [CI workflow](.github/workflows/check.yml) installs the CPU build of Torch first to avoid pulling in GPU libraries.

```bash
# Create once in a new checkout
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
npm ci --prefix frontend

# Run again after changes
python -m tools.check
```

On Windows use `py -3.14 -m venv .venv` and `.\.venv\Scripts\Activate.ps1` in PowerShell, then the same installation and check commands. If you already use `backend/venv` on macOS or Linux, an optional `ln -s backend/venv .venv` at the root reuses it when `.venv` is absent. Skip the creation step in that case.

The local command runs Ruff, Python suites, [generated replay and mutation checks](docs/INTEGRITY.md), Pyright, TypeScript, ESLint, Prettier, Markdown linting, frontend tests, the browser fixture build, the production build and two isolated benchmark runs. For Chromium screenshots and visual assertions, install the [Chromium binary](docs/PHASE_0.md#browser-and-device-checks) and use `python -m tools.check --browser`.

### Run locally

In a terminal with the environment activated, use a local SQLite database. This example starts a development API without loading a developer's `.env` or using a real webhook.

```bash
mkdir -p .howl
HOWL_LOAD_DOTENV=0 DISCORD_WEBHOOK_URL='' DATABASE_URL=sqlite:///./.howl/dev.db \
  python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal at the root, run `VITE_API_URL=/api npm run dev --prefix frontend`. Open [local guest play](http://localhost:3000/?guest=1) or the [local API docs](http://127.0.0.1:8000/docs). Enter any player name to continue its shared standings, or play as a temporary guest. See [identity and credit](docs/ATTRIBUTION.md) for session limits and competitive rules.

The existing `cd backend` followed by `python -m uvicorn main:app --reload` still works. That command loads the configured database and webhook. Check the [database map](docs/PHASE_0.md#data-and-output-locations) before using it.

### Databases and historical recovery

[Database operations](docs/DATABASES.md) covers the hosted PostgreSQL schema, isolated SQLite development, AlphaWolf pull and publish, and the [reviewed launch set](docs/CONSOLIDATION.md).

The [Phase 1.5 rehearsal](docs/HISTORY_RECOVERY.md) checks an explicit pre-account snapshot, creates a separate research preview and verifies rollback. Keep its reports and databases private.

### Focused checks and AlphaWolf

```bash
python -m ruff check --fix
python -m ruff format
python -m pytest -q backend/tests
python -m pytest -q alphawolf/tests
python -m pytest -q tests
npm test --prefix frontend
npm run typecheck --prefix frontend
python -m tools.baseline
python -m alphawolf.train --help
python -m alphawolf.eval --help
```

Training and evaluation write locally. Publishing improvements to PostgreSQL requires an explicit transfer. Follow the [isolated run instructions](docs/PHASE_0.md#run-alphawolf-on-a-copy) before running jobs. For example, `--resume best` selects the best checkpoint from the configured run, `--resume` locates the latest generation and `--fresh` starts a new run.

## Deployment

The project has two deployment targets.

- **Frontend**: Deployed as a static Vite/React application (e.g. on Vercel). Expects a `VITE_API_URL` environment variable pointing to the backend.
- **Backend** runs FastAPI with persistent storage. Configure `HOWL_ORIGINS` for the frontend and rotate legacy secrets. Follow the [deployment checklist](docs/ATTRIBUTION.md#deployment-checklist) before switching the frontend and API together.

## Architecture

See [`alphawolf/ARCHITECTURE.md`](alphawolf/ARCHITECTURE.md) for a deep dive into the Reinforcement Learning pipeline, MCTS search, model benchmarking, and mathematical verification tests.

See [`backend/ARCHITECTURE.md`](backend/ARCHITECTURE.md) for a detailed technical overview of the backend server and its interactions with the shared core engine.

See [`frontend/ARCHITECTURE.md`](frontend/ARCHITECTURE.md) for details on the React/PixiJS rendering loop, Redux state management, and mobile-responsive layout.
