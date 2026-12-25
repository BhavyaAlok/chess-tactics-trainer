# Training overhaul · implementation and handoff

Work on `feature/training-runs-indexeddb` only. Started from dev with an unrelated local .gitignore edit. Leave that edit alone. No deployment. Check git status and this ledger before resuming. Use isolated test databases and temporary static builds, never reset a real learner's progress.

## Task ledger

Status values are **Not started**, **In progress** and **Done**. When resuming, update the row before starting a change and record the command and outcome below when finishing. The first overhaul was pushed as `f8f1e2c` before follow-up work. Publishing is outside this task.

| Work | Status | Acceptance criteria |
|---|---|---|
| Branch, baseline and contract | Done | Isolated branch, scope and handoff documented |
| SQLite and portable backups | Done | Atomic v1 migration, v2 import, reset, preserve Elo and learning |
| IndexedDB | Done | Migrate ctp.progress.v1, transactional writes, upgrade handling, no whole-store rewrite on moves |
| Puzzle outcomes | Done | Latest and first outcome, times, two-solve recovery, first-only Elo |
| Collection engine | Done | Independent collections, jump, replay, resume, restart, replacement, first 3 + last 4 |
| Pack aggregation | Done | 3.2 and 3.3 first set summaries only, independent repeats |
| Board and timing | Done | Active time, checkpoints, exit, resume, run chooser, free practice |
| Notebook and dashboard | Done | Filters, recovery, continue, coverage, accuracy, times and comparisons |
| Guided trial | Done | Four sets of nine reused puzzles, isolated, resettable |
| Verification | Done | Core suite, migration, cross-mode backups, real browser tests against both builds |
| Handoff | Done | Update README, record decisions, limitations and test results |

## Follow-up ledger

| Work | Status | Decision |
|---|---|---|
| Score and timing | Done | Solve percentage and time per correct response only. Failed visits count toward traversal. |
| Overall runs | Done | Show partial sets and explicitly start the second and later cycles. |
| Trial and backups | Done | Sample four difficulty levels across phases, show a 30-day reminder in Settings. |
| Regression tests and handoff | Done | Cover both storage modes and update this document. |
| Training UI redesign | Done | Training path first, direct Notebook and Progress links, bounded resume, grouped sets, filtered review and four Progress tabs. See [UI redesign](UI_REDESIGN_SPEC.md). |
| Full-profile performance simulation | Not started | Deferred by request. Later seed all 4,518 curriculum positions, seven retained runs per collection, concurrent incomplete runs, Elo and hundreds of failures. Measure startup, navigation, saves and JSON round trips. |

Two consecutive independent solves still resolve a failure on the same day. Requiring different days is an optional future preference only. Keep existing track independence, resume from the initial position, retention and replacement rules. Do not add collection fingerprints or average ratings.

## Requirements and implementation sequence

1. Replace puzzle SRS, attempts and sitting logs with one record per played ID. Missing means unattempted. A wrong legal move, hint, solution or timeout fails the visit once. Keep pack, track, first and latest outcome/time, last played and last independent solve, times failed and recovery 0–2. Any failure reopens the notebook. Two independent solves resolve it. Only the first lifetime rated result changes Elo. Preserve Phase 1.1 example tracking.
2. Use SQLite locally and IndexedDB on Pages with portable v2 JSON. Migrate old attempts where available. Never infer a completed run from scattered legacy visits. Keep retired IDs and Elo, exclude retired puzzles from live coverage and practice. Preserve preferences separately.
3. Track 1.2 and 1.3 separately, each Phase 2 track and All Thematic independently, each Phase 3 set and optional prealignment set separately. One active run per collection. Use puzzle IDs for membership and a resume pointer. Skip and wrap around gaps. Count the first result and active time once. A replay changes lifetime performance only. Carry unfinished time across visits. Confirm restart. Completed collections offer a new run or free practice. Never lock a puzzle.
4. For 3.2 and 3.3 only, aggregate each set's first completion in the current pack cycle, in any order. Preserve that score on repeats and explain this in the chooser. Archive after all sets. Retain first three and latest four summaries plus lifetime count, best time per correct response and highest solve percentage per collection.
5. Replace Due, Solved review and mastery with a filterable Mistake Notebook. Show active runs, previous vs current performance, coverage, lifetime training time, accuracy, motif comparison and Elo. Add a guided trial with its own reset and no learner effects.
6. Test both runtimes from clean and migrated storage. Check navigation, duplicates, failure recovery, timers, retention, set order, import rollback, swaps, trial isolation, static base paths and keyboard/board controls.

