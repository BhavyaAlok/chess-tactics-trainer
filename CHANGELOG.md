# Changelog

Notable changes to Chess Tactics Player, newest first.

## 2026-12-30

### Progress saves across tabs

- Fixed a bug that could lose mistake recovery progress when the same puzzle
  was open in the Mistake Notebook and its original pack. Both SQLite and
  IndexedDB now reject stale saves and ask you to reload.
- Local puzzle completions now fetch only the current puzzle state and user
  rating through `/api/outcome-input`. This avoids loading the full training
  catalog and progress history on each save.
- Added regression tests for cross-tab recovery, conflict rollback and local
  save requests. The board layout test now waits for the rating to render.
  All 98 tests passed.

## 2026-12-26

### Single JS gameplay engine & maintainability refactor (`maintainability-updates`)

- **JavaScript is now the sole gameplay engine** in both the local FastAPI app and static GitHub Pages (`app/static/js/engine.js`), eliminating duplicate chess rules, simulated HTTP routing (`staticRequest`), and legacy Python gameplay routes (`app/routes/puzzles.py`, `app/services/completion.py`, `app/domain/public.py`, `/api/phase1/{attempt,hint,solution}`).
- **Defect fixes:** isolated per-visit save state (`B01`), fixed Visualize timer loss/freeze on tab hide via shared `createActiveClock()` (`B02`), hardened backup import validation in both runtimes (`B03`, `E6`), canonicalized set numbers and full cycle completion checks (`B04`), added persistent error/retry UI on Visualize load failure (`B05`), flushed active time on navigation (`B06`), and verified zero reachable Elo `.5` rounding differences (`B07`).
- **Storage & catalog contract:** added `/api/content/*` readers and atomic `POST /api/commit` / `commitPrepared()` with collection revision + `expected_rating` compare-and-swap (`409` on conflict); slimmed static `data/meta.json` from `47,898 B` → `4,714 B` (`-90.2%`) with SHA-256 catalog versioning; removed hardcoded set counts (`123`/`180`/`36`) and dead Python helpers (`home_cards`, `phase2_overview`, `phase1_summary`, `dashboard`, `summarize_states`, `record_completion`, `build_deck`, `pre_index`).
- **3D & CI:** consolidated `disposeObject3D()`/`disposeGroup()` in `board3d.js` (fixing stale `previewArrowMesh` and missing group disposal on `destroy()`), added zero-dependency Node unit test suite `tests/js/core.test.mjs`, and wired it into `.github/workflows/tests.yml`.

### Walnut 3D bishop vs. pawn readability tweak (`dev`)

- **Tuned `walnut` bishop/pawn proportions and pawn shine** (`app/static/js/board3d.js`):
  - Scoped strictly to the `walnut` piece set (`staunton`, `deco`, and `walnut` K/Q/R/N unchanged).
  - Scaled `walnut` bishops uniformly by `1.13×` (height `1.24` → `1.40`, width `0.56` → `0.63`) and slightly trimmed pawns to `(0.87, 0.88, 0.87)` (height `0.93` → `0.82`, width `0.61` → `0.53`, contact shadow `0.31`), improving height ratio `1.33×` → `1.71×` and width ratio `0.92×` → `1.19×`.
  - Softened `walnut` pawn specular glare (`metalness: 0.15`, `envMapIntensity: 0.24`) so bishops stay unmistakably distinct behind pawns and from overhead angles.

### Hybrid B desktop / zero-scroll mobile play, unified Moves & 3D board polish (`uiux-developments`)

