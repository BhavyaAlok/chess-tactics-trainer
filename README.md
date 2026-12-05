# Chess Tactics Player

A local, fully offline chess tactics trainer built from Lichess puzzle data. It
runs entirely on your machine: a FastAPI server, a SQLite progress file, and
static JSON puzzle packs. No accounts, no telemetry, and no network calls at
runtime.

```
python -m venv .venv
.venv\Scripts\activate            # Windows (bash: source .venv/bin/activate)
pip install -r requirements.txt
python run.py                     # http://127.0.0.1:8000
```

Choose **Thematic Learning**, **Pre-alignment**, or **Thematic Practice** from the
home page. Progress is saved immediately; you can stop at any puzzle and resume
later. An optional **Admin** page lets you browse every puzzle, swap in
similar-rated replacements, flag positions as pending, and open the current
position on Lichess or Chess.com.

## Three ways to train

The home page offers three entry points built from the same puzzle data:

| Section | Puzzles | Range | Order |
| --- | ---: | --- | --- |
| Thematic Learning *(unrated)* | 215 | ~800–1900 | 13 chapters with 65 worked examples, then 50 tagged + 100 untagged drills |
| Pre-alignment *(rated, off by default)* | 60 | 949–2671 | 10 timed sets of 6, normal-distribution ratings across 800–3000; ratings and tags hidden until tried |
| Thematic Practice *(rated)* | 1,000 | 1200–2446 | 13 category ladders (row-wise), plus an interleaved "All Practice" curriculum |
| Part 2 *(hidden in UI)* | 1,101 | 1500–2400 | Mixed, strictly ascending rating, motifs hidden |
| Part 3 *(hidden in UI)* | 1,101 | 1700–2700 | Seeded shuffle, ratings and motifs hidden until solved |

All 3,202 puzzles across Parts 1–3, the 215 learning puzzles, and the 60
Pre-alignment puzzles are unique by Lichess puzzle ID **and** by normalised
start position; no position appears twice. (Parts 2 and 3 remain in the packs
and backend routes, hidden from the main UI while focusing on Thematic Learning,
Pre-alignment, and Thematic Practice.)

### Thematic Learning *(unrated)*

Thematic Learning sits ahead of Thematic Practice as an **unrated** primer. The
hub (`/phase0`) offers three paths: browse the 13 chapters, or jump straight into
tagged or untagged practice.

| Stage | Count | Range | Details |
| --- | ---: | --- | --- |
| 13 Motif Chapters (`/phase0/chapters` → `/phase0/<track>`) | 65 examples | ~800–1900 | Scrollable basic theory, annotated step-through diagrams (`data/phase0/chapters/<track>/lesson.json`), and 5 playable examples per chapter |
| Tagged Practice (`/play?pack=p0_tagged`) | 50 | 1000–1400 | 3–4 puzzles per chapter, ascending rating, motif tags shown |
| Untagged Practice (`/play?pack=p0_mixed`) | 100 | 1000–1600 | Shuffled across all 13 chapters; motif tags hidden |

- **Authoring & Admin review (`/admin/phase0`):** Each chapter lives in its own
  `data/phase0/chapters/<track>/` folder (`lesson.json`, optional `notes.md`,
  and pasted screenshots). Use `/admin/phase0` to review diagrams side-by-side,
  edit FEN/moves/arrows (UCI or SAN validated via `python-chess`), and mark
  concepts `Approved`.
- **Rebuilding Phase 0 puzzle packs:** `python -m scripts.build_phase0` samples
  from `data/candidates.db` while excluding all Parts 1–3 puzzles.

### Pre-alignment *(rated, timed, off by default)*

Pre-alignment is a quick placement test between learning the motifs and
committing to the full Thematic Practice curriculum. Open `/prealignment` to see
ten sets; each set has six puzzles and links to `/play?pack=pre&set=N`.