## Decisions and pain points to revisit

- Legacy browser and SQLite flags disagree after some replays. Prefer chronological evidence. Unknown historical times must remain unknown.
- Browser shutdown can interrupt an asynchronous save. Checkpoint during play. Multiple open tabs, storage errors and stale clients need explicit handling.
- Time spent on a replay belongs to lifetime only. Starting a run in one collection must not advance another, even for the same ID.
- Never use puzzle IDs alone to identify trial progress. Trial borrows real IDs.
- Set ordering, changed pack membership, filtered decks and unfinished visits need explicit test cases. Document remaining trade-offs here.

## Storage contract and resume guide

Both runtimes use the same run engine in `app/static/js/runs.js`. The board controller in `training.js` proposes a change, sends it with the puzzle action, and adopts the new revision only on commit. A correct intermediate move commits nothing. The first legal mistake or hint records a failure before the next move. Additional mistakes and the eventual finish on the same visit cannot score twice.

- `puzzle_state` uses puzzle ID as key. Each attempted ID has a pack, track, status, first result, first and latest milliseconds, failure count, recovery count, last played and last solved timestamps. Solved means the latest visit was clean. A solved puzzle with recovery 1 is still in the notebook.
- `collections` stores one revisioned document for each track, drill, set, aggregate, trial or notebook timer. Co-locating the active run, bounded summaries, bests and lifetime time makes each collection update atomic. Keys include `p2_1:mate_in_2`, `p2_1:all`, `p3_2:1`, `p3_2`, `trial:1` and `notebook`. No slot IDs. Active results retain the first outcome and duration per ID. Pending times retain unfinished visits. The archive discards the maps.
- `rating_history`, `meta` and `phase0_learn_progress` preserve Elo, legacy time and lesson completions. Run retention never prunes personal bests. Adding or replacing puzzles can grow lifetime state.
- Local SQLite commits a validated move, its outcome, Elo and projected run changes in a transaction. Browser play uses IndexedDB with per-record writes on Pages. A revision mismatch asks the user to reload. Preferences stay in localStorage. On page exit, the static app also writes one short-lived timer delta under `ctp.exit:<basePath>`. The next load applies it only if the IndexedDB revision has not advanced, then removes it. It cannot score a puzzle. No sitting log, attempt log, scheduled review or new service.
- v2 JSON contains the same five tables in either runtime. Legacy attempts are folded in chronological ID order. Where old data cannot establish the first result, it stays unknown. Legacy sessions are discarded because they cannot establish runs. Save a v1 export before opening this branch with real progress. Older code cannot read the upgraded database. Before conversion the standard v1 SQLite schema generates a separate `progress.db-v1-*.bak` copy, including committed WAL data. Keep the copy private. Progress reset does not erase it. The browser removes ctp.progress.v1 only after successful conversion. Settings backups remain the way to move between profiles or devices.
- During development use `.venv\Scripts\python -m pytest -q` and `.venv\Scripts\python -m pytest -q -m browser`. Browser tests require Playwright and Chromium. The suite uses temporary SQLite and admin files, disposable browser contexts and a static site with a /tactics base path. Avoid running the live app on a real profile just to test migration.

## Agreed scoring and remaining trade-offs