- **Tight centered 2-column desktop play & zero-scroll mobile layout** (`app/templates/play.html`, `app/templates/visualize.html`, `app/static/css/base.css`, `app/static/css/themes/pastel.css`):
  - Replaced the wide 3-column play rails with a tight centered **Board + Compact Right Panel** pair on desktop (`≥ 960px`) matching heights with flush color-coded turn banner (`white` for White to move, `dark` for Black to move) and flush single bottom toolbar.
  - Softened the desktop right panel into a **translucent warm paper surface** (`rgba(251, 246, 234, 0.50)` + `6px` blur in Retro Pastel; `color-mix` across other themes) with gentler borders and recessed inner cards so the chessboard stays the unmistakable focus.
  - On mobile (`≤ 959px`), reflowed both `/play` and `/visualize/play` into a **zero-scroll single-screen layout** (`844/844` on `390×844` and `640/640` on `360×640`) with a compact top row, flush turn bar, square board, single action bar, and bottom peek strip (`▲ Moves` / `▲ Details`) opening an **opaque slide-up drawer**.
  - Simplified the mobile top nav bar (`≤ 900px`) to the `♞` brand mark on the left and **Home** icon on the top right (resolving `360px` rating-chip clipping).
  - Replaced mobile `←` back and `✕` close Unicode glyphs with crisp centered `16×16` inline SVGs and locked the mobile header row (`←`, title, count, timer, `≡`, `⚙`) onto one exact horizontal midline.
- **Cleaner metadata, unified `Moves` tables & popover menus** (`app/static/js/play.js`, `app/static/js/visualize.js`, `app/static/css/base.css`, `app/static/css/themes/pastel.css`):
  - Removed oval rating/tag pills in favor of plain inline muted text (`Rating 1255 · Pin`, dropping the `◆` symbol and honoring hidden-pack visibility rules) and moved `⇅ Flip` beside the timer.
  - Fixed duplicate rows in `/play`'s **`MOVES`** table by storing one ply per `history` entry, paired standard numbered rows from the starting FEN turn/move number, converted revealed `/api/solution` UCI steps to SAN via `chess.js`, and hid the redundant `You: …` pill.
  - Merged Visualize's three redundant move boxes (`SEQUENCE TO VISUALIZE`, `GAME HISTORY`, `TACTIC`) into **one unified clickable `MOVES` table** with a subtle `Lead-in` vs **`Tactic`** legend/tint, added an inline **`[Frozen | Blindfold]`** segmented toggle, and replaced the duplicate instruction boxes with **one honest mode-aware line** (2D click-to-move vs 3D click-or-drag, updating live on toggle).
  - Unified `#play-menu`, `#play-settings-menu`, `#v-menu`, and `#v-settings-menu` popovers into consistent flat `36px` menu rows with clean header labels and dividers.
- **3D board default `walnut` & 4-sided coordinate fix** (`app/static/js/settings.js`, `app/static/js/board3d.js`, `app/templates/settings.html`):
  - Changed the default 3D piece set from `staunton` to **`walnut`**.
  - Updated `makeCoordVariant()` to draw files (`a–h`) on **both top & bottom** borders and ranks (`1–8`) on **both left & right** borders, and fixed the Black-orientation label bug where `flip=true` reversed label arrays even though the board mesh stays fixed in world space.
- **Tests updated:** updated `tests/browser/test_e2e_matrix.py` (expect `Rating `, flush turn banner width, `#play-panel #flip-btn` and `#play-moves-list`) and `tests/browser/test_visualize.py` (click `.v-mode-btn`, lowercase `1 ply` / `7 plies`).

### Quiet edge-to-edge play & Visualize redesign (`uiux-developments`)

- **Edge-to-edge 3-column layout on `/play` and `/visualize/play`** (`app/templates/play.html`, `app/templates/visualize.html`, `app/static/css/base.css`):
  - Removed the `1180px` `.wrap` / `1520px` play width caps so the **left rail** (`← Back`, title, stacked count, rating, motif tag) and **right rail** (`timer`, icon controls, feedback, notes) sit flush at the viewport edges in both normal and fullscreen modes, expanding the center board column.
  - Turned the turn banner into a clean navigator: `← Prev` on the left, turn label centered, `Skip →` / `Next →` on the right (plus atomic move-pair wrapping on row 2 for Visualize).
  - Consolidated solve actions and replay controls into **one single toolbar row** below the board (`Hint · Solution | ⏮ ◀ ▶ ⏭ | Clear arrows` on `/play`; `Reveal 1 ply · Reveal position · Solution | ⏮ ◀ ▶ ⏭ | ? How to` on `/visualize/play`), removing the redundant lower panel box.
  - Split icon controls cleanly into **Full screen (`⛶`)**, **Set menu (`≡`: deck badge, filter, run state, restart, Browse set, jump `# / Go`, Analyze `↗`)**, and **Settings (`⚙`: 2D/3D board, Flip board, Sound)** with flush-right stacking above the board.
  - Tightened mobile (`≤ 600px`) into a clean 2-row header with zero horizontal overflow.
