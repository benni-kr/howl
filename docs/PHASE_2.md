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

### Remaining work

- [x] Correct responsive layout (UI-02) and SVG mask quoting (UI-03); hosted visual checks and physical-device observations verify the fixes.
- [ ] Verify hint availability and stale responses after a reset (UI-01); review selection consistency, bank switching and shortcut batches.
- [ ] Exercise submission failure, retry, session expiry and completion preservation; agree any additional persistence behavior before introducing it.
- [ ] Exercise replay, fork, deep dive and invalid navigation paths. Retain the compiled replay and generated parity checks from Phase 1.
- [ ] Review custom grid validation, settings, onboarding and issue reporting.
- [ ] Simplify implementation boundaries as journey tests cover them. Keep one current verified format and remove transitional history tooling at cutover.
- [ ] Complete physical-device review and Phase 2 exit checks.

The first fixes are not the Phase 2 exit. Hosted cutover and production reconciliation remain deferred to the release.
