# Chess Tactics Player

[Open the trainer](https://bhavyaalok.github.io/chess-tactics-trainer/) · [Changelog](CHANGELOG.md) · [Training requirements](TRAINING_README.md) · [Visualize (Phase V)](VisualizeReadme.md)

Practice **4,518 positions** across lessons, thematic drills and mixed sets.
The trainer uses Lichess puzzles and saves progress on your device. There are
no accounts, telemetry or cloud sync.

| How to play | Progress storage | What you need |
| --- | --- | --- |
| GitHub Pages | IndexedDB in this browser and profile | A modern browser with site storage enabled |
| Local app | SQLite in `data/progress.db` | Python 3.11+ and the runtime dependencies below |

**Upgrading from v1?** Export progress from Settings before opening the new
version if possible. See [Progress and upgrades](#progress-and-upgrades) for
backup, migration and rollback details.

## Run locally

The local app works offline after installation and includes optional Admin
tools. The puzzle packs and front-end libraries are already in the repository.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run.py
```

On macOS or Linux, replace the activation line with `source .venv/bin/activate`.
Open [the local trainer](http://127.0.0.1:8000).

## Find your next puzzle

- **Your training path** shows lifetime coverage for Learning, Practice and
  Apply. **Continue training** lists the most recent unfinished run in each
  subphase and highlights the last one played.
- **Try the trainer** opens four short trial sets. Use it to learn the board
  controls without changing your progress.
- **Mistake Notebook** groups open puzzles by phase or motif. Choose a **to fix**
  link anywhere to work on that selection, or clear the filter to practice all
  open mistakes.
- **Progress** shows rating and training time in Overview. Use **By phase &
  sets** for run history, **By motif** to choose a drill, and **Accuracy &
  speed** to compare results across puzzle ratings.

## Three phases of training

The home page offers three main phases (`1.1–1.3`, `2.1`, and `3.1–3.3`):

| Phase / Section | Puzzles | Range | Structure & Visibility |
| --- | ---: | --- | --- |
| **1. Learning** *(1.1–1.3, unrated)* | 215 | ~800–1900 | `1.1` 13 chapters (65 examples), `1.2` 50 tagged drills, `1.3` 100 untagged drills |
| **2. Practice** *(2.1, rated)* | 1,000 | 1200–2446 | 13 category ladders, plus an interleaved "All Thematic Practice" curriculum |
| **3.1 Daily Mixed Sets** *(rated)* | 1,101 | 1200–2500 | 180 sets (random 5–7 puzzles/set), ascending per set, 13-track+subtag pool, themes hidden |
| **3.2 Mixed Ladder** *(rated)* | 1,101 | 1500–2400 | 3-puzzle Starter Set, then 122 sets of 9 in existing puzzle order, themes hidden |
| **3.3 Final Practice Test** *(rated)* | 1,101 | 1700–2700 | 3-puzzle Starter Set, then 122 sets of 9 in existing puzzle order, ratings & themes hidden during play |
| **V.0–V.1 Visualize** *(unrated, `visualize` flag)* | 374 | 1000–2100 | `V.0` 50 trial puzzles (10 motifs × 5, `0–3` plies, tags shown), `V.1` 324 elementary puzzles (9 bands × 4 shuffled sets × 9, `0–8` plies, **Show tag**), `V.2` TBD |
| Pre-alignment *(footer, off by default)* | 60 | 949–2671 | 10 timed sets of 6 (`pre`), ratings and tags hidden until tried |

All puzzles across Phases 1–3 and Pre-alignment are unique by Lichess puzzle ID
**and** by normalised start position; no position appears twice.

### Phase 1 · Learning (`1.1–1.3`, *unrated*)

The Learning hub (`/phase1`) offers three stages before rated practice:

| Stage | Count | Range | Details |
| --- | ---: | --- | --- |
| `1.1` Motif Chapters (`/phase1/chapters` → `/phase1/<track>`) | 65 examples | ~800–1900 | Scrollable basic theory, annotated step-through diagrams (`data/phase1/chapters/<track>/lesson.json`), and 5 playable examples per chapter |
| `1.2` Tagged Practice (`/play?pack=p1_tagged`) | 50 | 1000–1400 | 3–4 puzzles per chapter, ascending rating, motif tags shown |
| `1.3` Untagged Practice (`/play?pack=p1_mixed`) | 100 | 1000–1600 | Shuffled across all 13 chapters; motif tags hidden |

- **Authoring & Admin review (`/admin/phase1`):** Each chapter lives in its own
  `data/phase1/chapters/<track>/` folder (`lesson.json`, optional `notes.md`,
  and pasted screenshots). Use `/admin/phase1` to review diagrams side-by-side,
  edit FEN/moves/arrows (UCI or SAN validated via `python-chess`), and mark
  concepts `Approved`.

### Pre-alignment *(rated, timed, footer, off by default)*

Pre-alignment sits in the sidebar footer behind a feature switch (see
[Feature switches](#feature-switches)): `features.toml` ships with
`prealignment = false`, so the page, its API, its puzzle pack, its footer link
and its static-site pages are all absent by default. Enable it locally with
`CTART_FEATURES=prealignment python run.py`.

- **60 puzzles in 10 sets of 6.** Sets are shuffled, not laddered, so each one
  mixes easy and hard positions.
- **Ratings and tags stay hidden until you try a puzzle.** The hub shows no
  rating ranges, and the board shows no rating, themes or mate-in hint. Once a
  puzzle has been solved, missed or revealed, its rating and tags appear (and
  stay visible when you revisit it).
- **Ratings 800–3000.** Target ratings are drawn from a normal distribution
  (mean 1900, standard deviation 420) and matched to the closest available
  Lichess puzzle; the pool caps actual ratings at 2800, so the built pack spans
  roughly 950–2670.
- **Coverage.** Every one of the 13 Thematic Practice tracks appears, along with
  every expanded subtag: pins, skewers, x-ray attacks, discovered checks and
  attacks, deflection, attraction, removal of defence, clearance, interference,
  f7/f2 and h7/g7 sacrifices, kingside/queenside attacks, exposed king, drawing
  tricks, defensive moves, zugzwang, and quiet moves.
- **Timer.** Each puzzle has a 10:00 countdown (600 seconds); six puzzles make a
  one-hour set. When time runs out the solution is revealed, the puzzle is marked
  as failed in the Mistake Notebook, and the Next button appears.
- **Rated.** The pack key is `pre` (not `p0_*`), so first completions update your
  Elo with `K = 24` just like Phase 3.
- **Rebuilding:** `python -m scripts.build_prealignment` samples from
  `data/candidates.db`, excludes every existing pack and lesson puzzle, and
  writes `data/packs/prealignment.json` plus manifest entries.

### Phase 2 · Thematic Practice tracks (`2.1`, `/phase2`)

| Track | Count | Rating |
| --- | ---: | --- |
| Mate in 1 | 50 | 1200–2175 |
| Mate in 2 | 150 | 1200–2298 |
| Double attack / fork | 150 | 1200–2299 |
| Pin / Skewer / X-ray | 100 | 1200–2300 |
| Discovered attack / check | 50 | 1200–2299 |
| Deflection / Attraction / Removal of defence | 150 | 1200–2300 |
| Trapped piece | 25 | 1202–2295 |
| Zwischenzug | 25 | 1204–2300 |
| Clearance / Interference | 50 | 1501–2446 |
| Sacrifices (Fun) | 50 | 1200–2300 |
| Attacking the king | 100 | 1200–2300 |
| Defensive | 50 | 1200–2300 |
| Zugzwang / Quiet moves | 50 | 1200–2298 |

Every track is filled at the strict quality bar (popularity ≥ 70, plays ≥ 50,
rating deviation ≤ 100), so no count is padded with low-quality puzzles.
Ratings climb with a sharper back-weighted curve (`~20%` in 1200–1600, `~20%` in
1600–1900, `~30%` in 1900–2100, and `~30%` in 2100–2300 where supply allows;
**Clearance / Interference** targets `1500–2450` for extra challenge).

Two mapping notes:

- **Deflection / Attraction / Removal of defence** balances all three motifs
  (`50 / 50 / 50`) purely by rating distribution without extra sub-theme bias,
  and the trainer badge displays each puzzle's specific motif once.
- **Defensive** uses `defensiveMove` and `equality` puzzles that hold or save
  the position; draw endings are detected from the played line.

### Category priority analysis

The Analysis page (`/analysis`) counts each puzzle once,
using the first matching category in the table. A puzzle tagged with both
`mateIn1` and `attraction` counts toward Mate in 1. This explains why the
priority totals can differ from the assigned Practice quotas.

The 4,303 rated positions include all 1,000 Practice puzzles and all three
Apply packs. Learning adds 215 positions, bringing the curriculum to 4,518.
Optional Pre-alignment is separate. Progress and Notebook use a puzzle's
assigned track where available and fall back to this priority order.

| Priority | Category | Practice quota | Practice by priority | Phases 2–3 (4,303) | 100k Sample | 400k Pool (384,725) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | Mate in 1 | 50 | 52 | 173 | 14,771 | 39,229 |
| 2 | Mate in 2 | 150 | 158 | 375 | 13,123 | 44,966 |
| 3 | Double attack / fork | 150 | 158 | 590 | 12,202 | 49,863 |
| 4 | Pin / Skewer / X-ray | 100 | 102 | 416 | 7,143 | 30,031 |
| 5 | Discovered attack / check | 50 | 56 | 264 | 4,345 | 18,304 |
| 6 | Deflection / Attraction / Removal of defence | 150 | 160 | 396 | 4,516 | 19,490 |
| 7 | Trapped piece | 25 | 26 | 78 | 1,007 | 4,375 |
| 8 | Zwischenzug | 25 | 26 | 73 | 861 | 3,980 |
| 9 | Clearance / Interference | 50 | 42 | 115 | 911 | 3,779 |
| 10 | Sacrifices (Fun) | 50 | 70 | 181 | 2,204 | 9,345 |
| 11 | Attacking the king *(merged)* | 100 | 50 | 222 | 3,145 | 12,508 |
| 12 | Defensive | 50 | 53 | 385 | 4,939 | 20,959 |
| 13 | Zugzwang / Quiet moves | 50 | 47 | 236 | 3,075 | 12,197 |
| — | Other / uncategorised | 0 | 0 | 799 | 27,758 | 115,699 |
| | **Total** | **1,000** | **1,000** | **4,303** | **100,000** | **384,725** |

## How solving works

- The local server validates moves with `python-chess`. GitHub Pages uses
  `chess.js` in the browser. Your move lands immediately on the board while the opponent reply animates
  after a brief beat. The stored Lichess line is checked move by move, and any
  legal checkmate also counts as a solve.
- Use `http://127.0.0.1:8000` (rather than `localhost`) on Windows to avoid IPv6
  `::1` lookup delays on fresh connections.
- Wrong legal moves can be retried. A wrong move never ends the puzzle.
- **Turn & move review:** a large banner above the board with a white square /
  black triangle shows whose move it is; step arrows (`⏮ ◀ ▶ ⏭` or `←`/`→`)
  inspect earlier moves mid-puzzle (resuming on the latest ply) or after solving;
  **Browse set** (beside the heading), **← Prev**, and `#` jump let you open
  any specific puzzle in a chapter directly.
- **Board annotations:** right-click drag draws arrows (`Alt` blue, `Shift` red,
  `Shift+Alt` orange); right-click a square marks/unmarks a circle; **Clear arrows**
  (or `C` / `Esc`) clears annotations.
- **Legal-move hints:** selecting a piece shows dots on its legal destination
  squares (bevels on captures) in both the trainer and the lesson exercises —
  handy on touch screens where the selected piece is otherwise hard to spot.
- **Interface themes:** modular CSS (`app/static/css/base.css` + `themes/*.css`)
  supports **Retro Pastel** (default), **Windows XP**, **Dark**, **Light**, and
  **Classic 90s** from **Settings** (applied immediately without refresh).
- **Hint** draws the next move. **Solution** plays the remaining line. Either action, a wrong legal move or a timeout records a failure once for that visit. You can continue to play afterwards.
- **Admin notes** show cues before solving and takeaways afterwards.

### Training runs and free practice

A run ends when every puzzle has a result. A failure counts toward finishing
the run. Only a clean solve counts toward accuracy. For example, eight clean
solves and two failures finish a ten-puzzle run at 80%.

- **Resume** returns to the same puzzle with the clock carried over. The line
  starts from the initial position. Hidden tabs pause the clock. The trainer
  saves time every five seconds and when navigating.
- **Skip** leaves the puzzle open. **Next** wraps to unfinished puzzles.
  Replaying a scored puzzle leaves its first result and time fixed for that run.
- **Restart** requires confirmation and keeps lifetime results. After finishing
  a collection, choose free practice or another scored run.
- **Average time** uses clean solves only. A dash means there are no clean
  solves or the historical timing is unknown. Total training time includes
  failures and replays.
- **Mistakes** enter the notebook immediately. Two consecutive clean solves
  clear a mistake, even on the same day. A later failure reopens it.
  Choose **Practice random mistake** to shuffle the current selection.
- **Elo** changes only on the first lifetime result for a rated puzzle.
  Learning is unrated. Practice uses K = 2. Apply and Pre-alignment use K = 24.

Each drill, Practice track and Apply set has its own run. All Thematic Practice
is independent of the 13 individual tracks. In Apply, expand a range of 20
sets to pick one. Mixed Ladder and Final Practice Test also have overall
cycles. The first cycle begins automatically. The first completion of each
set counts, and unfinished sets show provisional progress. After the cycle
ends, select **Start overall cycle** to begin another. An independent set
already underway stays separate until restarted.

### Progress and upgrades

1. **Export before upgrading** if the old version is still available. The first
   v2 launch migrates known results, time, Elo and lesson progress. Scattered
   old visits cannot establish completed runs.
2. **Keep the old backup.** Older versions cannot read v2 databases. The local
   app creates a sibling `progress.db-v1-*.bak` before converting a standard
   v1 database. Reset leaves this backup in place.
3. **Use Settings to move progress.** Export a v2 JSON file from either version
   and import it into the other. Import replaces the destination's progress.
   Export regularly, especially before clearing site data or switching profiles.
   Settings shows a reminder 30 days after the last download request.

## Dev vs Prod (GitHub Pages)

The repository supports two modes from the same codebase:

- **Development (`dev` branch / local `python run.py`):** Full FastAPI app + SQLite (`data/progress.db`) + `/admin` and `/admin/phase1` curation tools. Install development dependencies with `pip install -r requirements-dev.txt`. Set `ENABLE_ADMIN=false` if you want to run FastAPI locally without exposing Admin routes.
- **Production (`main` branch / GitHub Pages static site):** Pushing to `main` triggers `.github/workflows/pages.yml`, which runs `python -m scripts.build_static --out dist --base-path ...` (using only lightweight `requirements.txt`, no `pyarrow` or test dependencies) and deploys `dist/` to GitHub Pages.
  - Excludes `/admin` and `/admin/phase1` completely.
  - Runs 100% statically with client-side `chess.js` move/hint/solution/analysis checking and IndexedDB progress storage. Preferences remain in localStorage. No account or cloud sync.

Build and inspect the static bundle locally anytime:

```bash
python -m scripts.build_static --out dist
```

## Feature switches

Whole areas of the app can be hidden without deleting them, so unfinished work
can be pushed without being exposed. A disabled feature is gone everywhere: its
pages and API return 404, its puzzle pack is not loaded, it is left out of the
sidebar and home page, and the GitHub Pages build does not include it.

Resolution order (later wins): built-in default, `features.toml` in the
repository root, then the `CTART_FEATURES` environment variable.

```bash
CTART_FEATURES=prealignment python run.py          # force on (PowerShell: $env:CTART_FEATURES="prealignment")
CTART_FEATURES=prealignment=off python run.py      # force off
```

| Feature | Default | Controls |
| --- | --- | --- |
| `prealignment` | off | `/prealignment`, `/play?pack=pre`, the `pre` puzzle pack, its nav link and home card, and its static pages |
| `visualize` | on (`feature/visualize`) | `/visualize`, `/visualize/play`, `pv_0` (50) & `pv_1` (324) packs, sidebar **Visualize** link, Home **Try visualization** button, and static pages (Prototype stays `dev` only) |

To add one, give it a default in `app/features.py`, gate its routes with
`Depends(require_feature(...))`, and check `features.<name>` in templates.

## Admin mode

Open **Admin** in the sidebar (or `/admin`). This is a local curation tool, not a
separate mode with its own progress: your training history is unchanged.

- **Browse** every puzzle across Phases 1–3 (`p2_1`, `p3_1`, `p3_2`, `p3_3`, `p1_tagged`,
  and `p1_mixed`) with pack, track, rating, text, and status filters
  (`pending`, `swapped`, `solved`, `unsolved`, `mistakes`).
- **Lesson exercises:** open `/admin/phase1/<chapter>` to see the 5 exercises of
  a Thematic Learning chapter as board thumbnails. **Review / replace** opens the
  same viewer, swap finder and custom-FEN form used for packs, and the
  replacement keeps the exercise's position in the lesson (arrows and the
  explanation are rebuilt for the new position).
- **Viewer** replays the full line with board controls, the move list, source
  game, FEN, and external analysis links.
- **Swap** finds replacement candidates around the same rating, optionally
  filtered by themes and a minimum solver-move count (useful when a line ends
  too quickly). The replacement inherits the original slot, track, ladder or
  deck position, so the curriculum order does not change.
- **Pending** marks a puzzle to revisit later. The pending list is one filter
  click away.
- **Custom FEN** replaces a slot with any legal position plus a solution line.
  The line alternates solver and opponent moves and must end on a solver move.
- **Notes** lets you write before-solve cues and after-solve takeaways that appear on the normal training screen.
- **Restore** puts the original puzzle back at any time.

Edits are stored in `data/admin.json`, not in the committed pack JSON. The packs
stay canonical and reproducible, and every swap can be reverted. The Admin home
page shows a recent audit trail and a **Publish edits to packs** button (or run
`python -m scripts.bake_admin`) to bake `data/admin.json` swaps, custom FENs,
and notes directly into `data/packs/*.json` before committing and pushing to
`main`.

The replacement pool is a separate 400k-row sample of the Lichess database. It is
never merged into the packs; it only supplies candidates when you ask for a swap.
Build it once:

```bash
python -m scripts.build_candidates --rows 400000
```

This writes `data/candidates.db` (~174 MB, 384,725 puzzles after validation) and
`data/candidates.meta.json`. Admin Mode works without it for browsing, pending
flags, and custom FENs; only the suggestion list needs the pool.

### Analysis links

The trainer and viewer have an **Analyze** menu with:

- Lichess board at the current position,
- Lichess board including the moves already played,
- Chess.com board,
- Copy FEN.

The app makes no network request. A link opens in a new tab only when you click
it, and only moves already on the board are included — never the hidden
continuation.

## Data build

The committed packs in `data/packs/` are enough to run the app. Rebuilding is
only needed if you want a different sample.

The source is the public Lichess puzzle database, licensed **CC0**:

- Upstream: <https://database.lichess.org/#puzzles>
- Mirror used by the build: <https://huggingface.co/datasets/Lichess/chess-puzzles>
  (Parquet shards, monthly release of 2026-10-07; the primary host was
  throttled to ~30 KB/s during the build)

The build takes **one strict uniform random sample of 100,000 puzzles**, seed
`20261130`, with reservoir sampling over the full 6,157,341-row data set. The
sample is audited before selection: 89,607 puzzles were valid, 89,579 remained
after cross-source ID/FEN de-duplication.

```bash
# one-time: download the three mirror shards into data/raw/hf/
python -m scripts.download_hf

# one-time: draw and record the fixed 100k sample
python -m scripts.sample_hf

# inspect what the sample can support before choosing puzzles
python -m scripts.audit

# rebuild all three packs + manifest (or pass --part1-only to preserve Parts 2 & 3)
python -m scripts.build_packs

# structural check of the finished packs
python -m scripts.validate_packs
```

The Admin replacement pool is a second, larger uniform sample (470,588 raw rows,
target 400,000). It excludes the committed packs by ID and normalised FEN, then
applies the same legality and relaxed-quality checks:

```bash
python -m scripts.build_candidates --rows 400000
```

The result is `data/candidates.db`: 384,725 puzzles, ratings 800–2800, 73 themes,
seed `20261141`. The build is deterministic for a given seed and source shards.

The sample is reproducible and its SHA-256 is recorded in the manifest:

```
2b86b55441adbd6a104207734fc648004fd340cec8eeaa2dacd8ca3c6aeb3f35
```

Selection is deterministic (`BUILD_SEED = 20261130`). Allocation order is
Part 1, then Part 3 top-down (to protect the 2400+ band), then Part 2. If a
quota cannot be met at the requested ratings, the rating band is relaxed while
the count is preserved — but for this sample every Part 1 track filled at the
strict bar.

### Parser detail

Lichess `Moves` is a full line whose first entry is the opponent’s setup move.
The solver moves are therefore `moves[1::2]`, not the whole list. The build
replays the entire line to validate legality and stores both the full line and
the solver-only moves.

## Tests

Run these commands in the activated environment. The default suite excludes browser tests.

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q

# Optional end-to-end tests for both runtimes
python -m pip install -r requirements-browser.txt
python -m playwright install chromium --only-shell
python -m pytest -q -m browser

# All tests together
python -m pytest -q -m "browser or not browser"
```

| Path | What it covers |
|---|---|
| `tests/test_core.py` | Core functionality : pages & legacy redirects, feature switch gating, pack & Phase 3 set loading, chess validation (special moves, alt checkmates, analysis links), Elo and two-solve recovery, SQLite pack migration, live gameplay flows (wrong move, hint, multi-move, reveal, Phase 1 example), export/reset/import, Admin curation/filters, and static bundle build. |
| `tests/browser/` | Playwright Chromium end-to-end tests (excluded by default in `pytest.ini`): board renders, pieces load, moves capture on the board, hints, Phase 1 boards, runs, replays, trial, rollback and cross-mode import. |

Every fixture that boots the app points the progress database and admin state at temporary files (see `tests/conftest.py`), so tests never modify `data/progress.db` or `data/admin.json`. CI runs `python -m pytest -q` (`.github/workflows/tests.yml`).

## Project layout

```
app/                 FastAPI app, templates, static assets
  main.py            app factory, lifespan, router wiring
  deps.py            shared dependencies: admin gate, feature gate, puzzle_or_404, rule_errors
  features.py        feature switches (features.toml + CTART_FEATURES)
  templating.py      shared Jinja2 templates & content-hashed asset version
  routes/            HTTP layer, one router per area
    pages.py           home, Pre-alignment hub, Phase 2, Phase 3 (3.1–3.3), play, review, stats, analysis, settings
    puzzles.py         /api deck, puzzle, attempt, finish, hint, solution, analysis
    learner.py         /api training snapshot, collections, export, import, reset
    phase1.py          Phase 1 (1.1–1.3) hub, lessons, example API
    admin.py           Admin puzzle browser, swaps, pending, custom FENs, notes
    admin_phase1.py    Admin Phase 1 theory & diagram review/editor
  services/          application logic shared by routes
    deck.py            deck building, filters, titles
    views.py           page view-models (home cards, Pre-alignment, Phase 2 & Phase 3 sets)
    completion.py      recording solves, skips and reveals
    admin_catalog.py   Admin listing/paging, solution steps, candidate search
    custom_puzzles.py  validation of hand-written FEN puzzles
  domain/            pure rules, no I/O
    game.py            move/hint/solution validation, analysis links
    packs.py           pack ids, titles, visibility, legacy migration, and ordering rules
    public.py          the learner-safe view of a puzzle
  progress/          learner progress (SQLite)
    connection.py      schema, connection, transactions, legacy pack migration
    rating.py          Elo maths
    repository.py      reads/writes: puzzle results, collections, notebook and rating
    dashboard.py       aggregated stats and Phase 1 summary
    portability.py     export / import / reset
  content/           data loaded from disk
    store.py           pack loading, Phase 1 chapters, deck/set ordering, swaps
    admin_state.py     persistent swaps, pending flags, custom FENs, audit
    candidates.py      read-only queries against the replacement pool
  static/css/training.css  responsive training and dashboard layouts
  static/js/
    backend.js       dual FastAPI / static-browser API + Elo adapter
    database.js      IndexedDB transactions and migration
    runs.js          shared collection scoring, history and pack aggregation
    training.js      play controller for checkpoints and run choices
    dashboard.js     home, trial, notebook, stats and collection cards
    board_utils.js   shared cm-chessboard creation, arrows/markers, stepping
    play.js          trainer board controller (incl. legal-move hints)
    phase1_lesson.js Phase 1.1 scrollable diagram + example boards
    static_hydrate.js updates sidebar rating, chapter and Pre-alignment progress
    admin.js         Admin puzzle viewer & swap controls
    admin_phase1.js  Admin Phase 1 diagram editor
tactics/             dataset pipeline & chess helpers
  analysis.py        category priority analysis
  bake_admin.py      bake Admin swaps/custom FENs/notes into committed pack JSONs
  build.py           Part 1–3 assembly and curriculum merge
  candidate_build.py Admin replacement-pool writer
  chess_utils.py     shared UCI/SAN parser and tactical arrow generator
  config.py          paths, tracks, curve, and bounds
  lichess.py         CSV/Parquet row parser, tactic helpers
  models.py          puzzle and selection dataclasses
  packs.py           pack JSON/manifest writers
  phase0.py          Phase 1 65/50/100 sampler from candidates.db
  phase3.py          Phase 3.1 (400k 13-tag daily sets) & 3.2/3.3 set arrangement
  prealignment.py    Pre-alignment 10×6 rated set sampler
  sampling.py        quota selection with fallbacks
scripts/             download_hf, sample_hf, audit, build_packs, build_phase0, build_phase3, build_prealignment, bake_admin, validate_packs, build_candidates, build_static
data/packs/          committed puzzle packs (Phase 1.1–1.3, 2.1, 3.1–3.3, Pre-alignment) + manifest
data/phase1/chapters/ per-chapter Phase 1.1 theory (`lesson.json`), `notes.md`, screenshots
data/progress.db     created on first run (gitignored)
data/candidates.db   optional Admin replacement pool (gitignored)
data/admin.json      local Admin swaps/pending/custom FENs (gitignored)
features.toml        feature switches (Pre-alignment is off by default)
tests/               core functional suite (`test_core.py`) + optional `browser/` Playwright smoke tests + `conftest.py`
```

Vendored front-end dependencies (no build step, no CDN):

- [cm-chessboard](https://github.com/shaack/cm-chessboard) 8.15.8 — MIT
- [chess.js](https://github.com/jhlywa/chess.js) 1.4.0 — BSD-2-Clause

## Notes

- Local play uses `127.0.0.1` and makes no external requests.
  Analysis links only leave the machine when you click them. You can verify by
  disconnecting the network after launch and using the trainer normally.
- The progress database lives at `data/progress.db`. Export/import JSON is on
  the Settings page; erasing progress requires typing `RESET`. Set
  `CTART_PROGRESS_DB` / `CTART_ADMIN_STATE` to use other state files (the
  end-to-end tests do this).
- Python 3.11+ is supported. On Python 3.14 the standard-library
  `compression.zstd` module is used; older versions need the `zstandard`
  package from `requirements-dev.txt` for the dataset build scripts.
- `requirements.txt` covers FastAPI, Uvicorn, Jinja2, python-chess and an
  OpenTelemetry compatibility constraint for local use and static builds.
  `requirements-dev.txt` adds pytest, HTTPX and data preparation tools.
  `requirements-browser.txt` adds Playwright for the optional Chromium suite.