- **Restored puzzle rating & motif tag display on `/play`** (`app/static/js/play.js`):
  - `#play-rating` (`◆ 1000`) and `#play-tag` (e.g. `Deflection`, `Defensive move`) render on separate lines in the left rail while respecting pack visibility rules (`p1_mixed`, `p3_1`–`p3_3`, and untried `pre` stay hidden).
  - Fixed static-mode `syncPlayHeader()` so the sidebar active link (e.g. **Learning** on `p1_tagged`) and `#deck-badge` (`TAGGED CHECK`) update cleanly on client-routed `/play` pages.
  - Hidden orphaned `#last-move` pill while empty (`"—"`), keeping move nav centered.
- **Visualize direct drag, golden-yellow preview arrow & clear callout** (`app/static/js/board3d.js`, `app/static/js/board_utils.js`, `app/static/js/visualize/board.js`, `app/static/js/visualize.js`, `app/static/css/training.css`):
  - Dragging directly square → square now works on 3D Visualize boards (even on empty squares and in Blindfold) without spinning the camera; dragging outside the board orbits.
  - Clicking a start square and hovering (or dragging in 3D) draws a live **golden-yellow preview arrow** in both 2D and 3D.
  - Added `notationMoves()` for atomic full-move chunks inside Visualize's `.turn-after` banner so long lines (`7–12` plies) never split move numbers from SAN.
  - Replaced the small left-rail instruction paragraph with a highlighted gold right-rail callout (**`Click or drag start → end square`**) and live selection feedback (`From e5 → click destination square`).
- **UI/UX copy & formatting polish**:
  - Updated `/analysis` labels (`Progress`, `All packs (P2–P3)`, `Strict 1200–2300 (100k)`), split the long `3D board` checkbox label in `/settings`, replaced hardcoded `"3,302 curated puzzles"` in `/admin` with dynamic formatted counts, updated empty rating-history copy and added comma formatting in `dashboard.js`, and added `/tmp/` to `.gitignore`.
- **Verification & test hardening** (`tests/browser/_helpers.py`, `tests/browser/test_browser_smoke.py`, `tests/browser/test_board3d.py`, `tests/browser/test_e2e_matrix.py`, `tests/browser/test_runs.py`, `tests/browser/test_visualize.py`):
  - Added `test_quiet_play_layout_menus_rating_and_single_row_next` (including `elementFromPoint` dropdown stacking checks), increased `serve_static()` `ThreadingHTTPServer.request_queue_size` to `64` for Windows concurrency, updated smoke test assertion to `#turn-bar #next-btn`, and made `test_3d_board_loads_assets_and_accepts_move` read active `resume_at` deterministically. All **79 tests** pass (**31** core + **48** Chromium browser E2E).

### Extended E2E tests, `dev`/`main`-only CI & JS reliability fixes

