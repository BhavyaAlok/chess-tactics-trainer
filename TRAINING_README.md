# Training requirements and progress format

This document describes the training model shared by the local FastAPI app and
the static GitHub Pages site. See the [README](README.md) for installation,
[change history](CHANGELOG.md) for the release notes and [tests](README.md#tests)
for verification commands.

## What counts as progress

| Measure | Rule |
| --- | --- |
| Coverage | Count distinct attempted IDs still in the curriculum. Include completed lesson examples in Learning coverage. |
| Clean solve | Finish without a wrong legal move, hint, solution or timeout on that visit. |
| Run completion | Record one result for every puzzle ID in the collection. A failure counts, a skip does not. |
| Solve percentage | Divide clean solves by scored puzzles. Exclude pending visits and replays. |
| Average time per correct response | Divide total clean solve time by clean solves. Combine times and counts across sets before dividing. Show a dash when timing is unknown or there are no clean solves. |
| Lifetime training time | Include active time on unfinished puzzles, failures, replays and notebook practice. Exclude trials and time in hidden tabs. |
| Elo | Only the first lifetime result on a rated puzzle changes Elo. Learning and Phase V (Visualize) are unrated. Practice uses K = 2 and rated mixed sets and Pre-alignment use K = 24. |
| Notebook recovery | A failure opens or reopens a mistake. Two consecutive independent clean solves clear it, even on the same day. Phase V (Visualize) failures are kept in history, while replaying them inside the Mistake Notebook is TBD (excluded from normal-board drills). |

For example, eight clean solves and two failures complete a ten-puzzle run at
80%. If the eight clean solves took 96 seconds, the average is 12 seconds.
Retrying either failure can help notebook recovery while the run stays at 80%.

## Collections, resume and replay

- Track 1.2 and 1.3 independently. Each of the 13 Practice tracks has its own
  run, separate from All Thematic Practice. Each Apply set and optional
  Pre-alignment set is also independent. Phase 1.1 tracks lesson examples.
- Allow one active run per collection. Navigate in any order. Next wraps to
  gaps and Skip leaves an unscored puzzle open. Restart requires confirmation
  and preserves lifetime results. A finished collection offers free practice
  or another run.
- Checkpoint active time every five seconds and on navigation. Resume at the
  saved puzzle with accumulated time and the initial board position.
  A scored ID is free practice for the rest of that run.
- Keep the first three and latest four completed summaries, lifetime count,
  best accuracy and best time per correct response. Reconcile changed IDs when
  reopening active collections. Preserve archived summaries, retired results
  and earned Elo. Exclude retired IDs from live coverage and practice.

## Navigation and reporting

| Screen | Expected behavior |
| --- | --- |
| Home | Show the three phase cards first. Link to Notebook with the open count and Progress with Elo. Below the cards, show the newest unfinished run per subphase, most recent first. Highlight Last played and hide Continue training when empty. Keep the four trial sets in a disclosure with a separate reset. |
| Learning | Show chapters and examples, tagged practice and untagged practice. For drills show active run progress or lifetime coverage when idle. |
| Practice | Show All Thematic and 13 aligned track rows. A track that has only been played through All Thematic still offers Start. Show Resume on active runs and Rerun after completion. |
| Apply | Keep the three named sections. Group sets in ranges of 20 with a shorter final range. Preserve Starter Set for set 1 in 3.2 and 3.3. Show completed sets, partial progress and the next action. |
| Mistake Notebook | Group by phase or motif without raw IDs. Each **to fix** link preserves its scope. Allow clearing the filter, drilling a group or shuffling all open mistakes in the selection. |
| Progress | Keep the route `/stats`. Overview shows coverage, Elo, clean rate, time, mistakes and repeat gains. By phase & sets exposes histories. By motif sorts by weakness, misses, time or gains. Accuracy & speed compares rating bands and first versus latest outcomes. |

Use the assigned track for motif reporting. If absent, classify the puzzle's
themes using the [category priority order](README.md#category-priority-analysis).
Apply the same rule to review decks. Only compare first and latest accuracy
for puzzles with known first outcomes.

The local `/api/training` endpoint returns a read-only snapshot with metadata
for attempted puzzles. Pages combines an IndexedDB snapshot with the generated
`data/training.json` catalog. Both use the same aggregation and view code.
The catalog is generated from puzzle content and contains no learner records.

## Storage contract and resume guide

Both runtimes use the same run engine in `app/static/js/runs.js`. The board controller in `training.js` proposes a change, sends it with the puzzle action, and adopts the new revision only on commit. A correct intermediate move commits nothing. The first legal mistake or hint records a failure before the next move. Additional mistakes and the eventual finish on the same visit cannot score twice.

- `puzzle_state` uses puzzle ID as key. Each attempted ID has a pack, track, status, first result, first and latest milliseconds, failure count, recovery count, last played and last solved timestamps. Solved means the latest visit was clean. A solved puzzle with recovery 1 is still in the notebook.
- `collections` stores one revisioned document for each track, drill, set, aggregate, trial or notebook timer. Co-locating the active run, bounded summaries, bests and lifetime time makes each collection update atomic. Keys include `p2_1:mate_in_2`, `p2_1:all`, `p3_2:1`, `p3_2`, `trial:1` and `notebook`. Active results retain the first outcome and duration per ID. Pending times retain unfinished visits. The archive discards the maps.
- `rating_history`, `meta` and `phase0_learn_progress` preserve Elo, legacy time and lesson completions. Run retention never prunes personal bests. Adding or replacing puzzles can grow lifetime state.
- Local SQLite commits a validated move, its outcome, Elo and projected run changes in a transaction. Browser play uses IndexedDB with per-record writes on Pages. A revision mismatch asks the user to reload. Preferences stay in localStorage. On page exit, the static app also writes one short-lived timer delta under `ctp.exit:<basePath>`. The next load applies it only if the IndexedDB revision has not advanced, then removes it. It cannot score a puzzle. No sitting log, attempt log, scheduled review or new service.
- v2 JSON contains the same five tables in either runtime. Legacy attempts are folded in chronological ID order. Where old data cannot establish the first result, it stays unknown. Legacy sessions are discarded because they cannot establish runs. Save a v1 export before upgrading an older installation. Older code cannot read the upgraded database. Before conversion the standard v1 SQLite schema generates a separate `progress.db-v1-*.bak` copy, including committed WAL data. Keep the copy private. Progress reset does not erase it. The browser removes ctp.progress.v1 only after successful conversion. Settings backups remain the way to move between profiles or devices.
- During development use `.venv\Scripts\python -m pytest -q` and `.venv\Scripts\python -m pytest -q -m browser`. Browser tests require Playwright and Chromium. The suite uses temporary SQLite and admin files, disposable browser contexts and a static site with a /tactics base path. Avoid running the live app on a real profile just to test migration.

## Cycles, trial sets and timing limits

- Existing v2 summaries with mixed outcomes cannot reveal how long just the correct solves took. Keep their solve percentages, show no speed where unknown, and store `correct_ms` on new summaries. A zero-failure historical run has usable time. No new version or history table is needed.
- Resume restores the puzzle and elapsed time, starting the move sequence over. It does not save a partial board, arrows or orientation. A hint has already counted as a failure, so reopening that ID in the same run is free practice.
- Phase 3.2 and 3.3 start their first overall runs automatically. The pack dashboard combines frozen first set summaries with partial activity from eligible unfinished sets. A replay of a counted set contributes nothing further. After a full cycle, sets remain independent until the learner chooses **Start overall cycle**. A set run started independently stays independent across that boundary. Restart that set or start another set run to count it. Completed summaries survive replacements. Active IDs reconcile on reopening the collection.
- A forced browser exit can lose the interval since the last checkpoint. Browser data stays on the same device, profile and site. Clearing site data removes progress. Export regularly. Keep one active training tab for a given collection.
- Trial draws nine random IDs without replacement for each set. The four sources are 1.2 below 1200, 2.1 at 1200–1599, 3.1 at 1600–1999 and 3.2 at 2000+. IDs persist through replays and backups. Trial reset clears them. Earlier fixed draws already in progress stay playable until reset. No new phase or duplicated puzzle content.
- Settings shows a reminder after 30 days since this browser last requested a JSON download. A browser cannot verify where a user saved that file. Import and reset clear the reminder timestamp.

## Verification

The 2026-12-25 release (including Phase V Visualize on `feature/visualize`)
passed 67 tests, including 30 core tests and 37 Chromium tests. The browser suite exercises SQLite and a static site mounted
under `/tactics`, with disposable progress, Admin state and browser profiles.
It covers migration, cross-mode imports, failed import rollback, stale writes,
resume and restart, recovery, trial isolation, filtered review, grouped sets,
dashboard navigation and theme layouts.

A separate layout check used 185 collections at 320, 390, 1024 and 1280 pixels.
Full-profile performance benchmarking remains deferred. The suite does not
play through all 4,518 positions or verify Firefox and Safari.
