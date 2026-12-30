# Chess Tactics Player

[Open the trainer](https://bhavyaalok.github.io/chess-tactics-trainer/) · [Changelog](CHANGELOG.md) · [Training rules](#training-rules-and-progress) · [Visualize (Phase V)](#visualize-phase-v)

Practice **4,518 positions** across lessons, thematic drills and mixed sets,
plus **374** optional visualization puzzles (**Phase V**). The trainer uses Lichess puzzles and saves
progress on your device. There are no accounts, telemetry or cloud sync.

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
Open [the local trainer](http://127.0.0.1:8000). Use `127.0.0.1` (rather than
`localhost`) on Windows to avoid IPv6 `::1` lookup delays on fresh connections.

## Refactor & Cleanup Plan

The maintainability checklist is complete. See [REFACTOR_PLAN.md](REFACTOR_PLAN.md)
for the changes and verification results.

| Task | Status | Notes |
| --- | --- | --- |
| Create `maintainability-updates` branch & plan tracker | Done | Tracked in [REFACTOR_PLAN.md](REFACTOR_PLAN.md) |
| Remove obsolete `/prealignment` pack, routes, templates, scripts & data | Done | Removed completely across `app/`, `tactics/`, `scripts/`, `data/`, `tests/` |
| Single source of truth for pack metadata (`packs.py` ↔ `packs.js` ↔ templates) | Done | `PACK_META`, `packBadge`, `packBackUrl`, label drift fixed & parity test expanded |
| Remove dead code & fix latent bugs | Done | Unused helpers/exports, stale `51` fallback, `pagehide` in Visualize, `/api/active-ids` |
| Extract shared trainer chrome (`trainer_chrome.js`) & Jinja macros (`_play_macros.html`) | Done | Deduplicated `play.js`/`visualize.js` and templates (incl. 6 SVGs & `_vdemo.html`) |
| Clean up dead/duplicate CSS & unused theme variables | Done | Trimmed `base.css`, `training.css`, and unused vars/rules in all 5 `themes/*.css` |
| Deduplicate Python `app/` & converge `scripts/build_static.py` | Done | Shared `sort_key`, `lookup_replacement`, `is_open_mistake`, `_insert_rows`, `views.py` helpers |
| Consolidate `tactics/` & `scripts/` shared helpers | Done | Added `candidate_pool.py`, `fetch_games_ndjson()`, `analysis.py:_row()` |
| Internal cleanup (`board3d.js`, `admin_utils.js`, `settings_page.js`, `visualize_hub.js`) | Done | Shared Admin actions, hub templates, analysis rows and browser test helpers |
| Verify tests and static build | Done | **32** Python core, **17** JavaScript and **49** Chromium tests passed. The static build produced **31 pages**. |

## Find your next puzzle

- **Your training path** shows lifetime coverage for Learning, Practice and
  Apply. **Continue training** lists the most recent unfinished run in each
  subphase and highlights the last one played.
- **Try visualization** sits beside Mistake Notebook and Progress on Home (when
  `visualize` is enabled) and opens **Phase V**.
- **Try the trainer** opens four short trial sets. Use it to learn the board
  controls without changing your progress.
- **Mistake Notebook** groups open puzzles by phase or motif. Choose a **to fix**
  link anywhere to work on that selection, or clear the filter to practice all
  open mistakes.
- **Progress** (`/stats`) shows rating and training time in Overview. Use
  **By phase & sets** for run history, **By motif** to choose a drill, and
  **Accuracy & speed** to compare results across puzzle ratings.

## Curriculum and phases

The home page offers three main phases (`1.1–1.3`, `2.1`, and `3.1–3.3`), with
**Visualize (`V.0–V.1`)** controlled by [feature switches](#feature-switches):

| Phase / Section | Puzzles | Range | Structure & Visibility |
| --- | ---: | --- | --- |
| **1. Learning** *(1.1–1.3, unrated)* | 215 | ~800–1900 | `1.1` 13 chapters (65 examples), `1.2` 50 tagged drills, `1.3` 100 untagged drills |
| **2. Practice** *(2.1, rated)* | 1,000 | 1200–2446 | 13 category ladders, plus an interleaved "All Thematic Practice" curriculum |
| **3.1 Daily Mixed Sets** *(rated)* | 1,101 | 1200–2500 | 180 sets (random 5–7 puzzles/set), ascending per set, 13-track+subtag pool, themes hidden |
| **3.2 Mixed Ladder** *(rated)* | 1,101 | 1500–2400 | 3-puzzle Starter Set, then 122 sets of 9 in existing puzzle order, themes hidden |
| **3.3 Final Practice Test** *(rated)* | 1,101 | 1700–2700 | 3-puzzle Starter Set, then 122 sets of 9 in existing puzzle order, ratings & themes hidden during play |
| **V.0–V.1 Visualize** *(unrated, `visualize` flag)* | 374 | 1000–2100 | `V.0` 50 trial puzzles (10 motifs × 5, `1–3` plies, tags shown), `V.1` 324 elementary puzzles (9 bands × 4 shuffled sets × 9, `1–7` plies, **Show tag**), `V.2` TBD |

All puzzles across Phases 1–3 and Phase V are unique by Lichess
puzzle ID **and** by normalised start position; no position appears twice.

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
Apply packs. Learning adds 215 positions, bringing the main curriculum to 4,518.
Phase V Visualize is separate. Progress and
Notebook use a puzzle's assigned track where available and fall back to this
priority order.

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

## Visualize (Phase V)

Practice calculating from an earlier game position. Read the next `1–7` plies,
imagine the resulting position and solve the tactic without seeing it. Phase V
is gated by the `visualize` feature switch (`visualize = true` in
`features.toml`; override with `CTART_FEATURES=visualize=off`) and is linked
from both the sidebar (**Visualize**) and Home (**Try visualization**). Each
stage opens on its own subpage (`/visualize/0`, `/visualize/1`, `/visualize/2`).

### Subphases

| Subphase | Purpose | Count | Rating | Tags | Ply offsets (before asked move) |
| --- | --- | ---: | --- | --- | --- |
| **V.0** (`pv_0`) | Understanding Visualization / Trial | 50 (10 themes × 5) | 1000–1500 | Shown by default | `1, 1, 2, 2, 3` per theme |
| **V.1** (`pv_1`) | Elementary Problems | 324 (9 bands × 4 sets × 9) | 1200–2100 | Hidden; **Show tag** reveals category | `1, 1, 2, 2, 3, 4, 5, 6, 7` per set |
| **V.2** | Advanced | — | — | — | TBD (deferred until V.0 and V.1 are playtested) |

Each ply is one player's half-move, counting backward from the puzzle's solving
position (`start_fen`):

- **`0` plies before:** Show `start_fen` directly on the live board (normal tactic; 0 moves to visualize).
- **`1` ply before:** Show `puzzle["fen"]` (before the opponent's setup move) and list the 1 setup move in notation.
- **`k` plies before (`2–8`):** Show the board `k` half-moves earlier and list all `k` moves (including the opponent's setup move) ending at `start_fen`.

#### V.0 — Trial (`pv_0`, 50 puzzles)

Covers the first 10 chapters from `PART1_TRACKS`, 5 puzzles each, sampled from
`data/candidates.db` in `1000–1500` (since `clearance_interference` in Phase 2
starts at 1500). Theme tags stay visible during solving and ply depth climbs
`1, 1, 2, 2, 3` within each theme. The intro mentions `1000–1500` once with no
per-row rating ranges.

1. Mate in 1 (`mate_in_1`)
2. Mate in 2 (`mate_in_2`)
3. Double attack / fork (`fork`)
4. Pin / Skewer / X-ray (`pin_skewer_xray`)
5. Discovered attack / check (`discovered`)
6. Deflection / Attraction / Removal of defence (`deflection`)
7. Trapped piece (`trapped_piece`)
8. Zwischenzug (`zwischenzug`)
9. Clearance / Interference (`clearance_interference`)
10. Sacrifices (Fun) (`sacrifice`)

#### V.1 — Elementary (`pv_1`, 324 puzzles)

Covers 9 rating bands (`1200–1300` through `2000–2100`), with **4 sets of 9
puzzles per band** (36 sets total). Puzzles inside each set are randomly
shuffled (not sorted by ascending rating), while ply depth climbs `1, 1, 2, 2, 3, 4, 5, 6, 7` across
positions 1–9. Clicking **Show tag** reveals the motif for free. The hub shows
only band headers with no per-set or post-solve ratings.

All 374 Phase V puzzles are unique against Phases 1–3 by
Lichess ID and normalised FEN, and require source games with enough lead-in
plies (`>= 3` for V.0, `>= 8` for V.1).

#### Prototype (dev only)

The original 65-example prototype (using the Phase 1 Learning examples at `2–6`
plies, unrecorded) remains available locally at `/visualize/play?pack=proto`
and is excluded from static GitHub Pages (`main`) builds.

### Try it and rules

Open [Visualize](http://127.0.0.1:8000/visualize) or use the sidebar:

- **Modes:** Choose **Frozen board** (earlier position stays visible while
  solving) or **Blindfold** (pieces hidden once solving starts). Notation stays
  visible; click or tap two squares to move, including visibly empty origins
  (select the same square twice to cancel).
- **Flow:** Click or tap directly on the board to solve (no separate **Start
  solving** button). In **Frozen board** mode the position stays visible; in
  **Blindfold** mode the pieces hide on your first click. The timer starts on
  your first click and updates every second (saving checkpoints every 5s). The
  turn banner reads **White/Black to play AFTER** with the lead-in moves
  centered on the next line.
- **Interactive tutorial (`? How to`):** Available on the `/visualize` hub
  (collapsed disclosure) and beside the prompt on `/visualize/play`. Uses two
  large side-by-side boards (actual live board on the left, frozen clickable
  board on the right) for a guided 2-ply Mate in 2 (`40. Rd1 Rac2` →
  `41. f6+ Kh8 42. Rd8#`) with pulsing yellow targets.
- **Analysis links (`Analyze ↗`):** Opens the displayed starting position
  without lead-in moves, and Lichess-with-moves includes lead-in moves up until
  the solving position (never including the solution).
- **Controls layout:** Both `/play` and `/visualize/play` use a tight centered
  2-column desktop layout (board + translucent right panel) and a zero-scroll
  mobile layout (`≤ 959px`) with a slide-up opaque details drawer. The
  color-coded turn banner (`← Prev`, White/Black label, `Skip →`/`Next →`) and
  single bottom toolbar (`Hint · Solution | ⏮ ◀ ▶ ⏭ | Clear arrows` on `/play`;
  `Reveal 1 ply · Reveal position · Solution | ⏮ ◀ ▶ ⏭ | ? How to` on
  `/visualize/play`) sit flush to the board width. The right panel holds plain
  inline metadata, `Show tag`, an inline **`[Frozen | Blindfold]`** toggle,
  timer + `⇅ Flip`, a single unified clickable **`MOVES`** table (`Lead-in` vs
  **`Tactic`**), and one mode-aware instruction line. On Visualize, dragging
  directly square → square works on 3D boards (even on empty/blindfold squares;
  drag outside to orbit), and clicking/hovering draws a golden-yellow preview
  arrow in both 2D and 3D.
- **Scoring & progress:** Both V.0 and V.1 are **unrated** and **untimed**
  (active time is checkpointed like Phases 1–3). They reuse v2 `puzzle_state`
  and `collections` (`pv_0:<track>`, `pv_1:<set>`) with **no DB schema
  migration**, keeping one shared run across Frozen board and Blindfold.
- **Assists & Mistake Notebook:** Wrong legal moves, **Reveal 1 ply**,
  **Reveal position**, and **Solution** record a failure once for that visit.
  **Show tag** is a free learning aid. Restarting, changing depth or changing
  mode in the dev prototype resets the attempt. Phase V failure history is kept
  in the Mistake Notebook, while replaying Visualize failures inside the
  Notebook is **TBD** (excluded from normal non-Visualize drills).

### Reusing Visualize

The Visualize engine is decoupled from Learning and can be embedded in other
trainers without loading chapter metadata or decks:

- `tactics/visualize.py` — `extract_history(puzzle, game)` for build time and
  `exercise(puzzle, history)` at runtime to combine verified history with a
  canonical puzzle.
- `app/static/js/visualize/session.js` — exports `VisualizeSession`, taking
  `{fen, moves, solution}` and `{depth, mode}` (`frozen` or `blind`). Handles
  `depth = 0` directly on the live board and never records progress itself.
- `app/static/js/visualize/board.js` — exports `mountVisualizeBoard`. Supply a
  board host, promotion dialog, session, settings and callbacks for attempts
  and replay frames. Call `render()` after starting or revealing moves and
  `destroy()` before switching exercises or returning to normal play.
- `app/static/js/visualize.js` — owns the Visualize play page's controls,
  assists, `Analyze ↗` links, and navigation.
- `app/static/js/visualize_demo.js` — reusable interactive 2-board, 2-ply Mate
  in 2 tutorial used on `/visualize` and `/visualize/play`.

### Building Visualize data

Games are fetched only at build time and shipped as verified JSON for offline
use (excluding local Admin swaps):

```bash
# Build Phase V packs (50 V.0 + 324 V.1) and data/visualize_phase_v.json
python -m scripts.build_phase_v

# Rebuild the dev-only 65-example prototype history (data/visualize.json)
python -m scripts.build_visualize
# Optional: reuse a local Lichess NDJSON export
python -m scripts.build_visualize --games path/to/games.ndjson
```

Each game URL fragment identifies the ply ending at the tactic. The script
replays every game to verify the FEN before and after that ply and checks its
UCI move before writing output.

## How solving works

- The local server validates moves with `python-chess`. GitHub Pages uses
  `chess.js` in the browser. Your move lands immediately on the board while the
  opponent reply animates after a brief beat. The stored Lichess line is checked
  move by move, and any legal checkmate also counts as a solve.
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
- **Optional 3D board:** defaults to **2D** (zero 3D assets downloaded until
  enabled). Toggle **3D board** on `/play`, `/visualize/play`, or in
  **Settings** to use the lazy-loaded Three.js WebGL board everywhere except
  learning chapters (`/phase1/<track>`), `/admin/phase1`, and the side-by-side
  Visualize tutorial, which stay strictly 2D.
  - **Board themes:** **Classic Wood** (mottled maple & walnut with Greek-key
    inlaid frame) and **Tournament Green** (sage-cream & forest green).
  - **Piece sets:** **Boxwood & Walnut · Inlay** (`1.5 MB`, CC0 — **default**),
    **Classic Staunton · Wood** (`1.0 MB`, MIT), and **Art Deco · Ivory & Onyx**
    (`2.8 MB`, CC0), loaded individually on demand from `app/static/vendor/`.
  - **Controls:** left-click a piece to move/drag (shows dots on empty squares
    and blue capture rings around occupied targets); left-click drag empty space
    or off-board to orbit; scroll to zoom; right-click drag for darker 3D arrows
    (`Alt` blue, `Shift` red, `Shift+Alt` orange, plain green) and right-click
    a square for circle markers; **`3D | Top | Low | My View ▾`** saves and
    loads your custom angle (mirrored cleanly when flipping sides, and flipping
    preserves your zoom/tilt).
- **Hint** draws the next move. **Solution** plays the remaining line. Either
  action, a wrong legal move or a timeout records a failure once for that visit.
  You can continue to play afterwards.
- **Admin notes** show cues before solving and takeaways afterwards.
- **Play screen layout (design decisions):** Both `/play` and `/visualize/play`
  keep the board as the clear hero using a **Hybrid B desktop / zero-scroll
  mobile** shell:
  - **Desktop (`≥ 960px`):** Tight centered 2-column pair with **no left rail**.
    Left column holds the flush color-coded turn banner (white when White to
    move, dark when Black to move; `← Prev` · label · `Skip →` / `Next →`, plus
    atomic lead-in chunks on row 2 for Visualize), the board, and one flush
    toolbar row (`Hint · Solution | ⏮ ◀ ▶ ⏭ | Clear arrows` on `/play`;
    `Reveal 1 ply · Reveal position · Solution | ⏮ ◀ ▶ ⏭ | ? How to` on
    `/visualize/play`). Right column is a matching-height **translucent panel**
    with `← Back`, `⛶` Full screen, uniform `≡` Set menu & `⚙` Settings popovers,
    plain inline metadata (`8 / 50 · Rating 1255 · Pin`, hidden on packs that
    hide ratings/tags), timer + `⇅ Flip`, a single unified clickable **`MOVES`**
    table (SAN notation; `Lead-in` vs **`Tactic`** tint on Visualize), feedback,
    Admin notes, and quiet run footer. `Escape` exits full screen or closes
    open menus.
  - **Mobile (`≤ 959px`):** Zero-scroll single-screen stack with a minimal top
    nav bar (`♞` mark + **Home** icon on the top right), aligned header row with
    centered SVG `←` back button, flush turn bar, square board, compact toolbar,
    and bottom peek strip (`▲ Moves` / `▲ Details`) that opens the full panel
    as an **opaque slide-up drawer**.
  - **2D stays default:** 3D remains opt-in (default piece set **`walnut`** with
    files/ranks on all four board sides), and learning chapters stay 2D.
  - **Open UI/UX polish items:** wider panoramic 3D camera framing, optional
    2D Visualize drag parity, and optional Visualize aids (camera orbit lock,
    ghost drag ring, SAN entry).

## Training rules and progress

This training model is shared by the local FastAPI app and the static GitHub
Pages site.

### What counts as progress

| Measure | Rule |
| --- | --- |
| Coverage | Count distinct attempted IDs still in the curriculum. Include completed lesson examples in Learning coverage. |
| Clean solve | Finish without a wrong legal move, hint, solution or timeout on that visit. |
| Run completion | Record one result for every puzzle ID in the collection. A failure counts, a skip does not. |
| Solve percentage | Divide clean solves by scored puzzles. Exclude pending visits and replays. |
| Average time per correct response | Divide total clean solve time by clean solves. Combine times and counts across sets before dividing. Show a dash when timing is unknown or there are no clean solves. |
| Lifetime training time | Include active time on unfinished puzzles, failures, replays and notebook practice. Exclude trials and time in hidden tabs. |
| Elo | Only the first lifetime result on a rated puzzle changes Elo. Learning and Phase V (Visualize) are unrated. Practice uses K = 2 and rated mixed sets use K = 24. |
| Notebook recovery | A failure opens or reopens a mistake. Two consecutive independent clean solves clear it, even on the same day. Phase V (Visualize) failures are kept in history, while replaying them inside the Mistake Notebook is TBD (excluded from normal-board drills). |

For example, eight clean solves and two failures complete a ten-puzzle run at
80%. If the eight clean solves took 96 seconds, the average is 12 seconds.
Retrying either failure can help notebook recovery while the run stays at 80%.

### Training runs, resume and replay

- Each drill (`1.2`, `1.3`), Practice track (13 individual tracks plus All
  Thematic Practice), Apply set, or Visualize theme/set (`pv_0:<track>`,
  `pv_1:<set>`) has its own independent run.
  Phase `1.1` tracks lesson examples.
- Allow one active run per collection. Navigate in any order. **Skip** leaves
  an unscored puzzle open. **Next** wraps to unfinished puzzles. **Restart**
  requires confirmation and keeps lifetime results. After finishing a
  collection, choose free practice or another scored run.
- Checkpoint active time every five seconds and on navigation. **Resume**
  returns to the same puzzle with the clock carried over and the initial board
  position (partial boards, arrows and orientation are not saved). Hidden tabs
  pause the clock. A scored ID is free practice for the rest of that run.
- Keep the first three and latest four completed summaries, lifetime count,
  best accuracy and best time per correct response. Reconcile changed IDs when
  reopening active collections. Preserve archived summaries, retired results
  and earned Elo. Exclude retired IDs from live coverage and practice.

### Cycles, trial sets and timing limits

- **Overall cycles (3.2 & 3.3):** The first cycle begins automatically. The
  pack dashboard combines frozen first set summaries with partial activity from
  eligible unfinished sets. Replaying a counted set contributes nothing further.
  After the cycle ends, sets stay independent until you choose **Start overall
  cycle**. An independent set already underway stays separate until restarted
  (or another set run starts). Completed summaries survive replacements.
- **Trial sets:** Draws nine random IDs without replacement per set from four
  sources: `1.2` below 1200, `2.1` at 1200–1599, `3.1` at 1600–1999 and `3.2` at
  2000+. IDs persist through replays and backups. Trial reset clears them.
  Earlier fixed draws already in progress stay playable until reset.
- **Historical timing:** Existing v2 summaries with mixed outcomes cannot
  reveal how long just the correct solves took. Keep their solve percentages,
  show a dash where unknown, and store `correct_ms` on new summaries. A
  zero-failure historical run has usable time.
- **Reliability:** A forced browser exit can lose the interval since the last
  checkpoint. Browser data stays on the same device, profile and site.
  Clearing site data removes progress. Keep one active training tab for a given
  collection. Export regularly; Settings shows a reminder 30 days after the last
  download request. Import and reset clear the reminder timestamp.

### Navigation and reporting

| Screen | Expected behavior |
| --- | --- |
| Home | Show the three phase cards first. Link to Notebook with the open count, Progress with Elo, and **Try visualization** (when `visualize` is enabled). Below the cards, show the newest unfinished run per subphase, most recent first. Highlight Last played and hide Continue training when empty. Keep the four trial sets in a disclosure with a separate reset. |
| Learning | Show chapters and examples, tagged practice and untagged practice. For drills show active run progress or lifetime coverage when idle. |
| Practice | Show All Thematic and 13 aligned track rows. A track that has only been played through All Thematic still offers Start. Show Resume on active runs and Rerun after completion. |
| Apply | Keep the three named sections. Group sets in ranges of 20 with a shorter final range. Preserve Starter Set for set 1 in 3.2 and 3.3. Show completed sets, partial progress and the next action. |
| Visualize | Shared hub card layout for V.0 (10 themes), V.1 (9 rating bands × 4 sets), and V.2 TBD. Redundant per-set and in-trainer ratings are omitted. |
| Mistake Notebook | Group by phase or motif without raw IDs. Each **to fix** link preserves its scope. Allow clearing the filter, drilling a group or shuffling all open mistakes in the selection. Phase V failures stay in history; their Notebook replay is TBD and excluded from normal drills. |
| Progress | Route `/stats`. Overview shows coverage, Elo, clean rate, time, mistakes and repeat gains. By phase & sets exposes histories. By motif sorts by weakness, misses, time or gains. Accuracy & speed compares rating bands and first versus latest outcomes (for puzzles with known first outcomes). |

Use the assigned track for motif reporting. If absent, classify the puzzle's
themes using the [category priority order](#category-priority-analysis). Apply
the same rule to review decks.

The local `/api/training` endpoint returns a read-only snapshot with metadata
for attempted puzzles. Pages combines an IndexedDB snapshot with the generated
`data/training.json` catalog. Both use the same aggregation and view code.

### Storage contract

Both runtimes use the same run engine in `app/static/js/runs.js`. The board
controller in `training.js` proposes a change, sends it with the puzzle action,
and adopts the new revision only on commit. A correct intermediate move commits
nothing. The first legal mistake or hint records a failure before the next move;
additional mistakes and the eventual finish on the same visit cannot score
twice.

- `puzzle_state` uses puzzle ID as key: pack, track, status, first result,
  first and latest milliseconds, failure count, recovery count, last played and
  last solved timestamps. `solved` means the latest visit was clean. A solved
  puzzle with recovery 1 is still in the notebook.
- `collections` stores one revisioned document per track, drill, set,
  aggregate, trial or notebook timer (e.g. `p2_1:mate_in_2`, `p2_1:all`,
  `p3_2:1`, `p3_2`, `pv_0:fork`, `pv_1:1`, `trial:1`, `notebook`). Co-locating
  the active run, bounded summaries, bests and lifetime time makes each update
  atomic. Active results retain the first outcome and duration per ID; pending
  times retain unfinished visits; the archive discards the maps.
- `rating_history`, `meta` and `phase0_learn_progress` preserve Elo, legacy time
  and lesson completions. Run retention never prunes personal bests. Adding or
  replacing puzzles can grow lifetime state.
- Before recording an outcome, the trainer reads the current puzzle state and
  user rating by key. The local app uses `GET /api/outcome-input?puzzle_id=…`
  and Pages reads IndexedDB directly.
- SQLite and IndexedDB check the previous puzzle state, collection revisions
  and any rating change in the same transaction as the save. If another tab
  changed the same puzzle, even in a different collection, the trainer rejects
  the stale save and asks you to reload. The local API returns HTTP 409.
- Preferences stay
  in `localStorage`. On page exit, the static app also writes one short-lived
  timer delta under `ctp.exit:<basePath>`, applied on next load only if the
  IndexedDB revision has not advanced, then removed (it cannot score a puzzle).
- v2 JSON contains the same five tables in either runtime.

### Progress and upgrades

1. **Export before upgrading** if the old version is still available. The first
   v2 launch migrates known results, time, Elo and lesson progress. Where old
   data cannot establish the first result, it stays unknown. Legacy sessions
   are discarded because they cannot establish completed runs.
2. **Keep the old backup.** Older versions cannot read v2 databases. Before
   conversion, the local app creates a sibling `progress.db-v1-*.bak` copy
   (including committed WAL data). Keep it private; Reset leaves this backup in
   place. The browser removes `ctp.progress.v1` only after successful conversion.
3. **Use Settings to move progress.** Export a v2 JSON file from either version
   and import it into the other. Import replaces the destination's progress.
   Export regularly, especially before clearing site data or switching profiles.
   Settings shows a reminder 30 days after the last download request.

## Dev vs Prod (GitHub Pages)

The repository supports two modes from the same codebase:

- **Development (`dev` branch / local `python run.py`):** Full FastAPI app +
  SQLite (`data/progress.db`) + `/admin` and `/admin/phase1` curation tools +
  dev-only Visualize prototype (`/visualize/play?pack=proto`). Install
  development dependencies with `pip install -r requirements-dev.txt`. Set
  `ENABLE_ADMIN=false` if you want to run FastAPI locally without exposing Admin
  routes.
- **Production (`main` branch / GitHub Pages static site):** Pushing to `main`
  triggers `.github/workflows/pages.yml`, which runs
  `python -m scripts.build_static --out dist --base-path ...` (using only
  lightweight `requirements.txt`, no `pyarrow` or test dependencies) and deploys
  `dist/` to GitHub Pages.
  - Excludes `/admin`, `/admin/phase1`, and the Visualize prototype completely.
  - Runs 100% statically with client-side `chess.js` move/hint/solution/analysis
    checking and IndexedDB progress storage. Preferences remain in `localStorage`.
    No account or cloud sync.

Build and inspect the static bundle locally anytime:

```bash
python -m scripts.build_static --out dist
```

## Feature switches

Whole areas of the app can be hidden without deleting them, so unfinished work
can be pushed without being exposed. A disabled feature is gone everywhere: its
pages and API return 404, its puzzle pack is not loaded, it is left out of the
sidebar and home page, and the GitHub Pages build does not include it.

Resolution order (later wins): built-in default (`app/features.py`),
`features.toml` in the repository root, then the `CTART_FEATURES` environment
variable.

```bash
CTART_FEATURES=visualize python run.py          # force on (PowerShell: $env:CTART_FEATURES="visualize")
CTART_FEATURES=visualize=off python run.py         # force off
```

| Feature | Default | Controls |
| --- | --- | --- |
| `visualize` | code `false` / `features.toml`: `true` | `/visualize`, `/visualize/play`, `pv_0` (50) & `pv_1` (324) packs, sidebar **Visualize** link, Home **Try visualization** button, and static pages (Prototype stays `dev` only) |

To add one, give it a default in `app/features.py`, gate its routes with
`Depends(require_feature(...))`, and check `features.<name>` in templates.

## Admin mode

Open **Admin** in the sidebar (or `/admin`). This is a local curation tool, not a
separate mode with its own progress: your training history is unchanged.

- **Browse** every puzzle across Phases 1–3 (`p2_1`, `p3_1`, `p3_2`, `p3_3`,
  `p1_tagged`, and `p1_mixed`) with pack, track, rating, text, and status filters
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
- **Notes** lets you write before-solve cues and after-solve takeaways that
  appear on the normal training screen.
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

# Rebuild 2.1, 3.2 and 3.3 plus the manifest. Use --part1-only for 2.1 alone.
python -m scripts.build_packs

# Validate all four rated packs, including the separately built 3.1 daily sets.
python -m scripts.validate_packs
```

The audit and builder exclude IDs and positions from existing Learning, Daily
Mixed Sets and Visualize packs. The `--part1-only` option also reserves both
existing ladders. Run `python -m scripts.build_phase3` to regenerate the daily
sets from the candidate database and regroup 3.2 and 3.3 in their current order.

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

For Phase V Visualize and the prototype histories, see
[Building Visualize data](#building-visualize-data).

### Parser detail

Lichess `Moves` is a full line whose first entry is the opponent’s setup move.
The solver moves are therefore `moves[1::2]`, not the whole list. The build
replays the entire line to validate legality and stores both the full line and
the solver-only moves.

## Tests

Run these commands in the activated environment. The default suite excludes
browser tests — during normal development you only need `python -m pytest -q`.
The extended Playwright browser E2E tests only need to be run when merging or
pushing to `dev` or `main` (CI runs them automatically on those branches).

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q

# Fast zero-dependency JS gameplay & regression suite (Node 22+)
node --test tests/js/core.test.mjs

# Extended browser E2E tests (run when merging/pushing to dev or main)
python -m pip install -r requirements-browser.txt
python -m playwright install chromium --only-shell
python -m pytest -q -m browser

# All tests together
python -m pytest -q -m "browser or not browser"
```

| Path | What it covers |
| --- | --- |
| `tests/js/core.test.mjs` | Zero-dependency Node unit tests for the JS gameplay engine (`engine.js`), pack registry (`packs.js`), runs (`runs.js`), backup validation (`database.js`), visit isolation (`training.js`), active clock (`trainer_chrome.js`), and `VisualizeSession`. |
| `tests/test_builders.py` | Seeded sampling, read-only candidate queries, pack exclusions, track matching and rated pack validation. |
| `tests/test_core.py` | Pages & legacy redirects, retired legacy gameplay endpoints (`404`/`405`), feature switch gating, `/api/content/*` catalog & packs, `/api/commit` atomic CAS/conflict rollback, Elo bounds & migration, Admin curation/filters, static bundle build (`meta.json` version parity), and Python↔JS `packs.py`/`packs.js` parity. |
| `tests/test_visualize_data.py` | Phase V (`pv_0`/`pv_1`) uniqueness, rating bands, ply schedules, shuffled sets, and full replay legality of every lead-in history. |
| `tests/browser/` | Extended Playwright Chromium E2E tests (`_helpers.py`, `test_browser_smoke.py`, `test_runs.py`, `test_visualize.py`, `test_board3d.py`, `test_e2e_matrix.py`; excluded by default in `pytest.ini`) across FastAPI and a static site mounted under `/tactics`: strict `pageerror`/`console.error`/HTTP `>= 400` guards, full route crawl, 2D solve & IndexedDB persistence, board rendering, moves, hints, Phase 1 boards, runs, replays, migration, cross-mode imports, failed import rollback, stale writes, recovery, trial isolation, filtered review, grouped sets, Visualize modes/assists/`depth = 0`/tag reveal, theme layouts, mobile viewport checks (`390×844`), and the opt-in 3D board across both runtimes (default 2D/sticky 3D, strict 2D learning chapters, piece sets & themes, real pointer-click solving, orbit, `My View ▾` save/load/flip, capture rings, and arrows/circles). |

Every fixture that boots the app points the progress database and admin state at
temporary files (see `tests/conftest.py`), so tests never modify
`data/progress.db` or `data/admin.json`. In `.github/workflows/tests.yml`, the
fast `pytest` job runs on every push/PR, while the `browser-e2e` job runs only
on `push` to `main`/`dev`, `pull_request` targeting `main`/`dev`, and
`workflow_dispatch`. Avoid running the live app on a real profile just to test
migration.

### Verification notes

On 2026-12-30, all **98 tests** passed (32 Python core, 17 JavaScript and
49 Chromium). Regression tests cover two-tab mistake recovery in both runtimes,
stale save rejection and local completion without a dashboard fetch.

The 2026-12-26 `uiux-developments` quiet-play & Visualize update passed all
**79 tests** (**31** core and **48** Chromium browser tests across FastAPI and
static `/tactics` builds, including quiet-play stacking, Visualize drag/preview
arrows, and order-independent 3D solving).
The earlier 2026-12-26 E2E & JS hardening update passed **31** core tests and **47**
Chromium browser tests (including `test_e2e_matrix.py`, catching and fixing a
real `this.moveInputHandler is not a function` crash on 3D moves).
The earlier 2026-12-26 `feat/3d-board` merge passed **70 tests** (30 core and
40 Chromium browser tests).
The 2026-12-25 release (including Phase V Visualize) passed **67 tests** (30
core tests and 37 Chromium tests) across FastAPI and static `/tactics` subpath
builds. A separate layout check exercised 185 collections at 320, 390, 1024 and
1280 pixels. During earlier prototype testing, a Chromium sweep completed all
65 × 5 × 2 (650) prototype configurations. Full-profile performance
benchmarking remains deferred, and the suite does not play through all 4,518
positions or verify Firefox and Safari.

## Project layout

```
app/                 FastAPI app, templates, static assets
  main.py            app factory, lifespan, router wiring
  deps.py            shared dependencies: admin gate, feature gate
  features.py        feature switches (features.toml + CTART_FEATURES)
  templating.py      shared Jinja2 templates & content-hashed asset version
  routes/            HTTP layer, one router per area
    pages.py           home, Phase 2, Phase 3 (3.1–3.3), Visualize, play, review, stats, analysis, settings
    learner.py         /api content readers (/content/*), /outcome-input, atomic /commit, /training, /collections, export, import, reset
    phase1.py          Phase 1 (1.1–1.3) hub and chapter lesson pages
    admin.py           Admin puzzle browser, swaps, pending, custom FENs, notes
    admin_phase1.py    Admin Phase 1 theory & diagram review/editor
  services/          application logic shared by routes
    deck.py            effective pack serializer, catalog version, headings, trial pools
    views.py           page view-models (Phase 1 chapters, Phase 3 & Phase V static structure)
    admin_catalog.py   Admin listing/paging, solution steps, candidate search
    custom_puzzles.py  validation of hand-written FEN puzzles
  domain/            pure rules, no I/O
    game.py            Admin/offline move/hint/solution validation, analysis links
    packs.py           pack ids, titles, visibility, legacy migration, and ordering rules
  progress/          learner progress (SQLite)
    connection.py      schema, connection, transactions, legacy pack migration
    rating.py          Elo constants (bounds & K-factor)
    repository.py      reads/writes: prepared atomic commits, states, collections, rating
    dashboard.py       shared is_open_mistake() predicate for Admin views
    portability.py     validated export / import / reset
  content/           data loaded from disk
    store.py           pack loading, Phase 1 chapters, Phase V histories, deck/set ordering, swaps
    admin_state.py     persistent swaps, pending flags, custom FENs, audit
    candidates.py      read-only queries against the replacement pool
  static/css/
    base.css           shared styles and layout
    training.css       responsive training and dashboard layouts
    themes/            dark, light, pastel, retro90s, xp
  static/js/
    backend.js         dual FastAPI / static-browser API + Elo adapter (with lazy store loading)
    database.js        IndexedDB transactions and migration
    packs.js           shared JS pack identifiers, rules & helpers (mirrors app/domain/packs.py)
    runs.js            shared collection scoring, history and pack aggregation
    training.js        play controller for checkpoints and run choices
    dashboard.js       home, trial, notebook, stats and collection cards
    board_utils.js     board creation, move input, promotion, annotations, stepping and 3D proxy
    board3d.js         lazy-loaded Three.js WebGL 3D board, themes, pieces & annotations
    settings.js        localStorage preferences (theme, 2D/3D board, piece sets, sound)
    play.js            trainer board controller (incl. legal-move hints)
    phase1_lesson.js   Phase 1.1 scrollable diagram + example boards
    visualize.js       Visualize play page controls and navigation
    visualize_hub.js   Visualize hub card and stage-page progress hydration
    visualize_demo.js  interactive 2-board, 2-ply Mate in 2 tutorial
    visualize/
      session.js       reusable Visualize rules (0–8 plies, frozen/blind)
      board.js         reusable Visualize board input and replay
    static_hydrate.js  updates sidebar rating and chapter progress
    admin.js           Admin puzzle viewer & swap controls
    admin_phase1.js    Admin Phase 1 diagram editor
tactics/             dataset pipeline & chess helpers
  analysis.py        category priority analysis
  bake_admin.py      bake Admin swaps/custom FENs/notes into committed pack JSONs
  build.py           Part 1–3 assembly and curriculum merge
  candidate_build.py Admin replacement-pool writer
  chess_utils.py     shared UCI/SAN parser and tactical arrow generator
  candidate_pool.py  read-only candidate queries, track matching and pack exclusions
  hf_sample.py       uniform sampling for the curriculum and Admin pool
  config.py          paths, tracks, curve, and bounds
  lichess.py         CSV/Parquet row parser, tactic helpers
  models.py          puzzle and selection dataclasses
  packs.py           pack JSON/manifest writers
  phase0.py          Phase 1 65/50/100 sampler from candidates.db
  phase3.py          Phase 3.1 (400k 13-tag daily sets) & 3.2/3.3 set arrangement
  sampling.py        quota selection with fallbacks
  visualize.py       0–8 ply lead-in extraction and exercise helpers
scripts/             download_hf, sample_hf, audit, build_packs, build_phase0, build_phase3, build_phase_v, build_visualize, bake_admin, validate_packs, build_candidates, build_static
data/packs/          committed puzzle packs (Phase 1.1–1.3, 2.1, 3.1–3.3, Phase V.0–V.1) + manifest
data/visualize.json  dev-only 65-example Visualize prototype histories
data/visualize_phase_v.json  verified 0–8 ply Phase V lead-in histories
data/phase1/chapters/ per-chapter Phase 1.1 theory (`lesson.json`), `notes.md`, screenshots
data/progress.db     created on first run (gitignored)
data/candidates.db   optional Admin replacement pool (gitignored)
data/admin.json      local Admin swaps/pending/custom FENs (gitignored)
features.toml        feature switches (visualize on)
tests/               test_core.py, test_visualize_data.py, browser/ (_helpers.py, test_browser_smoke.py, test_runs.py, test_visualize.py, test_board3d.py, test_e2e_matrix.py), conftest.py
```

Vendored front-end dependencies (no build step, no CDN; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for full notices):

- [cm-chessboard](https://github.com/shaack/cm-chessboard) 8.15.8 — MIT
- [chess.js](https://github.com/jhlywa/chess.js) 1.4.0 — BSD-2-Clause
- [Three.js](https://threejs.org/) 0.169.0 — MIT
- [Staunton-Pieces](https://github.com/clarkerubber/Staunton-Pieces) (`app/static/vendor/staunton/`) — MIT
- Boxwood & Walnut (`walnut`) and Art Deco (`deco`) 3D piece sets (`app/static/vendor/chess3d/`) — CC0 1.0

## Notes

- Local play uses `127.0.0.1` and makes no external requests. Analysis links
  only leave the machine when you click them. You can verify by disconnecting
  the network after launch and using the trainer normally.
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