- **Fixed 3D move crash (`app/static/js/board3d.js`):** `_attemptMove()` called `this.moveInputHandler(...)` for `moveInputFinished` after `validateMoveInput` synchronously called `disableMoveInput()` (`null`). It now captures the handler locally before invoking it, fixing `TypeError: this.moveInputHandler is not a function` on 3D moves.
- **Single JS source of truth for pack rules (`app/static/js/packs.js`):** consolidated `LEGACY_PACK_MAP`, `PACK_TITLES`, `PACK_CODES`, `SET_PACKS`, `ALL_PACKS`, `THEMES_VISIBLE`, `RATING_HIDDEN`, `REVEAL_WHEN_TRIED`, `K_FACTOR`, `START_RATING`, `normalizePack()`, and `setLabel()` across `backend.js`, `play.js` (fixing missing `pv_1` in `SET_PACKS`), and `dashboard.js`. Added `test_js_packs_matches_python_packs` in `tests/test_core.py` to prevent Python↔JS drift.
- **Lazy IndexedDB store guard (`app/static/js/backend.js`):** added `ensureStores(...)` so async static API handlers (`findPuzzle`, `recordCompletion`, `markPhase1Example`, `clientPackSets`, `handleStaticDeck`, `/api/puzzle/`) load missing stores on demand instead of crashing with `Cannot read properties of undefined`.
- **Expanded browser E2E matrix (`tests/browser/_helpers.py`, `tests/browser/test_e2e_matrix.py`):** added strict `pageerror` / `console.error` / HTTP `>= 400` guards across a full route crawl (FastAPI + static `/tactics`), static 2D solve & IndexedDB persistence (wrong-move retry → `failed`, clean solve → `solved`), local/static 3D board asset checks + real pointer-click Mate in 1 solving + strict 2D learning lock, and mobile (`390×844`) viewport checks.
- **CI trigger policy (`.github/workflows/tests.yml`):** added a `browser-e2e` job (with Playwright Chromium caching) that runs **only** on `push` to `main`/`dev`, `pull_request` targeting `main`/`dev`, and `workflow_dispatch`. Normal local development only needs `python -m pytest -q`.

### Opt-in 3D chess board (`Three.js` + CC0/MIT piece sets)

- **Added lazy-loaded WebGL 3D board across all trainers** (`app/static/js/board3d.js`, integrated via `Board3DProxy` inside `createBoard()` in `app/static/js/board_utils.js`). Zero bytes are fetched in default **2D** mode, and no new Python/Node runtime dependencies or build step are required.
- **Default 2D, persistent 3D, learning stays strictly 2D.** Fresh browsers start in 2D; toggling **3D board** on `/play`, `/visualize/play`, or `/settings` persists `board3d: true` in `localStorage` so every non-learning trainer opens in 3D automatically. Learning chapters (`/phase1/<track>`), `/admin/phase1`, and the side-by-side Visualize tutorial (`visualize_demo.js`) stay locked to 2D (`force2d: true`).
- **2 board themes & 3 selectable piece sets in Settings:**
  - **Board themes (`board3dTheme`):** **Classic Wood** (mottled maple & dark walnut veneer with figured burl frame, Greek-key corner inlays, and inlaid coordinates) and **Tournament Green** (sage-cream & deep forest-green squares with matching slate-forest frame and backdrop).
  - **Piece sets (`pieces3d`):** **Classic Staunton · Wood** (`staunton`, MIT, `1.0 MB`), **Boxwood & Walnut · Inlay** (`walnut`, CC0, `1.5 MB` — dead unused LOD vertices stripped from `7.0 MB`), and **Art Deco · Ivory & Onyx** (`deco`, CC0, `2.8 MB`). All assets vendored locally under `app/static/vendor/` with notices in `THIRD_PARTY_NOTICES.md`.
- **Natural matte-satin lighting & controls:**
  - Soft balanced studio lighting with ~10% oil-rubbed polish so both White and Black perspectives stay legible without glare.
  - **Left-click on any piece** moves/drags (keeps orbit locked even during the brief checking/reply window so rapid holds never spin the board); **left-click drag on empty squares/off-board** orbits; **scroll** zooms.
  - **Right-click annotations** matching 2D (`Shift` red, `Alt`/`Cmd` blue, `Shift+Alt` orange, plain green) draw bold, darker 3D arrows with live drag previews and toggle circle ring markers on single right-click.
  - **Capture helper rings** (`marker-bevel`) wrap occupied/capture target squares while empty legal targets show `marker-dot`, matching 2D `Markers.js`.