**It is hidden unless switched on** (see [Feature switches](#feature-switches)):
`features.toml` ships with `prealignment = false`, so the page, its API, its
puzzle pack, its sidebar link, its home card and its static-site pages are all
absent. Enable it locally with `CTART_FEATURES=prealignment python run.py`.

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
  as missed for review, and the Next button appears.
- **Rated.** The pack key is `pre` (not `p0_*`), so first completions update your
  Elo with `K = 24` just like Parts 2–3.
- **Rebuilding:** `python -m scripts.build_prealignment` samples from
  `data/candidates.db`, excludes every existing pack and lesson puzzle, and
  writes `data/packs/prealignment.json` plus manifest entries.

### Thematic Practice tracks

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

Every puzzle is counted **once** by priority order (`#1`–`#13` above, with
**Attacking the king** merged into one category). When a puzzle carries multiple
tags (for example `mateIn1` + `attraction`), it increments the higher-priority
category (`Mate in 1`), keeping the total exact (`1,000` in Part 1, `3,202` across
all packs, `100,000` in the sample). The same breakdown is also available as an
HTML page at `/analysis` (linked from **Thematic Practice** and **Stats**).

| Priority | Category | Part 1 Quota | Part 1 (Priority) | All Packs (3,202) | 100k Sample | 400k Pool (384,725) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | Mate in 1 | 50 | 52 | 119 | 14,771 | 39,229 |
| 2 | Mate in 2 | 150 | 158 | 247 | 13,123 | 44,966 |
| 3 | Double attack / fork | 150 | 158 | 391 | 12,202 | 49,863 |
| 4 | Pin / Skewer / X-ray | 100 | 102 | 264 | 7,143 | 30,031 |
| 5 | Discovered attack / check | 50 | 56 | 181 | 4,345 | 18,304 |
| 6 | Deflection / Attraction / Removal of defence | 150 | 160 | 304 | 4,516 | 19,490 |
| 7 | Trapped piece | 25 | 26 | 52 | 1,007 | 4,375 |
| 8 | Zwischenzug | 25 | 26 | 47 | 861 | 3,980 |
| 9 | Clearance / Interference | 50 | 42 | 84 | 911 | 3,779 |
| 10 | Sacrifices (Fun) | 50 | 70 | 136 | 2,204 | 9,345 |
| 11 | Attacking the king *(merged)* | 100 | 50 | 163 | 3,145 | 12,508 |
| 12 | Defensive | 50 | 53 | 255 | 4,939 | 20,959 |
| 13 | Zugzwang / Quiet moves | 50 | 47 | 160 | 3,075 | 12,197 |
| — | Other / uncategorised | 0 | 0 | 799 | 27,758 | 115,699 |
| | **Total** | **1,000** | **1,000** | **3,202** | **100,000** | **384,725** |

## How solving works

- Moves are validated on the server with `python-chess` (~0.3 ms per check);
  your move lands immediately on the board while the opponent reply animates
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
  supports **Windows XP** (default), **Dark**, **Light**, **Retro Pastel**, and
  **Classic 90s** from **Settings** (applied immediately without refresh).
- **Hint** draws the next move as an arrow; **Solution** plays the rest of the
  line. Using a hint, making a wrong move, or revealing the solution marks the
  puzzle as missed (not solved), queues it for review, and lowers your rating on
  the first attempt.
- **Admin notes:** optional before-solve cues and after-solve takeaways set in Admin
  appear on the training screen.
- The timer records time on the current puzzle and the session. Pre-alignment
  sets run a 10:00 countdown per puzzle instead. The first *completion* is scored
  — a replay never changes the rating.

### Progress model

- Per-puzzle state: attempts, solved, revealed, wrong moves, hints, best/total
  time, first solved date, last seen date, and a Leitner box.
- Solved cleanly (no wrong moves or hints): box + 1, due in 1, 3, 7, 14, 30, or
  60 days (boxes 1–6).
- Missed (wrong move or hint) or revealed: marked as a mistake (not solved),
  box 1, and due immediately until solved cleanly.
- Rating: an Elo estimate starting at 1500 (`K = 2` for tagged Part 1 puzzles,
  `K = 24` for Parts 2–3 and Pre-alignment), updated only on the first ever
  completion of a puzzle (a clean solve scores 1; a wrong move, hint, or reveal
  scores 0).

Review modes are available from **Review**:

- `mode=mistakes` — every puzzle with an unresolved wrong attempt or reveal.
- `mode=due` — everything the Leitner schedule says is due, including solved
  puzzles coming back for reinforcement.
- `mode=solved` — every solved puzzle, so non-admin users can browse and replay
  any solved position.

Deck filters: `all`, `new`, `unsolved`, `wrong`, `revealed`, `solved`, and
`due` (the dropdown on the play page switches between them).

## Dev vs Prod (GitHub Pages)

The repository supports two modes from the same codebase:

- **Development (`dev` branch / local `python run.py`):** Full FastAPI app + SQLite (`data/progress.db`) + `/admin` and `/admin/phase0` curation tools. Install everything with `pip install -r requirements-dev.txt`. Set `ENABLE_ADMIN=false` if you want to run FastAPI locally without exposing Admin routes.
- **Production (`main` branch / GitHub Pages static site):** Pushing to `main` triggers `.github/workflows/pages.yml`, which runs `python -m scripts.build_static --out dist --base-path ...` (using only lightweight `requirements.txt`, no `pyarrow` or test dependencies) and deploys `dist/` to GitHub Pages.
  - Excludes `/admin` and `/admin/phase0` completely.
  - Runs 100% statically with client-side `chess.js` move/hint/solution/analysis checking and `localStorage` persistence (`ctp.progress.v1`, using the same JSON schema so Settings Export/Import works cleanly across SQLite and GitHub Pages).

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

To add one, give it a default in `app/features.py`, gate its routes with
`Depends(require_feature(...))`, and check `features.<name>` in templates.

## Admin mode

Open **Admin** in the sidebar (or `/admin`). This is a local curation tool, not a
separate mode with its own progress: your training history is unchanged.

- **Browse** every puzzle in Parts 1–3 and the Phase 0 tagged check (50) and
  untagged test (100) with pack, track, rating, text, and status filters
  (`pending`, `swapped`, `solved`, `unsolved`, `mistakes`).
- **Lesson exercises:** open `/admin/phase0/<chapter>` to see the 5 exercises of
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
page shows a recent audit trail.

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

Install dev dependencies (`pip install -r requirements-dev.txt`), then run:

```bash
.venv\Scripts\python -m pytest -q                      # everything (~40 s)
.venv\Scripts\python -m pytest -q -m "not e2e"         # unit + integration only
.venv\Scripts\python -m pytest -q -m e2e               # live-server end-to-end only
.venv\Scripts\python -m pytest --cov=app --cov-report=term-missing   # with coverage
```

The suite is split by how much of the system each test exercises:

| Folder | What it covers |
|---|---|
| `tests/unit/` | Pure logic and single modules: move validation, hints and solutions, pack rules, Elo, spaced repetition, the progress repository (real temp SQLite), import/export, admin state, the candidate pool, the pack store and swaps, deck filters, custom FEN puzzles, the admin catalogue, template helpers, and the dataset pipeline. |
| `tests/integration/` | The FastAPI app through `TestClient`: API contract (404/400/422 paths, validation, deck filters, cache headers), solve/reveal/rating flow, Part 1 chapter wiring, Phase 0 flows, Admin swaps/notes/pending/custom FENs, Phase 0 admin editing, `ENABLE_ADMIN` gating, and the static GitHub Pages bundle. |
| `tests/e2e/` | A real `uvicorn` server on a free port with throwaway state, driven over HTTP: every page renders with its board mount point, every referenced asset and ES-module import resolves, every deck loads, a puzzle is played to completion and appears in Review/Stats, a Phase 0 lesson is completed, and export → reset → import round-trips. |

The end-to-end tests do not run a browser, so they cannot prove that pixels
render or that dragging works; they verify everything the browser needs in
order to do so. No Playwright or Node is required.

Every fixture that boots the app points the progress database and admin state
at temporary files (see `tests/conftest.py`), so tests never modify
`data/progress.db` or `data/admin.json`. Admin tests use an in-memory
replacement candidate, so they do not require the 174 MB pool. CI runs the same
commands (`.github/workflows/tests.yml`).

## Project layout

```
app/                 FastAPI app, templates, static assets
  main.py            app factory, lifespan, router wiring
  deps.py            shared dependencies: admin gate, feature gate, puzzle_or_404, rule_errors
  features.py        feature switches (features.toml + CTART_FEATURES)
  templating.py      shared Jinja2 templates & content-hashed asset version
  routes/            HTTP layer, one router per area
    pages.py           home, Pre-alignment hub, Part 1, play, review, stats, analysis, settings
    puzzles.py         /api deck, puzzle, attempt, finish, hint, solution, analysis
    learner.py         /api session, export, import, reset
    phase0.py          Thematic Learning hub, lessons, example API
    admin.py           Admin puzzle browser, swaps, pending, custom FENs, notes
    admin_phase0.py    Admin Phase 0 theory & diagram review/editor
  services/          application logic shared by routes
    deck.py            deck building, filters, titles
    views.py           page view-models (home cards, Pre-alignment hub, Part 1 overview, review rows)
    completion.py      recording solves, skips and reveals
    admin_catalog.py   Admin listing/paging, solution steps, candidate search
    custom_puzzles.py  validation of hand-written FEN puzzles
  domain/            pure rules, no I/O
    game.py            move/hint/solution validation, analysis links
    packs.py           pack ids, titles, visibility and ordering rules
    public.py          the learner-safe view of a puzzle
  progress/          learner progress (SQLite)
    connection.py      schema, connection, transactions
    rating.py          Elo maths
    srs.py             Leitner boxes and the per-puzzle state transition
    repository.py      reads/writes: states, attempts, sessions, review queues
    dashboard.py       aggregated stats and Phase 0 summary
    portability.py     export / import / reset
  content/           data loaded from disk
    store.py           pack loading, Phase 0 chapters, deck ordering, swaps
    admin_state.py     persistent swaps, pending flags, custom FENs, audit
    candidates.py      read-only queries against the replacement pool
  static/js/
    backend.js       dual FastAPI / static-browser API + Elo/Leitner adapter
    board_utils.js   shared cm-chessboard creation, arrows/markers, stepping
    play.js          trainer board controller (incl. legal-move hints)
    phase0_lesson.js Phase 0 scrollable diagram + example boards
    static_hydrate.js hydrates pre-rendered static HTML pages from localStorage
    admin.js         Admin puzzle viewer & swap controls
    admin_phase0.js  Admin Phase 0 diagram editor
tactics/             dataset pipeline & chess helpers
  analysis.py        category priority analysis
  build.py           Part 1–3 assembly and curriculum merge
  candidate_build.py Admin replacement-pool writer
  chess_utils.py     shared UCI/SAN parser and tactical arrow generator
  config.py          paths, tracks, curve, and bounds
  lichess.py         CSV/Parquet row parser, tactic helpers
  models.py          puzzle and selection dataclasses
  packs.py           pack JSON/manifest writers
  phase0.py          Phase 0 65/50/100 sampler from candidates.db
  prealignment.py    Pre-alignment 10×6 rated set sampler
  sampling.py        quota selection with fallbacks
scripts/             download_hf, sample_hf, audit, build_packs, build_phase0, build_prealignment, validate_packs, build_candidates, build_static
data/packs/          committed puzzle packs (Parts 1–3 + Phase 0 + Pre-alignment) + manifest
data/phase0/chapters/ per-chapter Phase 0 theory (`lesson.json`), `notes.md`, screenshots
data/progress.db     created on first run (gitignored)
data/candidates.db   optional Admin replacement pool (gitignored)
data/admin.json      local Admin swaps/pending/custom FENs (gitignored)
features.toml        feature switches (Pre-alignment is off by default)
tests/               unit/ (logic), integration/ (FastAPI TestClient), e2e/ (live server) + shared conftest
```

Vendored front-end dependencies (no build step, no CDN):

- [cm-chessboard](https://github.com/shaack/cm-chessboard) 8.15.8 — MIT
- [chess.js](https://github.com/jhlywa/chess.js) 1.4.0 — BSD-2-Clause

## Notes

- Everything is served from `127.0.0.1`; the app makes no external requests.
  Analysis links only leave the machine when you click them. You can verify by
  disconnecting the network after launch and using the trainer normally.
- The progress database lives at `data/progress.db`. Export/import JSON is on
  the Settings page; erasing progress requires typing `RESET`. Set
  `CTART_PROGRESS_DB` / `CTART_ADMIN_STATE` to use other state files (the
  end-to-end tests do this).
- Python 3.11+ is supported. On Python 3.14 the standard-library
  `compression.zstd` module is used; older versions need the `zstandard`
  package from `requirements-dev.txt` for the dataset build scripts.
- `requirements.txt` contains only the minimal runtime and static-build
  dependencies (`fastapi`, `uvicorn`, `jinja2`, `python-chess`) so GitHub Pages
  CI builds stay fast. `requirements-dev.txt` adds `pytest`, `pytest-cov`, `httpx`,
    `pyarrow`, and `zstandard`.
