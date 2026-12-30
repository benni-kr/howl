# HOWL Frontend Architecture

> **Audience:** Future contributors and AI agents working on the HOWL frontend codebase.

## Overview

The HOWL frontend is a Single Page Application (SPA) built with **React**, **TypeScript**, and **Vite**. It uses **Redux Toolkit** for state management and **PixiJS** for high-performance 2D WebGL rendering of the graph puzzles.

See the [shared examples](../docs/PHASE_0.md#shared-examples), [browser checks](../docs/PHASE_0.md#browser-and-device-checks) and [open interface issues](../docs/BACKLOG.md#player-experience-and-design) for current test coverage.

## Tech Stack

- **Framework**: React 18
- **Build Tool**: Vite
- **State Management**: Redux Toolkit (RTK)
- **2D Rendering**: PixiJS (`pixi.js`, `@pixi/react`, `pixi-viewport`)
- **Routing**: React Router DOM
- **Styling**: Vanilla CSS (with CSS Grid and Flexbox) + CSS Variables for dynamic theming
- **Icons**: React Icons (Lucide/Fa)

---

## State Management (Redux)

The application relies heavily on Redux to manage the complex, highly-nested state of the mathematical graphs and user preferences.

### `gameSlice.ts`

Manages the core gameplay mechanics and graph state.

- **`activeGraph`**: The main graph currently being played on the board.
- **`recentCutGraphs`**: When a cut divides a graph into multiple subgraphs, the largest goes to `activeGraph`, and the rest go here.
- **`bankedGraphs`**: An inventory of unsolved subgraphs that the player can swap in and out of the active slot.
- **`cutsApplied`**: The linear history of actions (cuts, vaporizes, duplicate-ignores) used to serialize the solution for the backend.
- **`history`**: A stack of previous states used to power the robust Undo/Redo mechanic.

### `settingsSlice.ts`

Manages global UI configurations.

- **`theme`**: Toggles between `light` and `dark` modes.
- **`colorPalette`**: Determines the block coloring scheme (e.g., Default, Neon, Pastel, Monokai) inside the PixiJS canvas.

### Identity and sessions

[Session state](src/api/session.ts) keeps credentials in memory and loads the display name from the server. [Standings rules](../docs/ATTRIBUTION.md) count verified player and AI bests, including forks. Forks carry the immutable parent run ID and prefix length in game state until a fresh grid is initialized.

### `userPreferencesSlice.ts`

Manages the Just-In-Time (JIT) onboarding tutorial state.

- **`tutorialsSeen`**: A record of boolean flags indicating which contextual tooltips the user has already seen.
- **`activeTooltip`**: The key of the currently active tooltip.

**Available Tooltips (JIT Onboarding):**

1. **`hasSeenVaporize`**: Appears on the game board when the community has already solved a shape you created. Explains the Magic Wand.
2. **`hasSeenAbacus`**: Appears on the game board when a shape's score is mathematically perfect. Explains the Abacus.
3. **`hasSeenCanvasSelect`**: Appears when you make a cut that splits the board into multiple non-trivial pieces. Guides you to select which piece to keep active.
4. **`hasSeenBankedGraph`**: Appears when a graph is sent to the Bank, reminding the user they can swap it with the active board.
5. **`hasSeenMatrixTileClick`**: Appears on the Matrix View, guiding the user to click a populated tile to see its specific grid leaderboard.
6. **`hasSeenRunClick`**: Appears on a specific grid leaderboard, guiding the user to click a run to view its replay.
7. **`hasSeenReplayDeepDive`**: Appears in Replay Mode when a vaporize step is reached, explaining that the vaporized block can be clicked to enter a deep dive.

---

## Graph Algorithms (`src/utils/`)

The frontend implements several graph algorithms to provide instant UI feedback without waiting for network requests.

### Connected Components (BFS) & Strict Validation

When a player makes a cut, the frontend needs to know immediately how the board fragments. `executeCutLocal` in `graphUtils.ts` implements an optimized **Breadth-First Search (BFS)** using an index-based queue (to ensure $O(1)$ dequeues instead of $O(n)$ array shifts). This BFS traverses the remaining vertices to identify all distinct connected components and rebuilds their valid edges locally.

To protect against UI-state desyncs (e.g. "Phantom Nodes" remaining selected across graph swaps), `executeCutLocal` enforces **strict validation** by asserting that every vertex in the proposed `pendingCutSet` explicitly exists within the `activeGraph`. If a mismatch is detected, it throws a localized error to block the dispatch, safeguarding the integrity of the Redux state and preventing corrupted game sequences.

### Subgraph Isomorphism (Subset Containment)

To power the "Subset Vaporize" batch action, the frontend must check if a smaller graph $A$ can fit entirely inside a larger graph $B$. `isSubgraphOf` in `subgraphUtils.ts` solves this 2D subgraph isomorphism problem by:

1. Normalizing both graphs to the origin.
2. Applying the 8 symmetry transformations (Dihedral group $D_4$) to the smaller graph.
3. Sliding the transformed smaller graph across the bounded spatial grid of the larger graph.
4. Returning true if a perfect coordinate subset match is found.

### Local Fingerprinting

To manage active graph caching without complex geometry, the frontend implements a localized graph fingerprinting algorithm (`getLocalGraphFingerprint`). This fingerprint sorts and joins exact board coordinates in $O(V\log V)$ time on first use and is cached by immutable vertex-array identity in a WeakMap. It is not rotationally invariant like the backend canonical hash; it correlates results and proofs with the exact piece coordinates across renders.

### Performance Optimizations for Large Grids ($100 \times 100$)

1. **Dirty Flag Rendering**: `PixiVisualizer` skips re-drawing nodes that have not changed state (e.g. hovered/selected) during the game loop, significantly reducing geometry uploads to the GPU.
2. **Debounced Persistence**: The Redux state synchronizes with `localStorage` on a debounce, preventing synchronous `JSON.stringify` blocking when rapidly selecting tiles.
3. **Batched API Calls**: Calls to `check_shapes` are batched through the `BatchActionBar`, drastically reducing HTTP overhead and database contention on the backend when the board splits into many small fragments.

---

## The Rendering Engine (`PixiVisualizer`)

Because HTML/DOM elements become incredibly sluggish when rendering hundreds of nodes and edges with dynamic hover states, HOWL uses **PixiJS** (via WebGL) to render the grid graphs.

### `PixiVisualizer.tsx`

This component acts as a bridge between the React/Redux world and the WebGL canvas.

1. **Reconciliation**: A layout effect passes the latest immutable graph and piece arrays, complete palette, hints and interaction state to `PixiEngine.syncState`. The async initialization effect owns the instance; it does not capture initial board props.
2. **Viewport Management**: It wraps the scene in a `pixi-viewport` to allow for drag-to-pan and wheel-to-zoom controls. Panning requires the user to hold `Cmd`/`Ctrl` to avoid conflict with node selection. The camera automatically resets/re-centers when the active graph changes.
3. **Split View**: The engine lays out all current pieces in one canvas when a cut produces multiple fragments.
4. **Interaction**: Selection is local component state (`pendingCutSet`). Drag updates are batched by animation frame and canceled on board replacement. The engine ends a gesture on native pointer cancellation or window blur and isolates its own tweens and event listeners during teardown. Committing a cut dispatches it to Redux.
5. **Batch Actions Overlay**: If the backend reports that a subgraph has a known optimal rank or is mathematically perfect, the visualizer overlays a Magic Wand or Abacus icon on that subgraph.

---

## The Replay Engine UI

A replay URL identifies a current verified run by its numeric ID and grid dimensions. The keyed loader validates the response identity, decodes the current compact action protocol, and prepares one compiled root before mounting the viewer. Transposed links use the returned canonical dimensions and their matching coordinates. Missing IDs and retired runs are not redirected to another solution; transport failures can be retried.

- **Playback**: [`useReplayEngine`](src/hooks/useReplayEngine.ts) keeps context entries and their step positions together with play state and speed. Each tick belongs to the exact state that scheduled it. Seeking, pausing, loading another run, entering a saved proof or returning to its parent retires the old tick.
- **Seeking** uses the [compiled replay](src/utils/replay.ts). Each piece records its consumption step and children once. Seeking visits visible nodes and shares immutable geometry. [Generated games](../docs/INTEGRITY.md) compare every frame with an independent component calculation. Before opening the viewer, the final frame must be complete and match the saved rank. The server remains the mathematical authority.
- **Deep dives** prepare the clicked pending vaporization's plain-cut proof in the target piece's original board coordinates, with inherited rank reset to zero. Returning restores the exact parent step. Forking is unavailable inside a saved proof.
- **Elimination tree** shows the actions visible at this step. The [tree component](src/components/replay-page/DynamicEliminationTree.tsx) groups terminal leaves.
- **Forking** uses the same current root frame to derive an immutable verified prefix, inherited ranks and remaining pieces. History begins after that prefix, and the next pending action's piece becomes active. No runtime singleton-marker sanitization changes step indexes. The historical regression fixture is handled only in tests.

See the [Phase 2 replay reliability notes](../docs/PHASE_2.md#replay-fork-and-deep-dive-reliability).

---

## Data Flow & Backend Communication

All backend communication is centralized in `src/api/api.ts`. The frontend expects the backend to be available at the URL defined in `VITE_API_URL`.

### Shape hint requests and cache

[`useShapeHints`](src/hooks/useShapeHints.ts) reacts to the immutable active, recent and banked piece arrays. It requests uncached coordinates from `POST /api/check_shapes`. The API returns each request index, canonical hash, and when supported a replayable score, board-coordinate proof and an optimality flag.

The frontend matches explicit indexes (not response order), drops ambiguous indexes, and keeps a result keyed by the exact board coordinates. A dictionary miss may still identify a duplicate, but never supplies a score. A missing or malformed response row remains uncached. Cache scope changes with a new grid snapshot, score publication or session; retired requests cannot repopulate it. Only current live pieces are published to the renderer and shortcut planner. There is no background polling interval.

### Replay evidence

The [live action format](../docs/SCORING_RULES.md#live-action-protocol-v2) stores saved plain cuts alongside a vaporized shape. Mirror and Subset keep a positional map into another live piece. `findImage` returns the transformed coordinates in target order. Redux retains them across undo and redo. Compact serialization preserves the evidence on a fork. Public replays require a verified run ID and each shortcut carries its evidence.

### Completion and submission

[The submission slice](src/state/submissionSlice.ts) owns the current game's latest submission attempt, independent of the dialog, route and sign-in view. A thunk checks the live board and claims the exact completed replay synchronously, before sending it. This prevents duplicate requests during React effect replay or navigation. The same completion retains its result across undo/redo; a new game, fork or different replay retires it. Request IDs guard result publication, and successful writes advance the record revision, including when a request finishes off-page.

`VictoryModal` only presents pending/error/confirmed feedback and an explicit retry. The session identifies the sender; choosing a new name never automatically reassigns an attempted run. The login page does not reset Redux. No submission state or replay is persisted to localStorage. See [the lifecycle and limitations](../docs/PHASE_2.md#completion-and-score-submission).

---

## Interface preferences and transient state

[`preferencesStorage`](src/state/preferencesStorage.ts) is the local-storage boundary. It validates existing settings against the slice defaults and theme list, accepts only dismissed tutorial keys, and tolerates unavailable storage. The store writes settings and tutorial dismissals on change only; neither authentication, score submissions, boards nor the active tutorial are persisted. Leaderboard filters retain their existing string keys and validate their values on read.

[`NewGameModal`](src/components/game-page/NewGameModal.tsx) validates whole decimal dimensions using the shared [grid bounds catalog](src/utils/gridBoundLookup.ts). The game and submission slices agree on the valid dimension range. Game keyboard shortcuts use the same board-scoped dispatch path as the Undo/Redo buttons.

Issue dialogs are mounted per selection instead of retaining delayed state from a previous dialog. The list owns server-confirmed issues; the dialog owns the draft, confirmation, write lock and error. The backend still decides which actor may write or delete an issue. See [Phase 2 interface reliability](../docs/PHASE_2.md#grid-setup-preferences-onboarding-and-issue-reporting).

---

## UI Component Architecture

### Decoupling React & WebGL

- **`PixiEngine`**: A pure WebGL abstraction layer. It has no knowledge of React or Redux. It strictly handles canvas mounting, viewport scaling (`pixi-viewport`), and event dispatching (clicks/drags).
- **`GridDrawer`**: A stateless rendering utility that takes normalized `GridGraph` arrays and draws the exact Pixi `Graphics` rectangles and edges based on the provided theme.
- **`PixiVisualizer`**: The React bridge. It uses `useSelector` to pull Redux data and feeds it into `PixiEngine` and `GridDrawer`, acting as the only point of reconciliation between the virtual DOM and the WebGL context.

### Decomposing GamePage

The [Phase 2 lifecycle notes](../docs/PHASE_2.md#cut-lifecycle) define which code owns a pending cut animation and how it settles or cancels on navigation and board replacement. The leaderboard keeps loading, error and result state scoped to each current request (matrix, top solvers or individual grid); a completed older request cannot replace the data for a new view.

The top-level `GamePage` layout was flattened by extracting heavy logic into sub-components:

- **`useCutExecution`**: A custom React Hook that abstracts the complex `executeCutLocal` logic and dispatches the resulting board fragments into Redux.
- **`RankPanel`**: A specialized component that calculates the current active score by examining `cutsApplied` and active children.
- **`planShortcuts`**: Pure [shortcut planning](src/utils/shortcutPlan.ts) from an immutable board and currently published hints. Produces individual and batch solve targets, duplicate targets retaining the highest inherited rank, and strictly larger subset witnesses. All include the proof or concrete image required for new submissions. The independent buttons do not silently perform each other's actions.
- **`BatchActionBar`**: Presentation only; the parent dispatches the planned action against the same board. Individual Pixi wands use the same solve plan. The reducers resolve all targets against the original board, reject invalid/repeated ones before history or board writes, remove the resolved pieces by identity, and pull the next available piece. One batch is one history entry.
- **Selection and bank switching**: The selected index is scoped to the Redux board on which it was chosen; pending cut cells are tied to the active graph. Changing boards invalidates them. Bank switches address only the bank array and are disabled during split selection and cut animation.

---

## UI Layout & Responsiveness

HOWL relies on **CSS Grid** to structure its application shell (`.app-shell`).

### Desktop Layout

On desktop, the layout is a strict `100vh` grid:

- A fixed left sidebar for "Banked Graphs" and action controls.
- A top navigation bar housing global settings.
- A central, isolated scrolling area for the `main-stage` where the `PixiVisualizer` lives.

### Mobile Layout

On devices `< 768px`, the strict `100vh` constraint is removed to favor **native page scrolling**.

- The `app-shell` stacks vertically: Top Nav → Game Board → Sidebar.
- The `useStageSize` hook observes the actual stage content box, keeping the board square at widths up to 1024 px and using the existing desktop height cap elsewhere. Replay uses the same hook in fill-height mode to match its surrounding pane.
- The player naturally swipes down the page to access the Banked Graphs and Undo/Redo controls.