- **Camera presets & `My View ▾` dropdown:** compact top-right HUD (`3D | Top | Low | My View ▾`) lets you **Save current** / **Load saved** custom view in `localStorage` (`ctp.board3d.customView`, mirrored automatically by side). Flipping the board preserves the current zoom, tilt, and relative horizontal angle.
- **Fixed last move rendering on solve in 3D:** `play.js` now always updates and animates `v.fen_after` on `/play` in 3D mode even when `previewFen === v.fen_after` before showing `"Solved!"`.
- **Tests:** added `tests/browser/test_board3d.py` covering default 2D, sticky 3D, strict 2D learning chapters, Settings options & asset loading, left-drag orbit, `My View ▾` save/load/flip persistence, capture markers, arrows/circles, and `setPosition` on solve. Full suite passes (**30** core + **40** Chromium browser tests).

## 2026-12-25

### Visualize live move banner

- **Continuous live-updating turn banner on `/visualize/play`.** The banner
  above the board now keeps the full sequence in one centered line
  (`lead-in` moves + highlighted `.turn-after-played` pill for newly played
  moves and opponent replies) so mobile users never have to scroll below the
  board during multi-move tactics.
- **Removed duplicate move boxes during active play.** Hidden the redundant
  `Game history` and `Moves played` cards in the side panel while studying and
  solving; they appear only in post-solve review once the banner switches to
  step replay.

### Hotfix: Visualize static-mode `puzzle_state` crash

- **Fixed `Cannot read properties of undefined (reading 'find')` on GitHub Pages when recording moves/reveals/solutions in Visualize (`V.0` / `V.1`).** `app/static/js/backend.js` only loaded the `puzzle_state` IndexedDB store when `#trainer` was present, so `visualize.html` (`class="trainer"`, `data-page="visualize"`) left `data.tables.puzzle_state` undefined during `findPuzzle()` and `recordCompletion()`. Added `document.getElementById("visualize-payload")` to the `puzzle_state` store check and added a static + local regression test in `tests/browser/test_visualize.py` (`pv_0` Mate in 2).

### UI overhaul, Visualize tutorial & README consolidation

- **Separate hub → subpage navigation for Phase 3 and Visualize.**
  - `/phase3` now displays only the 3 stage cards (`3.1`, `3.2`, `3.3`), and
    `/phase3/1`–`3` are standalone pages (`phase3_sets.html`) with a
    `← Apply the Concepts` back link and no repeated 3-card switcher above sets.
  - `/visualize` now displays only the 3 stage cards linking to dedicated
    `/visualize/0`, `/visualize/1`, and `/visualize/2` subpages
    (`visualize_stage.html`), emitted in both FastAPI and static GitHub Pages
    builds. Back links from `/visualize/play` return directly to the stage.
- **Direct solving & cleaner Visualize/Play UX.**
  - Removed the **Start solving** button: click directly on the board to solve
    (Blindfold hides pieces on the first click). The timer stays at `0:00` until
    first click and ticks every **1 second** (checkpoints stay every 5s).
  - Removed duplicate ply badges/labels on Visualize (`#depth-badge`, `· Xp` in
    the jump dropdown, and `Game history` box on `0`-ply live boards).
  - Added a mode-aware instruction under the Visualize title visible above the
    fold on mobile, and a centered **`White/Black to play AFTER`** turn banner
    showing the lead-in moves on the second line.
  - Moved run/action controls (`Run ...`, restarts, `Browse set`, `Analyze ↗`,
    `Flip board`, `Sound`) directly beneath the right panel on both `/play`
    and `/visualize/play`.
  - Added the **`Analyze ↗`** menu to `/visualize/play` (position without
    lead-in moves, and Lichess-with-moves including lead-in up to—never
    including—the solution).
  - Trimmed the verbose Play `.help` text down to the concise arrow shortcut
    hint (`Right-click drag (+ Shift/Alt) for arrows · C to clear.`).
- **Interactive 2-board Visualize tutorial (`visualize_demo.js`).** Added a
  guided, playable 2-ply Mate in 2 tutorial (`40. Rd1 Rac2` →
  `41. f6+ Kh8 42. Rd8#`) in an enlarged modal (`? How to` beside the prompt)
  and as a collapsed disclosure on `/visualize`, with live actual board on the
  left, clickable frozen board on the right, pulsing yellow targets, and
  teaching feedback if clicking `c1` instead of empty `d1`.
