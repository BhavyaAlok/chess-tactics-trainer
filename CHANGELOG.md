# Changelog

Notable changes to Chess Tactics Player, newest first.

## 2026-12-05

### Test suite cleanup & optional Playwright smoke tests

- **Streamlined core suite (`tests/test_core.py`).** Replaced the 39-file,
  400-test coverage suite (`tests/unit/`, `tests/integration/`, `tests/e2e/`)
  with 11 core functional tests covering pages, feature-switch gating, pack
  loading, move validation, Elo/SRS basics, live gameplay (wrong move, hint,
  multi-move reply, reveal, Phase 0 example), export/reset/import, and the
  static build.
- **Optional Playwright browser smoke tests (`tests/browser/`).** Excluded by
  default in `pytest.ini` (`-m "not browser"`) and skipped if `playwright` is
  not installed; run manually with `pytest -m browser` to verify in real
  Chromium that boards render, pieces load, board clicks/moves are captured,
  and hints/Next work with zero console or page errors.
- **CI & context cleanup.** Removed `pytest-cov` from `requirements-dev.txt`
  and `--cov` from `.github/workflows/tests.yml` (CI now runs `python -m pytest -q`).
  Added `.aiexclude` so large data packs, raw/work datasets, `dist/`, and
  `tests/browser/` stay out of default AI context. Updated `README.md`.

### Reorganisation: features, Admin and play screen

- **Feature switches.** Added `app/features.py` and a root `features.toml`
  (override with `CTART_FEATURES=...`). A disabled feature disappears
  everywhere: pages and API return 404, its pack is not loaded, and it is left
  out of the sidebar, home page and static GitHub Pages build. Pre-alignment is
  the first one and ships **off by default**, so it can be pushed without being
  exposed. Enable it locally with `CTART_FEATURES=prealignment`.
- **Pre-alignment hides ratings and tags until a puzzle is tried.** The hub no
  longer lists rating ranges, set cards say "Timed set", and the board shows no
  rating, themes or mate-in hint beforehand. They appear after the puzzle is
  solved, missed or revealed, and stay visible on revisits. The same rule is
  applied to the API, the deck browser and the static (browser) backend.
  Puzzle payloads for packs that hide themes (Part 2/3, Phase 0 untagged, and
  Pre-alignment) also stop leaking `track` and `subtheme`.
- **Admin can replace Phase 0 puzzles.** The Admin browser now lists the Phase 0
  tagged check (50) and untagged test (100), and every chapter page at
  `/admin/phase0/<chapter>` has an **Exercises** section with board thumbnails
  and a *Review / replace* link for each of the 5 lesson exercises. They reuse
  the existing viewer, candidate search, swap, restore and custom-FEN tools; a
  replacement keeps its position in the lesson and gets freshly computed
  arrows and explanation. Lesson exercises are also checked for duplicates.
- **Play screen on phones.** The *Next* button now also appears on the
  "White/Black to move" bar above the board after a puzzle is solved or failed,
  so there is no scrolling down to find it. The bar is centred, larger and
  colour-coded (light for White, dark for Black); the lesson exercises use the
  same bar.

### Testing

- Added a **live-server end-to-end suite** (`tests/e2e/`). It starts the real
  app with `uvicorn` on a free port and throwaway state, then drives it over
  HTTP: every page renders inside the app shell, the play page has its board
  mount point, every referenced CSS/JS asset and ES-module import resolves,
  every deck lists loadable puzzles, a puzzle can be played to completion
  (wrong move, hint, opponent replies, solve) and shows up in Review/Stats, a
  Phase 0 lesson example can be completed, and export → reset → import
  round-trips. It needs no browser, Playwright or Node.
- Grew the suite from 58 to 400 tests (≈98 % line coverage of `app/`),
  organised as `tests/unit/`, `tests/integration/` and `tests/e2e/`: new unit
  tests for Elo, spaced repetition, the progress repository, import/export,
  admin state, the candidate pool, the pack store, deck rules, custom puzzles
  and the admin catalogue, plus HTTP-contract tests for error paths,
  validation, deck filters, cache headers and the Admin/Phase 0 admin APIs.
- New tests cover feature switches (defaults, file, env override, and a "feature
  off" run proving the pages, API, pack, nav, home card and static build are
  gone), Pre-alignment hiding and revealing ratings/tags, Admin replacement of
  Phase 0 packs and lesson exercises, and the play-screen turn bar and Next
  button wiring. `tests/conftest.py` switches Pre-alignment on for the suite.
