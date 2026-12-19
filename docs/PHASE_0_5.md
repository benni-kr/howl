# Phase 0.5 · Developer checks and branch plan

19 December 2026 · [Roadmap](ROADMAP.md#phase-05) · [Contributing](../CONTRIBUTING.md) · [Phase 0 baseline](PHASE_0.md)

## Decisions

Keep the monorepo. The API, pure Python engine, browser and AlphaWolf share examples and can change together when the replay format evolves. Split responsibilities inside those packages in the phases that have the right regression tests. The roadmap assigns the verifier, bounds catalog and seed evidence to Phase 1, the duplicate frontend graph builder and replay transitions to Phase 2, interaction and renderer work to Phases 3 and 4, and training module extraction to Phase 5.

Use `integration/pre-alphawolf` for the combined work through Phase 4. Both that branch and the first tooling topic start at the Phase 0 tip `2447ece`. Branch separately for each coherent change. Use pull requests into integration, review the combined build after merges, and perform the release review against `master` before starting Phase 5. The [branch guide](../CONTRIBUTING.md#branches-until-alphawolf-work-begins) includes the hotfix path.

## What changed

- **Types.** Pyright and Pylance use [one configuration](../pyrightconfig.json). The first pass raised 137 diagnostics, including missing optional browser libraries. The replay function now declares its actual pair of extracted ranks and root score. The API validates response models explicitly. AlphaWolf describes per-vertex maps separately from scalar features and handles PyG's dynamic batch subclass in one place. A missing gauntlet configuration now falls back to size 9. An empty evaluation produces a clear error.
- **Python versions.** Development stays on 3.14.2. SQLAlchemy 2.0.32 failed to load a nullable JSON annotation on that interpreter. The tested development pin is 2.0.59. The column remains nullable and the SQL schema is unchanged. The [Render job](../.github/workflows/check.yml) installs the deployment requirements from `backend/` on 3.11.9, starts `main:app` in a test client and runs API, shared replay and restore tests. A [regression test](../tests/test_deployment.py) compares the CI interpreter with `render.yaml`.
- **Python hygiene.** Ruff now checks common bug patterns, including captured loop variables and inconsistent iteration lengths. The FastAPI dependency marker has a narrow exception. The canonical coordinate representation, transformation order, digest algorithm, score calculation and training objective remain unchanged.
- **Frontend.** ESLint checks TypeScript and React Hooks. The first run exposed 43 findings. Fixes include stale callback dependencies, explicit API and Redux types and removing an unused debug reducer that could construct invalid board state. Prettier changes are isolated from the functional changes. The npm lockfile pins the repository tools alongside the frontend dependencies.
- **Documentation.** Prettier formats project Markdown. Markdownlint checks structure and anchors. Long equations and tables are allowed. The historical benchmark JSON, replay fixtures, editor metadata and developer data are outside the formatting command.
- **CI.** The local command includes the type, lint, formatting, build, replay and measurement checks. CI also runs actionlint and Chromium. Browser Python libraries are part of the development install. The browser binary is a separate download.

## Verification and remaining evidence

The local development run covers both Python collection orders, AI training tests, the API, cross-language replay cases, recovery, frontend tests, production compilation and two fresh benchmark processes. On Python 3.14.2, 94 tests passed and one failed as expected. All 12 frontend tests passed. Pyright reported zero errors and warnings. A fresh npm installation with an empty cache installed 299 packages. The historical [optimality failure](BACKLOG.md#math-01) remains visible for the empty tablebase. The seeded control retained rank 2 for the same path.

The Render-runtime rehearsal used SQLite, the actual Python 3.11.9 interpreter and the dependencies declared for deployment. It exercised the ASGI startup and passed 30 tests. The resolved Starlette version warns about its HTTP client dependency. Keep the 3.11 job separate so deployment dependency drift remains visible. This does not exercise hosted PostgreSQL or network latency.

The [first hosted run](https://github.com/benni-kr/howl/actions/runs/50467869353) passed workflow linting. Both Python jobs stopped at setup because Ubuntu 26.04 lacked the two exact interpreters. Both jobs now target Ubuntu 24.04. When updating a runner or Python version, check the Linux x64 entries for both releases in the [setup-python manifest](https://raw.githubusercontent.com/actions/python-versions/main/versions-manifest.json) and rerun both jobs.

Actionlint 1.7.7 validated the workflow locally. The Playwright fixture compiled and Chromium installed. The macOS sandbox denied the browser's Mach port registration before a page loaded. Review a successful hosted run and both screenshots before closing the browser item. A narrow viewport still leaves the desktop and physical-phone journeys in the [device checklist](PHASE_0.md#browser-and-device-checks) open.