- **Smooth Phase V ply schedules starting at `1`.** Updated `PV_0_PLIES` to
  `(1, 1, 2, 2, 3)` (`1–3 plies`) and `PV_1_PLIES` to
  `(1, 1, 2, 2, 3, 4, 5, 6, 7)` (`1–7 plies`) across `tactics/config.py`,
  `data/packs/phase_v_0.json` (50), `data/packs/phase_v_1.json` (324), and UI
  labels (reusing existing verified Lichess histories).
- **Consolidated documentation.** Merged `README.md`, `TRAINING_README.md`, and
  `VisualizeReadme.md` into a single `README.md` and removed the two extra
  README files.
- **Verification.** Updated `test_visualize_data.py`, `test_visualize.py`, and
  `test_runs.py`; all **67** core + Chromium browser tests pass across FastAPI
  and static subpath builds.

### Phase V · Visualize

- **Added Phase V (`V.0`, `V.1`, and `V.2 TBD`) behind the `visualize` feature switch** (`visualize = true` on `feature/visualize`; override with `CTART_FEATURES=visualize=off`). Accessible from both the sidebar (**Visualize**) and Home (**Try visualization** beside Mistake Notebook and Progress).
  - **V.0 · Trial (`pv_0`):** 50 fresh unique puzzles (first 10 motifs × 5, ratings `1000–1500`), motif tags displayed, ply depth climbs `0, 1, 2, 2, 3` inside each theme. Unrated.
  - **V.1 · Elementary (`pv_1`):** 324 fresh unique puzzles across all 9 rating bands (`1200–1300` … `2000–2100`, 4 shuffled sets of 9 per band). Inside every set, depth climbs `0–8` plies before the asked move. A free **Show tag** button reveals the motif on demand; redundant per-set and in-trainer ratings are omitted. Unrated.
  - **V.2 · Advanced:** TBD (deferred until V.0 and V.1 are playtested).
  - **Prototype (65 Phase 1 Learning examples):** kept in local `dev` only (`/visualize/play?pack=proto`) and excluded from static GitHub Pages (`main`) builds.
- **Verified Lichess lead-in histories (`scripts/build_phase_v.py`, `tactics/visualize.py`).** Generalized `extract_history()` from hardcoded `6` plies to configurable `0–8` plies and sampled 374 unique puzzles from `data/candidates.db` (zero ID or normalised-FEN overlap with Phases 1–3 and Pre-alignment). Verified histories live in `data/visualize_phase_v.json`.
- **Shared runs, zero DB schema changes.** V.0 and V.1 reuse v2 `puzzle_state` and `collections` (`pv_0:<track>`, `pv_1:<set>`), keeping one shared run across Frozen board and Blindfold modes in both SQLite and IndexedDB. `VisualizeSession` now supports `depth = 0` directly on the live board.
- **Unified hub card layout & Learning spacing fix.** Home, Learning (`/phase1`), Apply (`/phase3/*`), and Visualize (`/visualize`) now share the same `.tr-path` card switcher format, and fixed `.tr-path h3` negative top margin colliding with `STAGE 1.2` / `STAGE 1.3` kickers on Learning.
- **Mistake Notebook fixes for Phase V.** Fixed `localeCompare` crash caused by missing `pv_0`/`pv_1` entries in `dashboard.js` (`codes`), preserved Visualize failure history in the Notebook, marked Notebook replay of Visualize failures as **TBD**, and excluded `pv_0`/`pv_1` from general non-Visualize mistake drills in both FastAPI (`deck.py`) and static Pages (`backend.js`).
- **Verification.** Expanded tests (`test_visualize_data.py`, `test_visualize.py`, `test_core.py`, `test_runs.py`): 67 core + Chromium browser tests pass across FastAPI and static subpath builds.

### Progress upgrade

- **Back up before upgrading.** Export progress in Settings while still on the
  old version if possible. The first launch migrates local SQLite or browser
  progress to v2. The local app also saves a separate backup of a standard v1
  database. Older releases cannot open the upgraded database.
