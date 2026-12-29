# Phase 2 · Reliability and maintainability

[Roadmap](ROADMAP.md#phase-2) · [Backlog](BACKLOG.md) · [Frontend architecture](../frontend/ARCHITECTURE.md)

Phase 2 begins at `f4f8341`, the merge of PR #46 into `integration/pre-alphawolf`.
Keep the accepted Phase 1 scoring, name-only player entry, standings and data retention rules unchanged. Use separate reviewable topics. Test with synthetic data; do not write to the live database.

## Player journeys · first fixes

| Case                                                   | Failure in the Phase 1 implementation                                                                                                                              | Fix and regression                                                                                                                                                                                              |
| ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Change leaderboard filters while a response is pending | A late response can replace the selected filter's results.                                                                                                         | Match the response to the current request and retire superseded effects. Resolve the newer AI request before the older human request in the browser fixture.                                                    |
| Open a specific grid with a slow request               | The background matrix and the grid drawer share one loading flag. The matrix response can expose empty or previous grid records while the drawer is still loading. | Independent request states; change grids, complete the matrix first and deliver the previous grid response last.                                                                                                |
| Lose the connection while loading records              | A rejected promise has no error handler; a failed list can stay in its loading state.                                                                              | Show an error and retry the same view. Inject a network rejection, then a successful response.                                                                                                                  |
| Open an invalid grid link                              | Parsed dimensions are passed to game creation without checking the supported range.                                                                                | Permit only integer dimensions in the existing range 1–100. Verify that an out-of-range link cannot fetch a grid or offer Play Now.                                                                             |
| Restart during a cut animation                         | An old timeout uses the current Redux board, including a replacement game.                                                                                         | Invalidate the animation on a foreign board transition. Restart a 1×3 path during each of the two animation stages and check that the replacement Redux state is unchanged after the timers would have expired. |
| Leave the game during a cut                            | The committed cut remains in an intermediate state while delayed callbacks are still pending.                                                                      | On unmount, finish the accepted cut synchronously without component updates. Leave a centrally cut 1×3 path and check rank 2, no remaining pieces and no subsequent board write.                                |

The browser tests are in [browser.tsx](../frontend/tests/browser.tsx). They exercise real frontend components and the Redux store, but the network responses are synthetic. The original singleton submission, long replay, canvas, cut, undo and redo checks remain. No new dependencies, rules, database changes or visual redesign are required.

### Cut lifecycle

A cut has three existing presentation stages: split the graph, remove singleton pieces, then pull a replacement piece when necessary. The first stage commits the cut and history entry. The remaining stages only settle that committed action. `useCutExecution` owns its pending timer and watches the Redux game object between its own transitions. A replacement board or undo invalidates the timer immediately. Leaving the page settles an accepted cut immediately instead of abandoning it. This preserves current animation durations and does not yet separate all presentation state from the logical board.

## Rendering and responsive layout

The second topic fixes observed overflow and stale canvas state without changing the game rules or introducing a new design.

- The shared `useStageSize` hook observes the real content box of the game stage or replay pane. The board remains square at tablet/phone widths; desktop retains the existing height cap. Navigation, long aliases, action buttons and replay breadcrumbs can fit or wrap rather than widen the document.
- The wolf logo mask now safely quotes SVG URLs, including the offline data URL. The artwork is unchanged.
- `PixiVisualizer` owns one instance per mount, synchronizes the latest committed graph, palette, hints, and interaction mode when initialization completes, and cancels queued selections when their board is replaced. Equal counts are not evidence of identical geometry, palette or hints.
- `PixiEngine` owns its native pointer cancellation listeners and its animations. Ending a gesture or unmounting cancels only renderer-owned effects, never the application's global animation timeline.

The isolated [browser fixture](../frontend/tests/browser.tsx) covers same-size geometry changes, a palette change with an identical first tile color, a miss replaced by a proof, canceled pointer gestures, read-only input and unrelated animation survival. It also checks the actual replay canvas size and document bounds with a long alias. The fixture passed at 1280 and 390 px in the in-app browser. Resizing the settled board to 320 and 900 px kept it inside the document; the original logo was visibly present. The [Chromium checks](../tools/browser_check.py) additionally exercise resizing from desktop through tablet and 320 px widths and check the rendered wolf silhouette (not just the CSS property). Hosted CI and real touch-device observations are separate evidence.

## Gameplay selection, banking and shortcuts

The third topic keeps the scoring and live-action protocol unchanged while preventing incorrect local board transitions.

| Problem                                                                                                                                                 | Correction                                                                                                                                                                                                                                             |
| ------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Shape lookup rows were matched by position, and a response from a previous game could refill a cleared cache.                                           | Match the API's explicit index; ignore ambiguous, absent or malformed rows. Scope the cache to the current grid snapshot, record revision and session, and retire requests before publication. A real dictionary miss retains just its canonical hash. |
| An invalid split selection could discard the other pieces, and an invalid or repeated batch index could remove a different piece after indexes shifted. | Reject invalid split/bank indexes; resolve the whole batch against the original board before changing history or removing pieces. Remove the resolved graphs by identity. No partial batch is committed.                                               |
| Undo/redo, bank swaps and shortcuts could leave the selection belonging to another piece or earlier split.                                              | Bind selections and planned UI actions to their board. Any replacement makes the old action ineligible. Bank switching uses bank indexes only.                                                                                                         |
| The subset tooltip and the batch toolbar independently searched for matches, and the tooltip could disagree with the actual eligibility rules.          | Use the same pure shortcut planner for the toolbar, onboarding and individual wands. Retain the highest inherited rank for duplicates, require a strictly larger valid subset witness, and record subsets smallest first.                              |
| Auto-Solve All excluded some displayed pieces with their own valid proof.                                                                               | Auto-Solve All consumes every displayed piece with a usable proof (active/recent, not banked); Delete Duplicates remains an independent alternative. No copy actions are inserted implicitly.                                                          |

The browser fixture drives the actual Pixi handlers, banking and action buttons with deliberately reordered and late synthetic responses, including an old response delivered before the same replacement geometry is split. The complete fixture passed at 1280 and 390 CSS px in the in-app browser; physical touch observation is still pending. The unit suite constructs the pieces from legal cuts, checks invalid actions leave the board unchanged, checks copy witnesses and inherited rank, and verifies that a batch is undone/redone together. Server-side replay verification remains the authoritative mathematical gate; the frontend does not duplicate that verifier.

## Completion and score submission

The fourth topic retains automatic submission, name-only player entry, the eight existing server outcomes and best-per-player retention. It does not change mathematical scoring or the API payload.

- Once the game has settled, the submission thunk synchronously claims an attempt in the existing Redux store before the POST. The victory dialog renders that status rather than owning the request. The 300 ms victory animation delay is no longer a prerequisite for submission; a completed shortcut batch counts even if immediately reviewed.
- The current game's latest attempted completion is identified by its exact dimensions, rank, ordered actions (including inline proof/image) and fork metadata. Undo/redo copies replay arrays, so reference equality alone cannot identify the same completion. An identical completed replay retains its pending, failed or successful result through review and route changes. A new game or fork clears the current attempt; a different completion within a game claims a new attempt.
- Request IDs prevent a retired response from replacing the current completion. A verified success invalidates the record and shape-hint cache even if the original dialog has unmounted. Grid record display is dimension-scoped.
- Failure is explicitly unconfirmed, not proof the server did not save it. Retry sends the same evidence using the current session, with no automatic retry on remount. A 401 restores the login screen without clearing the board. A renewed session under the same name can retry; deliberately choosing a different name offers an explicit "Submit as" button, not automatic reassignment. Previously confirmed attribution remains visible after a name change.
- The state is in memory only, like the existing board. Starting a new game or refreshing/closing the tab can discard an unconfirmed run; no persistent queue, browser score store, background sync or database migration is introduced. If a final cut settles while the player is away before its first submission, returning to the completed game initiates it. An already sent request may finish after a restart.

The isolated [browser fixture](../frontend/tests/browser.tsx) covers pending navigation and remount, a response received off-page, review/redo, a network rejection, double-click retry, session expiry, failed login, same-name renewal, deliberate alternate-name selection, same-rank distinct replay evidence, and late responses after a same-grid restart. All network responses are synthetic. The server remains the sole gatekeeper for the score and its attribution.

### Remaining work

- [x] Correct responsive layout (UI-02) and SVG mask quoting (UI-03); hosted visual checks and physical-device observations verify the fixes.
- [x] Verify hint availability and stale responses after a reset (UI-01); correct selection, bank switching and shortcut batches (UI-04).
- [x] Exercise submission failure, retry, session expiry and completion preservation (UI-05); defer additional persistence unless requested.
- [ ] Exercise replay, fork, deep dive and invalid navigation paths. Retain the compiled replay and generated parity checks from Phase 1.
- [ ] Review custom grid validation, settings, onboarding and issue reporting. Resolve the advertised but unimplemented Undo/Redo keyboard shortcuts (UX-03).
- [ ] Simplify implementation boundaries as journey tests cover them. Keep one current verified format and remove transitional history tooling at cutover.
- [ ] Complete physical-device review and Phase 2 exit checks.

The first fixes are not the Phase 2 exit. Hosted cutover and production reconciliation remain deferred to the release.
