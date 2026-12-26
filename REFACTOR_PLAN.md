# Chess Tactics Player · Refactor plan

**Decision** — JavaScript will be the sole gameplay engine in both the local app and the static site. Python will continue to prepare and serve content, run Admin tools and persist local progress in SQLite.

**Scope** — This is a planning checkpoint on `maintainability-updates`. Every task in the new pass starts at `NotStarted`. The [refactor log](#refactor-log) records the earlier working tree and audit separately. This document does not implement the migration.

## 1. What should remain

A learner should get the same moves, feedback, timing, scoring, resume position and progress export from the same actions in either runtime. The engine must be usable without a browser DOM, FastAPI, a database or a running clock. The board presents a position and reports user input. It cannot decide whether a puzzle was solved.

| Responsibility | Owner after migration | Boundary |
| --- | --- | --- |
| Chess rules | Browser JavaScript using vendored `chess.js` | Setup move, position replay, legal moves, promotions, alternative mates, replies, hints, solution and analysis links |
| Training decisions | Shared JavaScript | Deck membership, visibility, visit outcome, Elo, mistake recovery, timers, run history, trials, set aggregation and progress summaries |
| Interaction | Play, Learning and Visualize controllers | Controls, board rendering, gestures, annotations, feedback and mode-specific interactions |
| Content access | Two thin readers with the same data contract | Local reads from the effective curated catalog. Static reads versioned JSON under the configured base path. |
| Progress access | SQLite through FastAPI or browser IndexedDB | Read snapshots, compare revisions, commit a complete change atomically, import, export and reset |
| Content quality | Python, `python-chess` and offline scripts | Validate authored positions and lines, prepare lessons and histories, administer replacements, generate packs and build Pages |
| Preferences | Browser `localStorage` | Keep UI preferences separate from learner progress. Retain scoped exit recovery for timer deltas. |

### Why this split

This is an offline single-player trainer. There is no competitive score authority to protect. A learner can inspect the solution or change a local score. Accept that trade-off. Keep solutions out of the visible interface until allowed, and keep unpublished material, private Admin state and filesystem details out of learner payloads. Local delivery of solution data is an intentional change.

Keep the persistence boundary strict. It must reject malformed writes, unsupported versions, invalid keys, stale revisions and incomplete transactions. It must never replay chess moves, decide whether a hint failed a visit, recalculate Elo or choose which puzzle comes next. Browser validation gives immediate feedback. SQLite must independently enforce storage integrity even when called directly.

The costs are a JavaScript dependency for local gameplay, migration of Python gameplay tests, loading solution data locally and more browser work. Measure startup, payload size and interaction latency on mobile. Preserve offline operation without a CDN, a new runtime server or a mandatory frontend build chain. A future competitive product would need a separate trust decision.

### Simplification rules

- Delete unused paths before extracting shared code. Search imports, route registration, string lookups, templates, generated HTML, public URLs and tests before declaring code dead.
- Keep one owner for each rule. A small amount of mode-specific presentation is preferable to a shared controller full of mode checks.
- Prefer pure functions, ordinary data and explicit inputs. Add an interface only where two real implementations need it.
- Preserve learner data, curated content, keyboard and mobile behaviour, accessibility, saved preferences and supported links. Preserve documented behaviour when the old implementations disagree.
- Measure deleted production code separately from tests, documentation, generated data and vendored assets. The earlier 15–25% estimate is exploratory. Never trade correctness or clarity for a line count.

## 2. Audit findings and regression work

The four defects below were reproduced in isolated simulations of the current code. These are starting observations for regression tests. They do not establish that any real learner's database was damaged.

### B01 · A delayed save marks the next puzzle as recorded — Done

**Impact** — A completed or failed puzzle can suppress the next puzzle's score and give it the previous visit's elapsed time.

**Evidence** — `visualize.js` calls `training.send()` without waiting before navigation. `Training.begin()` replaces mutable visit fields. The previous request later sets `this.saved` and `this.recorded` in `training.js`. In the simulation, A failed at 12,000 ms. B opened before A's save resolved. B then had `recorded=true` and `saved=12000` even though only A had a result.

**Work** — Give each visit a distinct identity, including repeat visits to the same ID. Capture the identity, elapsed time and intended action when enqueuing work. Serialize commits in revision order. Adopt committed collection updates without copying stale visit fields onto a new visit. Make navigation wait for pending outcomes or explicitly isolate them. On failure, keep the unsaved action visible and retryable.

**Proof** — Hold A's save open, navigate to B, resolve A, then solve B. Assert two correctly attributed outcomes, correct deltas and no duplicate score. Repeat for a hint, rapid double navigation, A → B → A, a rejected save and a delayed timer checkpoint.

### B02 · Visualize loses time on tab hide and stops checkpointing — Done

**Impact** — Active time can disappear, the displayed timer can freeze and later checkpoints may never fire.

**Evidence** — `currentElapsed()` in `visualize.js` discards the running segment when `document.hidden` is already true. `stopTimer()` clears the interval. The visible handler restores the timestamp alone. In a fake-clock run, 12 visible seconds produced a zero checkpoint. After two hidden seconds and three more visible seconds the clock showed 3 seconds instead of 15, with no live interval.

**Work** — Use one monotonic clock with accumulated milliseconds and a running timestamp. Pause by accumulating the current segment exactly once. Resume both display updates and persistence scheduling. Honor each mode's start trigger and stop at review. Guard repeated hide, page exit and page restoration.

**Proof** — Reproduce the 12 + 2 hidden + 3 case. Assert 12 seconds persisted at hide, 15 displayed after return and another checkpoint after five active seconds. Repeat with prior saved time, multiple pauses, a cold hidden tab and a completed puzzle.

### B03 · Static import accepts progress that loses results — Done

**Impact** — A malformed backup can replace usable progress and make later results disappear on serialization.

**Evidence** — `database.js` accepts arrays as `active.results` and `active.pending` because they pass truthiness and `Object.values` checks. `app/progress/portability.py` rejects them. A result assigned to a puzzle ID on an array disappeared after a JSON round trip.

**Work** — Require actual record objects for maps, arrays for sequences and valid values for each field. Validate before clearing any destination. Use a common fixture corpus for both stores, including `null`, missing fields, duplicate primary keys, unknown tables, invalid timestamps, negative durations, malformed histories and unsupported versions. Distinguish unknown historical time from zero.

**Proof** — Seed progress, import each bad file and compare the complete before/after snapshots. Require a useful error and no partial replacement. Import a valid backup, play, export and re-import in the other runtime. Check that every result survives.

### B04 · Different spellings of a set can complete a cycle early — Done

**Impact** — The same set can count twice while a different set is never played.

**Evidence** — `play.js` retains the query string spelling. Deck lookup interprets a number, but `collectionKey()` and the parent results map in `runs.js` use the original value. Completing sets 1–122 and then `01` archived a Mixed Ladder cycle with 1,095 scored puzzles instead of 1,101.

**Work** — Parse once at the navigation boundary. Canonicalize valid decimal aliases such as `01` to `1`. Reject partial numbers, zero, negative, fractional and out-of-catalog values. Use the canonical identity for links, resume, child rows, parent results and imports. Complete a cycle only when its required set identities are present. Do not trust a raw key count.

**Existing saves** — Detect collisions before rewriting any key. Preserve the original backup. Merge only when the outcome is unambiguous. Flag conflicting frozen scores or already archived summaries that cannot be reconstructed. Never fabricate a missing score or silently overwrite either record.

**Proof** — Test local and static deep links, reloads and imported aliases. Replaying `01` must leave set 123 outstanding. Finishing 123 must archive exactly once. Test both cycle packs and a smaller synthetic catalog.

### Additional risks to verify

| ID | Status | Investigation and acceptance condition |
| --- | --- | --- |
| B05 | Done | `visualize.js` now shows a persistent error with Retry and explicit `Practice untracked` buttons when `training.open()` rejects instead of silently dropping tracking. |
| B06 | Done | Added `flushActiveVisit()` in `visualize.js` before `load()` replaces the outgoing visit (Jump/Next/Prev/mode/depth/restart) while preserving interaction-based timer start. Verified `play.js` calls `leavePuzzle()` on Next, Jump, and `beforeRestart`. |
| B07 | Done | Checked all 20,804 reachable `(k, user-puzzle, score)` pairs (`400..3000`, `k in {2,24}`, `score in {0,1}`): **0** exact or near-`.5` deltas exist. JS `Math.round` matches Python `round` across all 7 fixture samples; existing Elo history untouched. |

## 3. Execution order and work packages

Start by pinning behaviour and reproducing defects. Fix progress hazards before broad deletion. Migrate one complete learner flow at a time. Keep the existing application runnable after each commit. Proposed module names below describe responsibilities and may be folded into existing files.

### A. Baseline and test harness

| ID | Status | Work and evidence |
| --- | --- | --- |
| A1 | Done | Starting commit recorded as `b1b3ee2` (clean working tree; earlier cleanup already committed separately from planning commit `66a8c7d`). |
| A2 | Done | Inventoried JS `apiJson`/`staticRequest` callers, FastAPI routes, Python domain/service callers, and static JSON outputs (see Refactor log). Noted `visualize/session.js` imports `buildStepFrames` via `board_utils.js`, coupling pure session code to `cm-chessboard`. |
| A3 | Done | Added zero-dependency `tests/js/core.test.mjs` using `node:test` and direct ESM imports (`packs.js`, `runs.js`, `vendor/chess.js`). Verified via Playwright's bundled `node.exe` (`v26.15.1`): `7 pass, 0 fail, 4 todo` (B01–B04 placeholders; B04 reproduces `p3_2:01` vs `p3_2:1`). |
| A4 | Done | Added `tests/js/fixtures.json` (special chess moves, alternate mate, legacy packs, 6 malformed backups, historical timing, 7 Elo samples). Verified all 6 malformed backups are rejected by Python `portability.import_all` and recorded baseline Python `rating_change` outputs. |
| A5 | Done | Measured baseline LOC (**21,658** first-party lines), static build (**31** HTML pages, **13** JSON files, **10,132,010** B total, **366,977** B non-vendor static), test counts (**34** Python core, **47** browser deselected, **7** JS pass / **4** todo) using temporary directories. |

### B. Stabilize visits and remove obvious waste

| ID | Status | Work and evidence |
| --- | --- | --- |
| B8 | Done | Fixed B01–B04 with unit regression tests in `tests/js/core.test.mjs` (`13/13` passing, `0` todo) and resolved B05–B07. |
| B9 | Done | Deleted dead `views.home_cards()`, `views.phase2_overview()`, `progress.phase1_summary()` (+ `__init__.py` export), and unused `progress`/`PART1_TRACKS` imports in `views.py`. |
| B10 | Done | Deleted dead `packs.pack_nav_url()`, `board3d.js:SQUARE_SIZE`, `tactics/config.py:MIN_SOLVER_MOVES`, and `ATTACKING_THEMES`. Kept `store.phase1_totals()` and `store.track_meta()` because `scripts/build_static.py` and `test_core.py` still read them until Section C. |
| B11 | Done | Retired `pre_index` from `app/domain/public.py`, `scripts/build_static.py`, and `app/static/js/backend.js`. Removed hidden `#history-box`/`#history`/`#line`/`#line-label`/`#played` placeholders from `visualize.html` and `visualize.js`; updated `tests/browser/test_visualize.py` to assert visible `#v-seq-box` / `#v-seq-moves`. |

### C. One catalog, one pack registry

| ID | Status | Work and evidence |
| --- | --- | --- |
| C1 | Done | Unified pack registry in `app/domain/packs.py` and `app/static/js/packs.js` without hardcoded `default_sets`/`defaultSets`; centralized `TRIAL_SET_COUNT = 4` and `TRIAL_SET_SIZE = 9`. |
| C2 | Done | Local `/api/training` and static `data/training.json` emit the same catalog structure and SHA-256 `version` (`deck.training_catalog()`). Slimmed `data/meta.json` from `47,898` B → `4,714` B (-90.2%) by dropping unused `track_meta`, `phase1_summary`, and `active_ids`; deleted dead `store.phase1_totals()`, `store.track_meta()`, and `app.state.phase1_totals`/`app.state.track_meta`. |
| C3 | Done | Removed every hardcoded `123`, `180`, `36`, and `default_sets`/`defaultSets` fallback across `packs.py`, `packs.js`, `play.js`, `training.js`, and `visualize.js`; `_visualize_options()` now supplies live `sets` count from `store.pack_sets(pack)`. |
| C4 | Done | Updated `tests/test_core.py` static build test to assert `meta.json["version"] == training.json["version"]`, `len(training["puzzles"]) == sum(training["totals"].values())`, and absence of dropped keys. Added synthetic standard-pack contract test in `tests/js/core.test.mjs` (`14/14` passing). |
| C5 | Done | Exposed `window.CTP.assetVersion` in `base.html` and appended `?v=<assetVersion>` to static JSON fetches in `backend.js` for cache invalidation across updates. Verified version parity between `meta.json` and `training.json` in temp static build (`31` pages). |

### D. Extract the JavaScript gameplay engine

| ID | Status | Work and evidence |
| --- | --- | --- |
| D1 | Done | Extracted pure zero-DOM gameplay module `app/static/js/engine.js` (depends only on `vendor/chess.js` and `packs.js`). Moved `buildStepFrames` out of `board_utils.js` (re-exported there for compatibility) and deleted duplicated rules from `backend.js` (-215 lines). |
| D2 | Done | Enforced puzzle contract (`parseUci`, `orientation`, `positionAfter`, `boardAt` even-ply guard, `validateMove` rejecting illegal moves without changing position, castling/EP/promotion/underpromotion/alt mates). Tested in `tests/js/core.test.mjs`. |
| D3 | Done | Exposed `validateMove`, `puzzleHint`, `puzzleSolution`, and `analysisLinks` from one replay path (`positionAfter`/`boardAt`). Verified intermediate moves return `solved: false` and `analysisLinks` excludes unplayed continuation. |
| D4 | Done | Centralized `statusOf`, `matchesFilter`, `orderPackEntries`, `selectMistakeStates` (excluding Phase V from general notebook drills), `projectDeckItem`, and injectable-RNG `drawTrialSample` in `engine.js`; reused by `backend.js` and `training.js`. |
| D5 | Done | Centralized `ratingChange` (unrated = 0, K=2/24, clamped `[400, 3000]`) and `nextPuzzleState` (first result/time locked, 2 consecutive independent clean solves clear failure, relapse resets recovery) in `engine.js`; reused by `backend.js` and `database.js`. |
| D6 | Done | Verified `runs.js` retains first 3 + latest 4 summaries, personal bests, correct-only time, unknown mixed historical durations, changed ID reconciliation, and independent replays (`tests/js/core.test.mjs`). |
| D7 | Done | Decoupled `visualize/session.js` from `cm-chessboard`/`board_utils.js` by importing `buildStepFrames` directly from `engine.js`. Unit-tested `VisualizeSession` (`depth=0`, `depth=2`, blind/frozen, `attempt`, `showSolution`, `notationMoves`) purely in Node. |

### E. Separate storage and content from gameplay

**Proposed call flow**

1. Resolve a canonical selection against the catalog. Fetch the needed content and progress snapshot.
2. Start a visit with its own identity and timing state. The engine takes a user action and produces feedback plus a proposed change.
3. If persistence is required, submit a single change with expected revisions. Include affected puzzle state, collection rows, parent summary, rating metadata and history together where relevant.
4. Commit all changes or none. On success adopt the committed version. On conflict retain the user's context and offer a reload. On an uncertain response, reconcile before retrying so the same action cannot apply twice.
5. Render the result. Never attach late feedback, a saved timestamp or a completion flag to a different visit.

| ID | Status | Work and evidence |
| --- | --- | --- |
| E1 | Done | Added narrow content endpoints in `app/routes/learner.py` (`/api/content/{catalog,pack/{pack},phase1,visualize,trial-pools}`) sharing `deck.serialize_pack_entry()`, `deck.phase1_chapters_payload()`, and `deck.training_catalog()` with `scripts/build_static.py`. |
| E2 | Done | Specified atomic `POST /api/commit` (SQLite) and `commitPrepared()` (IndexedDB) alongside snapshot, export, validated import, and reset. Legacy gameplay routes remain temporarily for Section F caller migration. |
| E3 | Done | Added `commitPrepared()` in `app/static/js/database.js` accepting prepared mutations with zero outcome/Elo logic, checking both collection revisions and `expected_rating`. Legacy `commit()` retained briefly until Section F cuts over callers. |
| E4 | Done | Added strict `commit_prepared()` in `app/progress/repository.py` and `POST /api/commit` in `app/routes/learner.py`: validates keys, types, rejects `bool`-as-`int`, checks bounds, never recomputes gameplay/Elo, commits atomically in one SQLite transaction. |
| E5 | Done | Added `expected_rating` compare-and-swap alongside collection revisions in both SQLite `commit_prepared()` and IndexedDB `commitPrepared()`. Tested concurrent different-collection stale-rating `409` rollback in `tests/test_core.py`. |
| E6 | Done | Hardened Python `portability.validate_collection()` to match JS `validateBackupPayload()` (`bool`-as-`int`, `solved <= total`, non-negative nullable `correct_ms`, non-empty key). Added matching tests in `tests/test_core.py` and `tests/js/core.test.mjs`. |
| E7 | Done | Preserved v1 migrations, WAL-safe pre-upgrade SQLite backups (`connection.py`), and legacy browser progress retention until successful commit. |
| E8 | Done | Added `clearExitRecord()` in `database.js` called on `erase()`, successful `replaceDatabase()`, and corrupt exit payloads so stale timer deltas can never apply to reset/replaced progress. Preferences remain isolated in `localStorage`. |

### F. Unify trainer behaviour and migrate callers

| ID | Status | Work and evidence |
| --- | --- | --- |
| F1 | Done | Unified trainer lifecycle onto `training.js` (`record`, `checkpoint`, `begin`, `open`), `runs.js`, `board_utils.js`, and `trainer_chrome.js`. |
| F2 | Done | `createActiveClock()` in `trainer_chrome.js` owns Visualize's interaction-triggered monotonic clock; `play.js` flushes via `leavePuzzle()` on navigation, pause, and `pagehide`. |
| F3 | Done | Migrated `play.js` in both runtimes onto `fetchDeck`, `fetchPuzzle`, `engine.js` (`validateMove`, `puzzleHint`, `puzzleSolution`, `analysisLinks`, `mateIn`), and `training.record()`. Confirmed **0** legacy `/api/puzzle/`, `/api/attempt`, `/api/hint`, `/api/solution` requests in Chromium E2E. |
| F4 | Done | Migrated `phase1_lesson.js` (`loadPhase1Chapters`, `engine.js`, `completePhase1Example`) and `visualize.js` (`loadVisualizeBundle`, `training.record()`). All 36 Chromium smoke, Visualize, and runs tests pass across both local and static `/tactics` builds. |
| F5 | Done | Migrated `dashboard.js`, `visualize_hub.js`, `settings_page.js`, and `training.js` onto direct exports (`getTraining`, `getCollections`, `saveCollections`, `loadTrialPools`, `exportProgress`, `importProgress`, `resetProgress`). Fixed Mistake Notebook recovery (`shouldRecordState` independent of `visit.replay`) and zero-delta `rating_history` persistence. |
| F6 | Done | **Deleted `staticRequest` and `apiJson` completely from `app/static/js/backend.js`.** Zero matches for `staticRequest`, `apiJson`, or legacy gameplay `/api/*` paths remain anywhere in `app/static/js/`. |

### G. Render progress once and retire the Python gameplay paths

| ID | Status | Work and evidence |
| --- | --- | --- |
| G1 | Done | `dashboard.js` is now the single progress projection across home, drills, practice, Apply, notebook, and stats. |
| G2 | Done | Simplified `views.phase3_overview()` and `views.phase3_section_sets(pack)` to emit static set structure only (zero SQLite reads in `app/routes/pages.py`). Removed `_empty_dashboard()` and unused `d=d` arg from `scripts/build_static.py`. |
| G3 | Done | Deleted `progress.dashboard()`, `summarize_states()`, and `_counts()` from `app/progress/dashboard.py` (84 → 6 lines, retaining only `is_open_mistake()` for Admin). Removed `dashboard` and `record_completion` exports from `app/progress/__init__.py`. |
| G4 | Done | **Deleted `app/routes/puzzles.py`** (and removed `puzzles.router` from `app/main.py`) and removed `/api/phase1/{attempt,hint,solution}` from `app/routes/phase1.py`. Legacy URL redirects, learner pages, Admin endpoints, content API, and `/api/commit` remain intact. |
| G5 | Done | **Deleted `app/services/completion.py` and `app/domain/public.py`.** Deleted `record_completion()`/`_rate_first_completion()` from `repository.py`, `build_deck()`/`_deck_item()`/`puzzle_status()`/`matches_filter()` from `deck.py`, and `puzzle_or_404()`/`rule_errors()` from `deps.py`. Retained `domain/game.py` and `progress/rating.py` bounds for Admin authoring, validation, and storage checks. |
| G6 | Done | Ported `tests/test_core.py`, `tests/browser/test_browser_smoke.py`, `tests/browser/test_runs.py`, and `tests/browser/test_e2e_matrix.py` off deleted legacy routes and asserted all 10 legacy paths return `404`/`405`. |

### H. Simplify 3D without changing the board

| ID | Status | Work and evidence |
| --- | --- | --- |
| H1 | Done | Profiled `board3d.js` functions, listeners, animation cancellation, and disposal. Extracted shared `disposeObject3D()` and `disposeGroup()` helpers removing repeated disposal loops in `_rebuildMarkers()`, `_rebuildArrows()`, and `_setPreviewArrow()`. Preserved all piece silhouettes, capture rings, themes, walnut bishop/pawn readability, and camera behavior unchanged. |
| H2 | Done | Kept `board3d.js` behind the existing lazy-loading proxy (`board_utils.js`) so 2D sessions never download Three.js or 3D assets. Verified shared `cachedBoardTexturesMap` stays intact (not disposed per instance). |
| H3 | Done | Fixed missing `markersGroup`/`arrowsGroup`/`hoverMesh` disposal in `destroy()` and missing `this.previewArrowMesh = null` reset in `_rebuildArrows()`. Verified full Chromium WebGL suite (`tests/browser/test_board3d.py`): **3 passed** (45.68s). |

## 4. Verification and release

| ID | Status | Evidence required |
| --- | --- | --- |
| V1 | Done | `tests/js/core.test.mjs` passed **17/17** (187ms, `0` todo) via Playwright's bundled `node.exe` (`v26.15.1`). Added `js-unit` job (`node-version: "22"`, `node --test tests/js/core.test.mjs`) to `.github/workflows/tests.yml`. |
| V2 | Done | `.venv\Scripts\python.exe -m pytest -q` passed **32/32** (9.97s). Retired legacy gameplay endpoint tests were replaced with `/api/content/*`, `/api/commit` CAS/conflict rollback, and `404`/`405` retirement checks. |
| V3 | Done | `.venv\Scripts\python.exe -m pytest -q -m browser` passed **47/47** (197.72s) across local FastAPI and static `/tactics` builds (including `test_e2e_matrix.py`, `test_runs.py`, `test_visualize.py`, `test_board3d.py`, `test_browser_smoke.py`). |
| V4 | Done | `scripts.validate_packs` passed (**4,303** unique rated puzzles). Temp static builds passed for `subpath-on` (31 pages, `admin=False`, `vis=True`), `root-on` (31 pages), and `subpath-off` (26 pages, `vis=False`). |
| V5 | Done | Cross-runtime import/export/migration, v1 `sessions` backup migration, invalid import rollback, and stale-write `409` conflicts verified across `test_runs.py`, `test_core.py`, and `core.test.mjs`. |
| V6 | Done | First-party LOC: **21,658 → 21,534** (**−124 net**; Python **−556**, HTML **−7**, CSS `0`, JS `+439`). Static `meta.json`: **47,898 B → 4,714 B (−90.2%)**. Static `/tactics` total: **10,132,010 B → 10,023,357 B (−108.7 KB)**. |
| V7 | Done | Final dead-code search returned **0** stray references (`staticRequest`, `apiJson`, retired Python helpers/constants). Updated `README.md` (architecture, test commands) and `CHANGELOG.md`. |

### Commit and rollback policy for implementation

Keep bug fixes, engine extraction, storage changes, caller migrations and deletions in independently reviewable commits. For each commit record the task IDs, behaviour affected, tests run, removed code, remaining callers and rollback instructions. Avoid combining a storage-format change with a UI rewrite. Preserve compatible data through the cutover. If a storage upgrade becomes necessary, verify backup and restore on copies before shipping it.

For rollback, revert the affected application slice without discarding newer learner progress. If an older version cannot read newer data, preserve the current database and export first. Restore a verified compatible copy separately. Never automatically reset a learner's progress to recover from a failed upgrade.

**Completion criterion** — One implementation decides every learner action. The same fixture and action sequence gives equivalent results in both runtimes. Storage differences stay inside adapters. Adding a standard pack requires data and registration, without edits across trainers and dashboards. All confirmed defects have regression coverage and all temporary compatibility paths have an explicit disposition.

## Refactor log

### Section V · Verification and release (`V1`–`V7`)

- **Base commit:** `1718c30`.
- **CI & Docs:** Added `js-unit` job (`node-version: "22"`, `node --test tests/js/core.test.mjs`) to `.github/workflows/tests.yml`. Updated `README.md` (Node test command, retired routes, updated architecture layout) and `CHANGELOG.md`.
- **Full verification (`96/96` automated tests passed, `0` failed, `0` todo):**
  - `V1` Node JS unit (`tests/js/core.test.mjs`): **17 passed** (187ms)
  - `V2` Python core (`.venv\Scripts\python.exe -m pytest -q`): **32 passed** (9.97s)
  - `V3` Chromium E2E (`.venv\Scripts\python.exe -m pytest -q -m browser`): **47 passed** (197.72s)
  - `V4` `scripts.validate_packs`: **4,303** unique rated puzzles — all checks passed. Temp static builds: `subpath-on` (31 pages, `admin=False`, `vis=True`), `root-on` (31 pages, `admin=False`, `vis=True`), `subpath-off` (26 pages, `admin=False`, `vis=False`).
- **Final metrics vs Section A baseline (`V6`):**
  - First-party LOC: **21,658 → 21,534 (−124 net)** — `.py` `8,921 → 8,365` (**−556**), `.html` `1,888 → 1,881` (**−7**), `.css` `2,606 → 2,606`, `.js` `8,243 → 8,682` (`+439`).
  - Static `data/meta.json`: **47,898 B → 4,714 B (−90.2%)**.
  - Static `/tactics` dist total: **10,132,010 B → 10,023,357 B (−108.7 KB)**.
- **Final dead-code audit (`V7`):** Zero stray references to `staticRequest`, `apiJson`, `record_completion`, `build_deck`, `puzzle_or_404`, `rule_errors`, `_empty_dashboard`, `summarize_states`, `pre_index`, `default_sets`, `defaultSets`, `ATTACKING_THEMES`, `MIN_SOLVER_MOVES`, `SQUARE_SIZE`, `pack_nav_url`, `phase1_summary`, `home_cards`, or `phase2_overview` (only unrelated `min_solver_moves` candidate-query param in Admin).

### Section H · Simplify 3D without changing the board (`H1`–`H3`)

- **Base commit:** `6ee0081`.
- **Changes:**
  - `app/static/js/board3d.js`: Profiled listeners, RAF cancellation, texture caching, and disposal. Extracted `disposeObject3D()` and `disposeGroup()` reused by `_rebuildMarkers()`, `_rebuildArrows()`, `_setPreviewArrow()`, and `destroy()`.
  - Fixed stale `this.previewArrowMesh` reference after `_rebuildArrows()` and disposed per-instance `markersGroup`, `arrowsGroup`, and `hoverMesh` in `destroy()` while leaving shared `cachedBoardTexturesMap` untouched.
  - Preserved lazy loading (2D sessions never download Three.js/3D assets), piece silhouettes, walnut bishop/pawn readability, capture rings, themes, orbit, `My View`, arrows, and circles identically.
- **Verification:**
  - Chromium WebGL 3D E2E (`tests/browser/test_board3d.py`): **3 passed** (45.68s).
- **Next:** Final Section V (full verification & release audit, `V1`–`V7`).

### Section G · Render progress once and retire Python gameplay paths (`G1`–`G6`)

- **Base commit:** `cb94b17`.
- **Deleted files:**
  - `app/routes/puzzles.py` (111 lines)
  - `app/services/completion.py`
  - `app/domain/public.py`
- **Major deletions & simplifications:**
  - `app/main.py`: Removed `puzzles.router`.
  - `app/routes/phase1.py`: Removed `Phase1AttemptIn`, `_example_or_404`, and `/api/phase1/{attempt,hint,solution}` (**-60 lines**).
  - `app/deps.py`: Removed dead `puzzle_or_404()` and `rule_errors()` (**-21 lines**).
  - `app/progress/dashboard.py`: Reduced **84 → 6 lines** (removed `dashboard()`, `summarize_states()`, `_counts()`, `_dicts()`; kept only `is_open_mistake()` for Admin).
  - `app/progress/__init__.py`: Dropped `dashboard` and `record_completion` exports.
  - `app/progress/repository.py`: Removed dead `record_completion()` and `_rate_first_completion()` (**-80 lines**).
  - `app/services/deck.py`: Removed dead `build_deck()`, `_deck_item()`, `puzzle_status()`, and `matches_filter()` (**-75 lines**).
  - `app/services/views.py`, `app/routes/pages.py`, `scripts/build_static.py`: Removed SQLite progress reads on `/phase3` & `/phase3/{sub}`, deleted `_empty_dashboard()` and unused `d=d` arg to `settings.html`.
  - Retained `app/domain/game.py` (Admin authoring & validation) and `app/progress/rating.py` (bounds constants & K-factor checks).
- **Test updates:** Ported `tests/test_core.py` (also asserting all 10 legacy gameplay endpoints return `404`/`405`), `tests/browser/test_browser_smoke.py`, `tests/browser/test_runs.py`, and `tests/browser/test_e2e_matrix.py` to `/api/content/*` + `/api/commit`.
- **Verification:**
  - Node JS unit (`tests/js/core.test.mjs`): **17 pass, 0 fail, 0 todo** (164ms).
  - Python core (`.venv\Scripts\python.exe -m pytest -q`): **32 passed, 47 deselected**.
- **Next:** Section H simplifies `board3d.js` safely without changing visuals or controls.

### Section F · Unify trainer behaviour and migrate callers (`F1`–`F6`)

- **Base commit:** `629784e`.
- **Changes:**
  - Rewrote `app/static/js/backend.js` as a clean dual-mode content & progress adapter — **completely deleted `staticRequest` and `apiJson`**. Local mode uses `/api/content/*`, `/api/collections`, `/api/training`, `/api/commit`, `/api/export`, `/api/import`, `/api/reset`; static mode uses bundled `/data/*.json` and IndexedDB `commitPrepared()`.
  - Migrated `training.js` (`record()`, injected `loadCollections`/`persistCollections`/`persistOutcome`), `play.js`, `phase1_lesson.js`, `visualize.js`, `dashboard.js`, `visualize_hub.js`, and `settings_page.js` onto direct ops and `engine.js`.
  - **Bugs caught & fixed by real Chromium E2E:**
    - `database.js`: Allowed legacy `sessions` table in v1 backups during `validateBackupPayload()`.
    - `training.js`: Split `shouldScoreRun` (updates collection run results) from `shouldRecordState` (updates `puzzle_state` including Mistake Notebook recovery & free practice, skipping trials only).
    - `repository.py` & `database.js`: Always insert `rating_history` row on first lifetime rated completion even when rounded Elo `delta == 0` (matching prior contract).
  - Updated `tests/browser/test_browser_smoke.py` (asserts 0 legacy `/api/puzzle/`, `/api/attempt`, `/api/hint`, `/api/solution` requests during play, resets state between tests), `tests/browser/test_runs.py` (uses `exportProgress`/`saveCollections`/`importProgress`), and `tests/js/core.test.mjs` (updates B01 mocks + adds v1 `sessions` backup test).
- **Deleted paths:** `staticRequest` fake HTTP dispatcher, `apiJson`, legacy `recordCompletion`/`markPhase1Example` wrappers in `backend.js`.
- **Verification:**
  - Zero matches for `staticRequest`, `apiJson`, or legacy gameplay `/api/*` paths across `app/static/js/`.
  - Chromium E2E (`test_browser_smoke.py`, `test_visualize.py`, `test_runs.py`): **36 passed** across local FastAPI and static `/tactics` (71.89s).
  - Node JS unit (`tests/js/core.test.mjs`) & Python core (`pytest -q`): verified green.
- **Next:** Section G renders progress once and retires the legacy Python gameplay routes/helpers.

### Section E · Separate storage and content from gameplay (`E1`–`E8`)

- **Base commit:** `f794482`.
- **Changes:**
  - `app/services/deck.py`, `scripts/build_static.py`: Extracted shared `serialize_pack_entry()` and `phase1_chapters_payload()` so FastAPI and static Pages share one serializer (removed local copies and unused `admin_state` import from `build_static.py`).
  - `app/routes/learner.py`: Added narrow content endpoints (`/api/content/{catalog,pack/{pack},phase1,visualize,trial-pools}`) with feature gating and 404s for unknown/disabled packs, plus `POST /api/commit`.
  - `app/progress/repository.py`: Added strict `commit_prepared()` validating allowed keys, types (rejecting `bool`-as-`int`), rating bounds, collection revisions (`409`), and `expected_rating` compare-and-swap (`409`) inside one atomic SQLite transaction without recomputing gameplay or Elo.
  - `app/progress/portability.py`: Hardened `validate_collection()` to match JS `validateBackupPayload()` (rejects `bool`-as-`int`, `solved > total`, negative/invalid nullable `correct_ms`, empty keys).
  - `app/static/js/database.js`: Added `commitPrepared()` accepting prepared mutations with both collection revision and `expected_rating` checks; added `clearExitRecord()` called on `erase()`, successful `replaceDatabase()`, and corrupt exit payloads.
- **Verification:**
  - Node JS unit (`tests/js/core.test.mjs`): **17 pass, 0 fail, 0 todo** (173ms; includes `E6` `solved > total` and negative `correct_ms` checks).
  - Python core (`.venv\Scripts\python.exe -m pytest -q`): **35 passed, 47 deselected** (includes new `test_content_endpoints_and_prepared_commit_conflicts` covering `E1`, `E4`, `E5` stale-rating `409` rollback, and `E6`).
- **Note / next:** Legacy `database.js:commit()` and legacy FastAPI gameplay routes remain temporarily until Sections F and G migrate callers and retire them.

### Section D · Extract the JavaScript gameplay engine (`D1`–`D7`)

- **Base commit:** `a91ef85`.
- **Changes:**
  - Added pure zero-DOM `app/static/js/engine.js` (depends only on `vendor/chess.js` and `packs.js`) consolidating `parseUci`, `orientation`, `mateIn`, `buildStepFrames`, `publicPuzzle`, `positionAfter`, `boardAt`, `validateMove`, `puzzleHint`, `puzzleSolution`, `analysisLinks`, `statusOf`, `matchesFilter`, `orderPackEntries`, `selectMistakeStates`, `projectDeckItem`, `drawTrialSample`, `expectedScore`, `ratingChange`, and `nextPuzzleState`.
  - Updated `app/static/js/backend.js` to import and reuse `engine.js` (removing ~215 duplicated lines).
  - Updated `app/static/js/database.js` (`commit()`) to reuse `nextPuzzleState()` and `app/static/js/training.js` (`trialDeck()`) to reuse `drawTrialSample()`.
  - Decoupled `app/static/js/visualize/session.js` from `cm-chessboard`/`board_utils.js` by importing `buildStepFrames` directly from `engine.js` (re-exported by `board_utils.js`).
  - Added `'engine'` to `base.html` importmap for cache busting.
- **Verification:**
  - Node JS unit (`tests/js/core.test.mjs`): **17 pass, 0 fail, 0 todo** (147ms; covers `D1`–`D7`, including `VisualizeSession` running purely in Node).
  - Python core (`.venv\Scripts\python.exe -m pytest -q`): **34 passed, 47 deselected** (8.75s).
- **Note / next:** `backend.js` still retains its dual-mode HTTP dispatcher until Section F moves callers; Python `domain/game.py`, `public.py`, and `completion.py` stay until Sections E–G cut over.

### Section C · One catalog, one pack registry (`C1`–`C5`)

- **Base commit:** `06bde48`.
- **Changes:**
  - `app/domain/packs.py`, `app/static/js/packs.js`: Removed hardcoded `default_sets`/`defaultSets` (`180`, `123`, `123`, `36`). Centralized `TRIAL_SET_COUNT = 4` and `TRIAL_SET_SIZE = 9` in `packs.js`.
  - `app/services/deck.py`: Added deterministic 12-char SHA-256 `version` to `training_catalog()` shared by FastAPI `/api/training` and static `data/training.json`.
  - `app/services/views.py`: `_visualize_options()` now supplies live `sets` count from `store.pack_sets(pack)`.
  - `app/static/js/play.js`, `app/static/js/training.js`, `app/static/js/visualize.js`: Replaced all `defaultSets || 123` fallbacks and hardcoded trial constants with data-derived `deckMeta.sets` / `payload.sets` and `TRIAL_SET_COUNT`/`TRIAL_SET_SIZE`.
  - `app/templates/base.html`, `app/static/js/backend.js`: Exposed `window.CTP.assetVersion` and appended `?v=<assetVersion>` to static JSON fetches for cache invalidation across updates.
  - `scripts/build_static.py`: Emitted `version` in `data/meta.json` and dropped unused `track_meta`, `phase1_summary`, and `active_ids` (**47,898 B → 4,714 B**, **-90.2%**).
- **Deleted paths:** `store.phase1_totals()`, `store.track_meta()` in `app/content/store.py`; dead `app.state.phase1_totals` and `app.state.track_meta` in `app/main.py`; `track_meta`, `phase1_summary`, and `active_ids` from static `data/meta.json`.
- **Verification:**
  - Node JS unit (`tests/js/core.test.mjs`): **14 pass, 0 fail, 0 todo** (116ms; added `C4` synthetic standard-pack contract test).
  - Python core (`.venv\Scripts\python.exe -m pytest -q`): **34 passed, 47 deselected** (8.50s).
  - Static `/tactics` temp build: **31 pages**, `meta.json` `4,714` B (`['active_example_ids', 'pack_meta', 'pack_totals', 'track_labels', 'version']`), `training.json` `133,970` B (`version: 0128ccb92041`), `version match: True`.
- **Note / next:** `test_js_packs_matches_python_packs` remains alongside the new contract checks until `D1`–`D7` finish extracting the JS gameplay engine (Section D).

### Section B · Stabilize visits and remove obvious waste (`B01`–`B07`, `B8`–`B11`)

- **Base commit:** `2f79d11`.
- **Bugs fixed (`B01`–`B06`):**
  - `B01` (`training.js`): Replaced mutable visit fields with per-visit objects captured before enqueueing; `adopt()` never overwrites another visit's `recorded` or `saved` flags. Added optional `{ api, byId }` constructor defaults so `Training` is directly testable in Node without DOM mocks.
  - `B02` (`trainer_chrome.js`, `visualize.js`): Added pure `createActiveClock()` that accumulates the running segment on `pause()` without checking `document.hidden` and restarts interval ticks + 5s checkpoints on `resume()`. Replaced Visualize's inline timer loop.
  - `B03` (`database.js`): Extracted pure `validateBackupPayload()` checking plain objects, known tables, unique PKs, valid ISO timestamps, non-negative integers, `solved <= total`, and nullable historical `correct_ms`. Runs before any IndexedDB store is cleared.
  - `B04` (`packs.js`, `runs.js`, `play.js`, `backend.js`): Added strict `parseSetNo()` (rejects partial strings, zero, negative, fractional, and out-of-range sets). Canonicalized `collectionKey()` and `packProgress()`, and required every canonical set key `1..setCount` before archiving a cycle. Added `typeof window !== "undefined"` guard in `backend.js:isStaticMode()`.
  - `B05` (`visualize.js`): Replaced silent `training.open()` failure catch with a persistent error state offering `Retry` or explicit `Practice untracked`.
  - `B06` (`visualize.js`): Added `flushActiveVisit()` before `load()` replaces the outgoing visit (Jump/Next/Prev/mode/depth/restart) while keeping interaction-based timer start. Verified `play.js` flushes via `leavePuzzle()`.
  - `B07`: Verified all 20,804 reachable `(k, user-puzzle, score)` pairs (`400..3000`, `k in {2,24}`, `score in {0,1}`) have **0** exact or near-`.5` deltas; JS `Math.round` matches Python `round` on all 7 fixtures.
- **Deleted paths (`B9`–`B11`):**
  - `views.home_cards()`, `views.phase2_overview()`, unused `progress`/`PART1_TRACKS` imports in `app/services/views.py`.
  - `progress.phase1_summary()` and its re-export in `app/progress/__init__.py`.
  - `packs.pack_nav_url()` in `app/domain/packs.py`.
  - `SQUARE_SIZE` in `app/static/js/board3d.js`.
  - `MIN_SOLVER_MOVES` and `ATTACKING_THEMES` in `tactics/config.py`.
  - `pre_index` from `app/domain/public.py`, `scripts/build_static.py`, and `app/static/js/backend.js`.
  - Hidden `#history-box`/`#history`/`#line`/`#line-label`/`#played` placeholders from `app/templates/visualize.html` and `app/static/js/visualize.js`; updated `tests/browser/test_visualize.py` to assert visible `#v-seq-box` / `#v-seq-moves`.
- **Verification:**
  - Node JS unit (`tests/js/core.test.mjs`): **13 pass, 0 fail, 0 todo** (148ms; covers B01 deferred & rejection, B02 fake clock, B03 malformed & duplicate backups + nullable `correct_ms`, B04 aliases & synthetic cycle, B07 Elo rounding).
  - Python core (`.venv\Scripts\python.exe -m pytest -q`): **34 passed, 47 deselected** (9.12s).
  - Chromium Visualize E2E (`tests/browser/test_visualize.py`): **3 passed** (19.43s).
- **Retained / next:** Kept `store.phase1_totals()` and `store.track_meta()` while `scripts/build_static.py` and `test_core.py` still read them (next up: Section C registry/catalog unification).

### Section A · Baseline and test harness (`A1`–`A5`)

- **Base commit:** `b1b3ee2` (clean working tree; earlier cleanup already committed on top of planning commit `66a8c7d`).
- **Caller inventory (`A2`):**
  - `apiJson` callers: `dashboard.js` (`/api/training`, `/api/collections`), `training.js` (`/api/trial-pools`, `/api/collections`, delegated POSTs), `play.js` (`/api/deck`, `/api/puzzle/{id}`, `/api/attempt`, `/api/finish`, `/api/hint`, `/api/solution`, `/api/analysis`), `visualize.js` (`/api/attempt`, `/api/finish`), `visualize_hub.js` (`/api/collections`), `phase1_lesson.js` (`/api/phase1/attempt`, `/api/phase1/hint`, `/api/phase1/solution`), `settings_page.js` (`/api/export`, `/api/import`, `/api/reset`). Admin uses `postJson` (`/api/admin/*`) in `admin.js` / `admin_phase1.js` and stays HTTP-backed.
  - `staticRequest` in `backend.js` simulates 14 `/api/*` paths (`/api/training`, `/api/trial-pools`, `/api/deck`, `/api/puzzle/*`, `/api/attempt`, `/api/finish`, `/api/hint`, `/api/solution`, `/api/analysis`, `/api/collections`, `/api/export`, `/api/phase1/{attempt,hint,solution}`, `/api/import`, `/api/reset`).
  - Python domain/service runtime callers: `app/routes/puzzles.py` and `phase1.py` call `game`, `deck`, and `completion`; `progress/repository.py` calls `rating`; `content/store.py` and `routes/admin_phase1.py` call `game.orientation`; `services/admin_catalog.py` calls `game` and `packs`; `routes/learner.py` calls `deck.training_catalog`; `routes/pages.py` calls `deck.heading`; `scripts/build_static.py` calls `deck.trial_pools`, `deck.training_catalog`, and `rating.START_RATING`.
  - Static JSON outputs (`scripts/build_static.py`): `data/packs/*.json` (8 packs), `data/trial-pools.json`, `data/training.json`, `data/phase1_chapters.json`, `data/meta.json`, `data/visualize_v.json` (13 JSON files total).
  - Pure-module coupling note: `app/static/js/visualize/session.js` imports `buildStepFrames` from `../board_utils.js`, which pulls in `cm-chessboard` — to be decoupled in `D1`.
- **Test harness & fixtures (`A3`, `A4`):**
  - Added `tests/js/core.test.mjs` and `tests/js/fixtures.json` (no `package.json`, no extra dependencies). Note: system `node` is not on `PATH` on this machine; tests run with `.venv\Lib\site-packages\playwright\driver\node.exe` (`v26.15.1`).
  - Verified all 6 malformed backup fixtures are rejected by Python `portability.import_all` on a temporary DB (`CTART_PROGRESS_DB`), and recorded Python `rating.rating_change` baseline outputs for 7 representative Elo samples.
- **Baseline metrics (`A5`):**
  - First-party LOC (excl. vendor, data, tests, dist, books, mockups, tmp): **21,658** (`.py` 8,921, `.js` 8,243, `.css` 2,606, `.html` 1,888).
  - Largest JS files: `board3d.js` (2,160 / 77,934 B), `play.js` (1,469 / 46,882 B), `visualize.js` (679 / 22,580 B), `backend.js` (603 / 20,968 B), `dashboard.js` (518 / 29,907 B).
  - Static build (`/tactics`, temp dir): **31** HTML pages, **13** JSON files (`meta.json` 47,898 B, `training.json` 133,945 B, `visualize_v.json` 139,144 B, `phase1_chapters.json` 47,191 B, `trial-pools.json` 8,534 B, packs 25 KB–559 KB), **10,132,010** B total, **366,977** B static excl. vendor.
  - Verification: Python core `.venv\Scripts\python.exe -m pytest -q` → **34 passed, 47 deselected** (8.77s); Node unit `tests/js/core.test.mjs` → **7 pass, 0 fail, 4 todo** (158ms; `B04` placeholder already reproduces `p3_2:01` vs `p3_2:1`).
- **Deleted paths:** None in Section A (baseline/harness only).
- **Outstanding risks:** System `node` is absent locally (CI will need Node 22+ or `.mjs`-compatible runner in `V1`). `B01`–`B04` and `B05`–`B07` are next in Section B.

### Planning checkpoint · JavaScript gameplay decision

- Branch `maintainability-updates`. Starting HEAD `ada8b91`. This commit records the plan and prior work log only. The existing application edits, tests, README changes and pack changes are outside this commit.
- The audit counted approximately 21,632 first-party lines across Python, JS, CSS and HTML, excluding vendor code, data and tests. The largest JS files were `board3d.js` (2,160), `play.js` (1,469), `visualize.js` (679), `backend.js` (603) and `dashboard.js` (518). Recount at implementation start.
- Four defects were reproduced with isolated clocks, deferred writes, import checks and real set membership. Three additional risks need confirmation. No new gameplay fixes are claimed by this checkpoint.
- Future log entries should include the commit ID, task IDs, reason, changed behaviour, deleted paths, verification results and outstanding risks. Keep the log descriptive so only the active checklist carries task statuses.

### Earlier cleanup · Historical working-tree record

The following entries describe the earlier pass and its verification at the time. They are historical, not a claim that every dependency was removed or that the next migration has begun. Later audit findings above supersede earlier assumptions, especially around timer recovery, remaining `pre_index` fields and redundant progress projections.

#### 0. Branch, Plan & Pre-alignment Removal

- Create `maintainability-updates` branch — Branched cleanly from `dev`
- Add status-tracked plan in `README.md` & `REFACTOR_PLAN.md` — Updated with final verified statuses
- Delete obsolete Pre-alignment files & pack — Removed `tactics/prealignment.py`, `scripts/build_prealignment.py`, `app/templates/prealignment.html`, `data/packs/prealignment.json`, cleaned `data/packs/manifest.json`
- Remove Pre-alignment from `README.md`, `features.toml`, `app/features.py`, `base.html` — Kept `features.visualize` intact
- Remove Pre-alignment from Python `app/` (`packs.py`, `store.py`, `pages.py`, `deck.py`, `views.py`, `build_static.py`) — Also removed `pre_sets()`, `prealignment_overview()`, and `REVEAL_WHEN_TRIED`
- Remove Pre-alignment from `tactics/` & `scripts/` (`config.py`, `bake_admin.py`, `phase0.py`, `phase3.py`, `build_phase_v.py`) — Removed `PREALIGNMENT_*` constants
- Remove Pre-alignment from `tests/` (`conftest.py`, `test_core.py`, `test_visualize_data.py`, `browser/test_runs.py`) — Fixed `conftest.py` `live_server` env var and removed prealignment tests
- Remove Pre-alignment from `app/static/js/` (`packs.js`, `static_hydrate.js`, `backend.js`, `dashboard.js`, `play.js`), `base.css` & `play.html` — Zero stray `prealignment` references left in codebase

#### 1. Single Source of Truth for Pack Metadata

- Expand `app/domain/packs.py` with `PACK_META`, `PHASE3_PACK_BY_SUB`, `VISUALIZE_STAGE_TITLES`, `pack_back_url`, `pack_nav_url`, `pack_badge` — Single Python registry; preserves existing helpers
- Mirror `PACK_META`, `PACK_SUBTITLES`, `MODE_TITLES`, `MODE_SUBTITLES`, `HISTORY_CAP`, `isRated`, `kFactorFor`, `packBackUrl`, `packNavUrl`, `packBadge` in `app/static/js/packs.js` — Keeps regex-compatible exports
- Collapse ternary chains in `app/static/js/play.js` (`deckTitle`, `syncPlayHeader`, `badgeTone`, `badgeText`, `#play-subtitle`, stale `51` fallback) — Uses `PACK_META[cfg.pack]` / `packBadge()` / `packBackUrl()`
- Fix label drift & hardcoded pack lists in `app/static/js/dashboard.js` (`names`, `mixed`, `phases`, `1500`, `isV`) — Reads canonical titles/constants from `packs.js`
- Replace inline pack back routes & hardcoded set count in `app/static/js/visualize.js` — Uses `PACK_META` (`defaultSets`, `backUrl`)
- Use `packs.js` helpers in `database.js`, `runs.js`, `training.js`, `backend.js` — Replaced inline `1500`, `isRated`, `K_FACTOR`, `HISTORY_CAP=7`, `"mixed"`, `"Mistake Notebook"`
- Remove 7-branch Jinja pack ternaries from `play.html` — Uses `back_url`, `badge_tone`, `badge_text` from routes
- Extend `test_js_packs_matches_python_packs` in `tests/test_core.py` — Verifies `K_FACTOR`, `K_FACTOR_P2`, `START_RATING`, `PACK_SUBTITLES`, `PACK_CODES` too
- Replace `visualize.js` `resolveStaticPayload` inline objects & `admin*.html` badge maps — Static decks carry the server mode flags, default track and band indices. Admin badges use `pack_badge()`.

#### 2. Dead Code Removal & Latent Bug Fixes

- Remove dead `app/main.py` `app.state.templates`/`asset_v` & unused imports — Verified zero callers
- Add `features.VISUALIZE` & `features.parse_bool()`, reuse in `templating.py` — Dropped unused `total_puzzles`, `track_count`, `1500` in `templating.py`
- Remove dead `rating.py` `"skipped"` branch, `admin_state.get_note`, `candidates.reload_meta`, `repository.set_meta`, unused `progress/__init__.py` exports — Pure dead-code removal
- Remove unused `FinishIn.ply`, dead `GET /api/active-ids`, inline imports in `learner.py` — Extracted `PuzzleStatsIn` base model in `puzzles.py`
- Remove unused `proto_count: 65` in `app/services/views.py` — Zero readers
- Clean dead imports/constants in `tactics/` (`config.py` dup `"mate"`, `phase0.py` shadowed `PIECE_VALUES`, `lichess.py`, `phase3.py`, `build.py`, `candidate_build.py`) — Preserved curve/selection behavior
- Remove dead `visualize.js:showLine`, `backend.js:clientDashboard`/`clientExportAll`/unused `per_pack`, `board_utils.js` unreachable `else` — Verified zero callers
- Remove dead `board3d.js` locals (`headLen`, orphaned `borderGeo`, redundant ternary) & reuse `PIECES_3D_SETS` — Also added `_resetDraggedPiece` & `_pointerDist`
- Fix `play.js` `const training` placement, stale `51` fallback & remove dead countdown timer — Also fixed `closePlayMenu` & parent-menu close bug for `#analysis-panel`
- Fix missing `pagehide` exit-timer recovery in `visualize.js` — Parity with `play.js`
- Remove double-hydration on `/prealignment` — Deleted with Pre-alignment

#### 3. Shared Trainer Chrome & Jinja Macros

- Extract `app/static/js/trainer_chrome.js` (popovers, fullscreen, mobile drawer, responsive placement, 3D toggle, clipboard, clock, numbered move rows) — Wired into `base.html` importmap for cache busting
- Update `play.js` and `visualize.js` to consume `trainer_chrome.js` — Removed ~250 lines of duplicate chrome/popover/drawer code
- Extract `app/templates/_play_macros.html` (`run_choice_dialog`, `play_mobile_head`, `icon_fullscreen`, `icon_menu_btn`, `icon_settings_btn`, `analyze_menu`, `drawer_close_btn`, `move_nav`, `promotion_dialog`, `drawer_peek`) — Eliminates ~170 duplicate HTML lines & 6 duplicated inline SVGs
- Extract `app/templates/_vdemo.html` for shared tutorial copy/mount — Used by `visualize.html` & `visualize_hub.html`
- Update `play.html`, `visualize.html`, `visualize_hub.html`, `phase1_lesson.html` to use macros & `{% block scripts %}` — All DOM IDs & hidden compat hooks preserved
- Share `bindChessInput` with `phase1_lesson.js` & `move_nav` in `admin_puzzle.html` — Play and lessons share hints, validation and promotion handling. Admin retains its play button and step label.

#### 4. CSS Dead Rules, Duplicates & Theme Cleanup

- Trim dead selectors in `app/static/css/base.css` (`.theme-switcher*`, `.hero*`, `.rating-card*`, `.card*`, `.bar.blue/.purple`, `.trainer-panel`, `.move-progress`/`.pip*`, `.panel-actions`, `.session-stats`, `.help`, `.phase0-stages`, `.stage-card*`, `.lesson-toc*`, `.home-hero*`, `.home-choices*`, `.choice*`, `.home-stats*`, `.choice-pre`) — ~212 dead lines removed; live `.board-solve-actions.panel-actions` preserved
- Remove dead selectors in `app/static/css/training.css` — `.trainer-side`, `.trainer-controls*`, `.play-head-tools .timer`, `.v-feedback-row*`
- Remove unused `--orange`, `--bg-glow-1`, `--bg-glow-2` & dead legacy selectors across all 5 `themes/*.css` — Identical visual appearance across all 5 themes
- Consolidate duplicate `@media` blocks & remaining UI-refresh selector merges in `base.css` — Merged the 900px and 520px rules and folded final styles into the body, navigation, buttons, boards and panels.

#### 5. Python `app/` Deduplication & `scripts/build_static.py` Convergence

- Share `sort_key`, `lookup_replacement`, `_totals`, drop redundant `effective_by_id` loop in `store.py` — Reused in `admin_catalog.py` & `routes/admin.py`
- Share `is_open_mistake()` from `progress/dashboard.py` — Reused in `admin_catalog.py` & `views.py`
- Share `_chapter_images()`, `_phase1_dir()`, `game.orientation()` in `routes/admin_phase1.py` — Eliminated duplicate image listing & FEN orientation logic
- Share `_proto_payload()`, `VISUALIZE_PLAY_SUBTITLE`, `phase1_chapter_cards()` in `views.py` — Reused in `routes/phase1.py` & `scripts/build_static.py`
- Drop redundant `_dashboard(request)` & unused template context in `routes/pages.py`, `routes/phase1.py`, `scripts/build_static.py` — `home.html` uses global `{{ rating }}`; kept `progress.dashboard()` intact for `tests/test_core.py`
- Extract `_insert_rows()` in `app/progress/portability.py` — Shared by `initialize()` and `import_all()`

#### 6. `tactics/` & `scripts/` Consolidation

- Share candidate queries, track matching, exclusions and quality thresholds — Admin, Learning, Apply, Visualize and analysis use common helpers
- Extract shared `fetch_games_ndjson()` in `tactics/visualize.py` — Reused by `scripts/build_visualize.py` & `scripts/build_phase_v.py`
- Simplify `tactics/analysis.py:build_report` with `_row()` helper — Deduplicates track rows and `"other"`
- Consolidate Parquet sampling and file hashing — Both samplers use `tactics/hf_sample.py`. The 100k CSV matched the original SHA-256.
- Repair legacy pack builders, audit and validator — Tested the full and practice-only rebuilds in a temporary directory. All four rated packs validated.

#### 7. Internal Cleanups

- `app/static/js/board3d.js`: extract `_resetDraggedPiece`, `_pointerDist`, remove dead code & reuse `PIECES_3D_SETS` — Public API & visuals unchanged
- Extract `app/static/js/admin_utils.js` (`postJson`, `lichessEditorUrl`) & use in `admin.js` / `admin.html` — Excluded from static build via `ADMIN_STATIC_FILES`
- Move inline scripts from `settings.html` (130 lines) & `admin.html` (18 lines) into JS modules — Created `app/static/js/settings_page.js`
- Add `doneCount()` helper in `app/static/js/visualize_hub.js` — Replaced 3 inline copies
- Adopt `admin_utils.js` in `admin_phase1.js`, collapse thin `hub.html` shells, simplify `analysis.html` row loop, deduplicate `tests/browser/` helpers — Four pages share `hub.html`. Analysis uses one row loop. Chromium suites share static serving, settings and move helpers.

#### 8. Final Verification

- Zero stray `prealignment` references — Verified via repo-wide search (only negative assertion in `tests/test_core.py`)
- Run `.venv\Scripts\python.exe -m pytest -q` (core suite) — **34/34 passed**
- Run `.venv\Scripts\python.exe -m pytest -q -m browser` (Playwright Chromium E2E) — **47 tests covered** across the 46-test run and the updated four-test smoke suite. The latter covers lesson reset, Admin navigation and a mocked theory save.
- Verify `.venv\Scripts\python.exe -m scripts.build_static --out dist --base-path /tactics` — Built cleanly in a temporary directory (**31 pages**). Checked all four hubs and V.1 set numbers.