- GitHub Pages now stores progress in IndexedDB. Local and browser versions
  exchange the same v2 JSON backup. Import replaces current progress.
  Settings reminds you to export again after 30 days.
- Migration keeps known puzzle results, Elo, training time and lesson progress.
  It leaves missing times unknown and does not infer runs from old visits.

### Training and review

- Added independent, resumable runs for drills, tracks and sets. Skip a puzzle,
  jump ahead or come back later. Each puzzle scores once per run. Replays leave
  the run score unchanged, and only the first lifetime result affects Elo.
- Added active-time checkpoints and automatic pausing in hidden tabs. Average
  solve time includes only clean responses. Failed visits still count toward
  run completion and total training time.
- Mixed Ladder and Final Practice Test count the first completion of each set
  in an overall cycle. Partial sets show provisional progress. Start later
  cycles manually and replay individual sets independently.
- Replaced scheduled reviews with a **Mistake Notebook** grouped by phase or
  motif. Practice a shuffled selection or follow a **to fix** link. Two
  consecutive clean solves clear a mistake. A later failure reopens it.
- Added four trial sets of nine puzzles with increasing difficulty. Trial
  play and resets leave regular training records untouched.

### Navigation and analytics

- Home puts **Your training path** first, with Notebook and Progress shortcuts.
  **Continue training** highlights the most recent unfinished collection and
  shows at most one per subphase. **Try the trainer** expands below it.
- Learning and Practice now show aligned progress, clean solve time, accuracy
  and contextual actions. Apply groups sets in expandable ranges of 20.
- **Progress** replaces Stats at `/stats`. Four views cover the overview,
  phases and sets, motifs, and accuracy and speed by puzzle rating.
  Run history retains the first three and latest four summaries plus personal bests.
- Added browser regression coverage for local FastAPI and static subpath
  builds, including migration, backup exchange, review filters and mobile navigation.

## 2026-12-10

- **Phase 3.2 and 3.3 set sizes.** Each phase starts with a 3-puzzle Starter
  Set followed by 122 sets of 9. All 1,101 puzzles in each phase keep their
  existing order.

## 2026-12-05

### Publishing Admin edits to packs (`bake_admin`)

- **Bake Admin swaps, custom FENs & notes into packs (`tactics/bake_admin.py`, `scripts/bake_admin.py`).**
  Added a **Publish edit(s) to packs** button on `/admin` (`POST /api/admin/publish`)
  and `python -m scripts.bake_admin` CLI. It materialises local `data/admin.json`
  swaps, custom FEN puzzles, and before/after notes directly into the committed
  `data/packs/*.json` files so pushing `dev` → `main` publishes them to GitHub Pages.
- **Baked note fallback (`admin_state.note_for`).** Runtime API, completion
  responses, Admin viewer, and `build_static` now read `note_before`/`note_after`
  embedded in pack JSON whenever no local `data/admin.json` override is set.

### Refined Phase 1 learning sets (50 & 100 puzzles)

- **Targeted endgame & zugzwang/quiet balance (`tactics/phase0.py`, `scripts/build_phase0.py --refine`).**
  - Capped `zugzwang_quiet` to `2` in `phase1_tagged.json` (50) and `3` in
    `phase1_mixed.json` (100), excluding accidental `zugzwang`/`quietMove` tags
    from other tracks and reallocating freed slots to core tactical motifs.
  - Deprioritised non-checkmate `endgame` positions down to `16 / 50` (7 checkmate
    endgames preserved) and `30 / 100` (14 checkmate endgames preserved), replacing
    only those slots with closest-rating, normalised-FEN-unique middlegame/opening
    puzzles from `candidates.db` (`8` replaced in the 50-set, `19` in the 100-set).

### Phase 1–3 structure, Phase 3.1–3.3 sets & footer Pre-alignment

