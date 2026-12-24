# Contributing to HOWL

Start with the [local setup](README.md#set-up-a-checkout), [roadmap](docs/ROADMAP.md) and [operating guide](docs/PHASE_0.md). Check [database and output paths](docs/PHASE_0.md#data-and-output-locations) before running a job that can write results.

## Branches until AlphaWolf work begins

Keep `master` releasable. The temporary integration branch is `integration/pre-alphawolf`. It starts at the completed Phase 0 code, `2447ece`, which already includes `master` at `7d79464`. Phase 0.5 and the first scoring checks landed through pull requests #44 and #45.

**Phase 1 exception after #45.** Keep the remaining mathematical integrity work local on `phase-1/mathematical-integrity`, based on the merge of #45. Start each topic from that branch and fast-forward it after the topic passes verification. Once the Phase 1 exit checks pass, review the combined diff against the latest integration tip and open **one** pull request into `integration/pre-alphawolf`. Leave merging to the maintainer.

For other phases use the normal topic workflow.

1. Begin each reviewable change on its own branch from the latest tested integration tip. Good branch names describe a result, for example `fix/rank-evidence` or `test/replay-transpose`. Avoid a chain of branches where each phase waits on an unreviewed predecessor.
2. Keep commits focused. Separate formatting, behavior, dependency updates and documentation when each can stand alone. Write code, commit messages and documentation in English. Stage only the intended files and inspect `git diff --cached --check` and `git diff --cached --stat`.
3. Open a pull request **into the integration branch**. Include a minimal reproduction, the reason for the change, test evidence, known gaps and rollback steps for changes to stored data. Keep credentials, private snapshots and experimental checkpoints out of Git.
4. Review the diff and run CI on the proposed merge. Prefer a merge commit for a series of meaningful commits. Re-run checks on the combined tip and record the passing revision at each phase boundary. Avoid force-pushing shared branches.
5. For urgent production fixes branch from `master`, review and release the fix there, then merge `master` into integration. Regularly check for other drift even when no urgent fixes occur. Verify that preview deployments use disposable databases and disabled webhooks.
6. After Phase 4, review the entire release diff and rehearse migrations, recovery and browser/device journeys on a copy. Merge into `master` through a release pull request once the release checks pass. Preserve the history and retain the prior release as a rollback point. Start Phase 5 from that tested release. Retire the temporary integration branch after confirming the release.

Once both branches are published the normal start of a new topic looks like this.

```bash
git status --short --branch
git fetch origin
git switch integration/pre-alphawolf
git merge --ff-only origin/integration/pre-alphawolf
git switch -c fix/rank-evidence
```

If a branch already contains local work, commit it on the appropriate branch or keep it in a separate worktree before switching. Publishing branches, opening pull requests and merging releases are separate actions.

## Keep the implementation simple

Prefer the smallest understandable implementation that meets the agreed requirements. Avoid extra roles, ranking policies, storage tables and compatibility layers without a concrete need. Discuss user-visible policy changes with the maintainer first. Retire one-time recovery and migration tooling after cutover; keep the verifier and current regression tests.

## Verification

Run the following from the root with the shared environment active.

```bash
python -m tools.check
python -m playwright install chromium
python -m tools.check --browser
```

The first command runs all local checks except Chromium. Install the browser once per Playwright version. The browser check uses a synthetic origin. Preview and physical-device observations remain separate.

| Scope                            | Focused command                                                                                                                   |
| -------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Python lint and format           | `python -m ruff check` and `python -m ruff format --check`                                                                        |
| Python types                     | `frontend/node_modules/.bin/pyright --project pyrightconfig.json --pythonpath .venv/bin/python` on Unix                           |
| TypeScript and React             | `npm run typecheck --prefix frontend` and `npm run lint --prefix frontend`                                                        |
| Frontend and Markdown format     | `npm run format:check --prefix frontend`                                                                                          |
| Markdown structure and headings  | `npm run docs:lint --prefix frontend`                                                                                             |
| Workflow syntax                  | `actionlint .github/workflows/check.yml` with actionlint 1.7.7                                                                    |
| Backend deployment compatibility | In CI, Python 3.11.9 installs the Render requirements, opens `main:app`, then runs the API, example and recovery tests on SQLite. |

Use `python -m ruff format` or `npm run format --prefix frontend` to apply formatting. Review proposed edits before committing. The frontend lockfile also pins the JavaScript-based repository tools. Choose the root `.venv` for VS Code, keep Ruff for Python formatting and import fixes, and use Pylance with the shared Pyright configuration. Keep Prettier for TSX and CSS. Personal editor settings stay local.

## Review boundaries

Keep the core independent of the web framework, database and AI. Use qualified Python imports. Compare shared fixtures after changing a protocol or grid operation. Keep independent mathematical oracles separate from the production algorithms. A replay match does not prove optimality.

A known expected failure must name the exact outcome and its [backlog item](docs/BACKLOG.md). Do not skip whole suites or hide new diagnostics to make CI green. Record untested paths and avoid using a successful build as evidence of browser or touch behavior.