- Shared fixtures in `tests/conftest.py` isolate the progress database and
  admin state per test, so tests can no longer touch `data/progress.db` or
  `data/admin.json`.
- Added a **Tests** GitHub Actions workflow (unit + integration with coverage,
  then end-to-end) and `pytest-cov` to `requirements-dev.txt`.

### Refactor (no behaviour change)

- Split the 500-line `app/main.py` into an app factory plus routers under
  `app/routes/` (`pages`, `puzzles`, `learner`, `phase0`, `admin`,
  `admin_phase0`).
- Replaced `app/db.py` with the `app/progress/` package: `connection`,
  pure `rating` and `srs` logic, `repository`, `dashboard` and `portability`.
- Grouped the rest by role: `app/domain/` (puzzle rules, pack rules, public
  puzzle view), `app/content/` (pack store, admin state, candidate pool) and
  `app/services/` (deck building, page view-models, completion recording and
  the Admin catalogue).
- Pack rules (titles, which packs hide themes or ratings, ordering, which are
  rated) now live in one module, `app/domain/packs.py`, instead of being
  repeated across routes, `db` and `game`.
- One `puzzle_or_404` dependency and one `rule_errors()` helper replace about
  ten copies of the same 404/400 handling; Admin Mode is gated by a router
  dependency instead of at include time.
- The asset cache-busting version is now a hash of the JS/CSS files rather
  than a hand-bumped string.
- `CTART_PROGRESS_DB` and `CTART_ADMIN_STATE` environment variables can point
  the app at other state files (used by the end-to-end tests).

### Fixes

- `python -m scripts.build_static` (used by the Pages workflow) built an empty
  Pre-alignment hub because it read a different pack store than the one it
  loaded. It now loads and uses the shared store.
- Excluded `opentelemetry-api` 1.46.0 in `requirements.txt`: that release breaks
  FastAPI request handling (`get_logger()` signature error), which failed every
  `TestClient` test in CI. 1.46.1 fixes it.
- Importing a malformed progress file (non-list tables, non-object rows,
  rows that violate the schema) now returns HTTP 400 and leaves existing
  progress untouched instead of failing with a server error.
- `/api/import` no longer runs blocking SQLite work on the event loop.

## 2026-12-04

### Pre-alignment

- Added a third rated entry point, **Pre-alignment**, alongside Thematic Learning
  and Thematic Practice.
- New hub at `/prealignment` lists 10 sets of 6 puzzles (`/play?pack=pre&set=N`).
- Ratings follow a normal distribution over the 800–3000 band (mean 1900,
  standard deviation 420); actual built ratings span roughly 950–2670 because
  the candidate pool caps at 2800.
- Every one of the 13 tracks and all 19 expanded subtags is represented, and the
  pack is unique by puzzle ID and normalised FEN against every other pack and
  lesson.
- Each puzzle has a 10:00 countdown (600 seconds). Expiry reveals the solution,
  marks the puzzle as missed, and shows Next; each set is up to one hour.
- Added `python -m scripts.build_prealignment`, which samples
  `data/candidates.db` and writes `data/packs/prealignment.json` and manifest
  metadata.
- Updated the static bundle with the Pre-alignment pack, hub page, home card,
  and localStorage hydration.

## 2026-12-02

### Overview

- Redesigned the interface around two clear entry points, **Thematic Learning**
  and **Thematic Practice**, with overall progress shown beneath the main buttons.
- Rebuilt Thematic Learning as a focused hub: browse the 13 chapters on their own
  page, or jump straight into tagged/untagged practice. The lesson page now shows
  only Theory and Exercises 1–5, with ratings and explanatory clutter removed.
- Added a **Retro Pastel** theme and made it the default; refreshed
  the dark, XP, and Classic 90s themes.
- Added selected-square highlighting and direct piece-to-piece switching when
  legal-move dots are visible, plus importmap/no-cache JS versioning.
- Tightened mobile navigation icon spacing/size and unified the `Theory` /
  `Exercises` lesson tab label styling.
- Added legal-move destination dots on the board when a piece is selected, so
  touch users can see available moves in both the trainer and the lessons.
- Enlarged mobile navigation icons and made section labels consistent across
  Stats, Review, Analysis, and Settings.
- Updated the README for the new structure.