- **Three-phase organisation (`1.1–1.3`, `2.1`, `3.1–3.3`).** Renamed the main
  curriculum across UI, routes, pack IDs, templates, JS, and docs:
  - **Phase 1 · Learning** (`/phase1`): `1.1` Motif Chapters (`p1_learn`), `1.2` Tagged Check (`p1_tagged`), `1.3` Untagged Test (`p1_mixed`).
  - **Phase 2 · Practice** (`/phase2`): `2.1` Thematic Practice (`p2_1`).
  - **Phase 3 · Apply the Concepts** (`/phase3`): `3.1` Daily Mixed Sets (`p3_1`), `3.2` Mixed Ladder (`p3_2`), `3.3` Final Practice Test (`p3_3`).
  - Legacy URLs (`/phase0*`, `/part1`) redirect cleanly, and SQLite / JSON imports / static `localStorage` automatically migrate legacy pack IDs (`p0_*`, `p1`, `p2`, `p3`) without losing saved progress.
- **Pre-alignment moved to sidebar footer.** Still disabled by default via `features.toml` (`prealignment = false`); when enabled locally, its link sits in the sidebar footer so the Home page cleanly showcases Phases 1–3.
- **Phase 3.1 (`p3_1`) built from the 400k candidate pool (`candidates.db`).**
  1,101 fresh puzzles filtered strictly to the 13 tracks + subtags (`PART1_TRACKS`),
  arranged into **180 daily sets** of randomly 5, 6, or 7 puzzles each. Every set
  climbs across `1200–2500` (`1200–1400`, `1400–1600`, `1600–1900`, `1900–2300`,
  `2300–2500`, duplicating 1–2 middle bands for 6/7-puzzle sets). Themes stay
  hidden while ratings are visible.
- **Phase 3.2 (`p3_2`) & 3.3 (`p3_3`) arranged into 51 mini-ladders.** Preserved
  the exact existing 1,101 puzzles from `part2.json` and `part3.json` (no
  rebuild) and arranged each into **51 sets** (`5×10, 10×20, 25×10, 50×10, 101×1`),
  with each set ascending from lowest to highest rating (`1500–2400` in 3.2,
  `1700–2700` in 3.3).

- **Clean UI & Phase 3 set layout.** Simplified sidebar nav (`Home`, `Learning`,
  `Practice`, `Apply`), Home cards (`13 chapters and drills`, `1000 puzzles · 13 tracks`,
  `3000+ puzzles`), `/phase3` cards, and the Play header (`SET N`, `Set N of total · count puzzles`)
  without numeric prefixes, rating ranges, or hidden-status clutter.
  `/phase3/2` and `/phase3/3` group sets cleanly under *Set of 5s*, *Set of 10s*,
  *Set of 25s*, *Set of 50s*, and *Set of 101* with highlighted `Set N` titles.
- **Fixes for Review, Admin filters & replaced-puzzle progress.**
  - Updated `views.review_rows()` so `/review` renders logged mistakes and solved rows without crashing (`puzzle_id`, `themes`, `track_label`, `wrong_moves`, `best_time_ms`, `last_seen_at`).
  - Updated `/admin/puzzles` to accept empty form strings (`pack=""`, `rating_min=""`, `rating_max=""`), added a `← Browser` link that preserves filters/page, and included `&set=` on Admin's *Play this puzzle* link.
  - Filtered server (`dashboard.py`, `deck.py`, `pages.py`) and static client (`backend.js`, `meta.json` `active_ids`) progress/review counts to currently active puzzles so swapping or replacing a puzzle never inflates `solved > total` or leaves ghost due/mistake items, while preserving earned Elo and attempt history.

### Test suite cleanup & optional Playwright smoke tests

- **Streamlined core suite (`tests/test_core.py`).** Replaced the 39-file,
  400-test coverage suite (`tests/unit/`, `tests/integration/`, `tests/e2e/`)
  with 22 core functional tests covering pages & legacy redirects, feature-switch
  gating, pack & Phase 3 set rules, move validation & alternative checkmates,
  analysis links, Elo/SRS & SQLite migration, live gameplay (wrong move, hint,
  multi-move reply, reveal, deck filters, Phase 1 example), export/reset/import,
  Admin filters/swaps/Phase 1 lessons, and the static build.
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