- A puzzle is complete only on a clean solve. Failure records a scored visit and the learner can keep studying. A run finishes when every puzzle has a scored visit. Solve percentage divides clean solves by scored visits. Time per correct response divides the sum of clean solve times by clean solves, excluding every failed duration, replay and pending visit. Across sets, use the combined numerator and denominator. A dash indicates no correct responses or missing historical timing. The raw elapsed clock is for resumability and training time, never the speed record.
- Existing v2 summaries with mixed outcomes cannot reveal how long just the correct solves took. Keep their solve percentages, show no speed where unknown, and store `correct_ms` on new summaries. A zero-failure historical run has usable time. No new version or history table is needed.
- Resume restores the puzzle and elapsed time, starting the move sequence over. It does not save a partial board, arrows or orientation. A hint has already counted as a failure, so reopening that ID in the same run is free practice.
- Phase 3.2 and 3.3 start their first overall runs automatically. The pack dashboard combines frozen first set summaries with partial activity from eligible unfinished sets. A replay of a counted set contributes nothing further. After a full cycle, sets remain independent until the learner chooses **Start overall run**. A set run started independently stays independent across that boundary. Restart that set or start another set run to count it. Completed summaries survive replacements. Active IDs reconcile on reopening the collection.
- A forced browser exit can lose the interval since the last checkpoint. Browser data stays on the same device, profile and site. Clearing site data removes progress. Export regularly. Keep one active training tab for a given collection.
- Trial draws nine random IDs without replacement for each set. The four sources are 1.2 below 1200, 2.1 at 1200–1599, 3.1 at 1600–1999 and 3.2 at 2000+. IDs persist through replays and backups. Trial reset clears them. Earlier fixed draws already in progress stay playable until reset. No new phase or duplicated puzzle content.
- Settings shows a reminder after 30 days since this browser last requested a JSON download. A browser cannot verify where a user saved that file. Import and reset clear the reminder timestamp.

## Verification and handoff

- **Training UI redesign** passed all 61 tests (27 core, 34 Chromium) with `.venv\Scripts\python -m pytest -q --tb=short -m "browser or not browser"`. The tests use disposable SQLite and IndexedDB profiles, including a static build under `/tactics`. All application JS modules passed `node --check`. The python-chess asyncio deprecation warning remains.
- Checked a separate sample profile with 185 collections at 320, 390, 1024 and 1280 pixels. The local sample generator needed a temporary alias from `PACK_DIR` to `PACKS_DIR` for this preview. This was a layout check. The full-profile performance simulation remains deferred.

- **Follow-up verification · 57 passed, 0 skipped** in 49.75 seconds with the combined pytest command below. This includes 27 core tests and 30 Chromium tests. All project JavaScript modules passed Node syntax checks. The new tests cover clean-only timing, partial sets, frozen scores, manual pack restart, stable random trial draws, backup downloads and reminders. Static and FastAPI test fixtures use isolated Admin state so local edits cannot change the trial pool comparison. The performance simulation remains deferred.

- Ran `.venv\Scripts\python -m pytest -q --tb=short -m "browser or not browser"` on Windows with Python 3.14 and Playwright Chromium. **Baseline before follow-up · 50 passed, 0 skipped** in 44.95 seconds, comprising 27 core and 23 browser tests. The only warning came from python-chess referencing an asyncio API deprecated for Python 3.16.
- Both the isolated FastAPI server and a Pages build mounted under `/tactics` exercised jumps to 110 and back, resume, restart, timed failure, clean recovery, set replay choices, notebook filters, trial isolation and reset, stale revision rejection, malformed import rollback and 390-pixel mobile navigation. A browser test also transfers old localStorage progress through IndexedDB and SQLite and imports it back.
- The shared engine test models twelve runs, prunes the middle history without losing personal bests, completes sets out of order, starts a fresh parent cycle and reconciles a replacement. It uses small synthetic collections. The suite validates real curriculum shapes separately. It does not hand-play all 4,518 puzzles.
- Fixed a reproducible loss of unfinished time when leaving after 400 ms in Chromium. Kept this case as a regression test. Hard process termination, device storage eviction and concurrent editing from multiple tabs remain practical limitations. Firefox, Safari and a live deployment have not been tested.
- No real learner database, admin edits or committed puzzle packs were used for write testing. Only the feature branch is pushed. No merge or deployment.
