# Visualize (Phase V)

Practice calculating from an earlier game position. Read the next 0–8 plies,
imagine the resulting position and solve the tactic without seeing it.

- **Current branch status (`feature/visualize`):** Working prototype covering the
  65 Phase 1 Learning examples (2–6 plies, unrecorded).
- **Next milestone (standardizing for `dev`/`main`):** **Phase V** (`V.0`,
  `V.1`, and `V.2 TBD`) specified below.

---

## Phase V specification (target for `dev`/`main`)

### Subphases

| Subphase | Purpose | Count | Rating | Tags | Ply offsets (before asked move) |
| --- | --- | ---: | --- | --- | --- |
| **V.0** | Understanding Visualization / Trial | 50 (10 themes × 5) | 1000–1500 | Shown by default | `[0, 1, 2, 2, 3]` per theme |
| **V.1** | Elementary Problems | 324 (9 bands × 4 sets × 9) | 1200–2100 | Hidden; **Show tag** button reveals category | `[0, 1, 2, 3, 4, 5, 6, 7, 8]` per set |
| **V.2** | TBD | — | — | — | Deferred (too complex for now) |

### Ply offset definition

Consistent with the prototype, each ply is one player's half-move, counting backward from the puzzle's solving position (`start_fen`):

- **`0` plies before:** Show `start_fen` directly on the live board (normal tactic; 0 moves to visualize).
- **`1` ply before:** Show `puzzle["fen"]` (before the opponent's setup move) and list the 1 setup move in notation.
- **`k` plies before (`2–8`):** Show the board `k` half-moves earlier and list all `k` moves (including the opponent's setup move) ending at `start_fen`.

### V.0 — Understanding Visualization / Trial

- **Themes (first 10 chapters from `PART1_TRACKS`):**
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
- **Structure:** 5 problems per theme (**50 total**).
- **Ratings:** `1000–1500` (sample from `data/candidates.db`, since `clearance_interference` in Phase 2 starts at 1500).
- **Visibility:** Theme/category tag **displayed** during solving.
- **Ply progression within each theme:** `0, 1, 2, 2, 3` plies before the asked move.

### V.1 — Elementary Problems

- **Rating bands (9 bands × 4 sets = 36 sets, 9 puzzles/set = 324 total):**
  - `1200–1300` (4 sets × 9 = 36)
  - `1300–1400` (4 sets × 9 = 36)
  - `1400–1500` (4 sets × 9 = 36)
  - `1500–1600` (4 sets × 9 = 36)
  - `1600–1700` (4 sets × 9 = 36)
  - `1700–1800` (4 sets × 9 = 36)
  - `1800–1900` (4 sets × 9 = 36)
  - `1900–2000` (4 sets × 9 = 36)
  - `2000–2100` (4 sets × 9 = 36)
- **Ordering inside each set:** **Randomly shuffled** (not sorted by increasing rating).
- **Ply progression inside each set (positions 1–9):**
  - Puzzle 1: `0` plies before
  - Puzzle 2: `1` ply before
  - Puzzle 3: `2` plies before
  - Puzzle 4: `3` plies before
  - Puzzle 5: `4` plies before
  - Puzzle 6: `5` plies before
  - Puzzle 7: `6` plies before
  - Puzzle 8: `7` plies before
  - Puzzle 9: `8` plies before
- **Tag reveal:** Hidden by default. Clicking **Show tag** reveals the category/motif you are looking for (e.g., pin, mate, trapped piece).
- **Uniqueness:** Sample from `data/candidates.db`, excluding all existing Phase 1–3 and Pre-alignment puzzles by Lichess puzzle ID and normalised FEN, and requiring source games with at least `8` plies before the tactic (`ply >= 8`).

### V.2 — TBD

Deferred until V.0 and V.1 are playtested and stabilized.

### Implementation status (`feature/visualize`)

- [x] Generalized `tactics/visualize.py` (`extract_history`) from 6 plies to `0–8` plies and `VisualizeSession` to support `depth = 0` on the live board.
- [x] Built `data/packs/phase_v_0.json` (50), `data/packs/phase_v_1.json` (324), and `data/visualize_phase_v.json` (374 verified Lichess histories) via `scripts/build_phase_v.py` (unique against all 4,578 existing puzzles).
- [x] Registered `pv_0` / `pv_1` as unrated packs in SQLite and IndexedDB with shared runs across Frozen board and Blindfold (no DB schema migration).
- [x] Built the `/visualize` hub using the same `.tr-path` card switcher format as Home, Learning, and Apply, with redundant per-row/per-set ratings removed.
- [x] Added **Try visualization** on Home beside Mistake Notebook and Progress while keeping **Visualize** in the sidebar.
- [x] Kept the 65-example Prototype strictly in `dev` (excluded from static GitHub Pages / `main` builds).
- [x] Preserved Visualize failure history in Mistake Notebook, fixed the `localeCompare` crash, and marked Notebook replay of Visualize failures as **TBD** (excluded from normal non-visualize drills).
- [x] Added unit and Chromium browser coverage across FastAPI and static subpath builds.

### Locked decisions

1. **V.1 band range:** All **9 bands** (`1200–2100`): 9 × 4 sets × 9 puzzles = **324 puzzles**.
2. **Scoring & Elo:** Both V.0 and V.1 are **unrated** for now (no Elo changes).
3. **Frozen vs Blind tracking:** **Shared run** per theme/set (no DB schema migration needed; learners can switch between Frozen and Blindfold).
4. **Puzzle source & uniqueness:** **New unique puzzles** sampled from `data/candidates.db`, excluded from Phases 1–3 and Pre-alignment by Lichess ID and normalised FEN (zero `puzzle_state` collision).
5. **Assists & Mistake Notebook:** Wrong legal moves, **Reveal 1 ply**, **Reveal position**, and **Solution** record a failure once for that visit (matching the normal trainer's hint/solution rules). **Show tag** is a free learning aid. Visualize failure history is kept in the Mistake Notebook, with Visualize replay inside the Notebook marked **TBD**.
6. **Timer:** Untimed (active time is checkpointed like Phases 1–3; no countdown).
7. **Feature gate & navigation:** Controlled by `visualize` in `features.toml` (on by default on `feature/visualize`), linked from both the sidebar (**Visualize**) and Home (**Try visualization**). Prototype (`/visualize/play?pack=proto`) stays in `dev` only and is omitted from static/`main` builds.
8. **Rating visibility:** V.0 mentions `1000–1500` once in the intro (no per-row ranges). V.1 shows only band headers (`1200-1300` … `2000-2100`) with no per-set or post-solve ratings.

### What needs to change (implementation plan)

- **Progress DB schema (SQLite & IndexedDB):** **No schema migration required** if Phase V uses fresh puzzle IDs and reuses `puzzle_state` + revisioned `collections` keys (e.g. `pv_0:<theme>`, `pv_1:<band>:<set>`). A schema change (v2 → v3) is **only** needed if you want separate `puzzle_state` rows for Frozen vs Blindfold on the same puzzle ID, or extra columns like `assist_type` / `mode` / `depth` per puzzle.
- **Data pipeline (`tactics/visualize.py`, new `scripts/build_phase_v.py`):**
  - Generalize `extract_history(puzzle, game)` from hardcoded `6` plies to configurable `plies` (`0..8`).
  - Sample 50 V.0 + 324 V.1 unique puzzles from `data/candidates.db` (excluding Phases 1–3 + Pre-alignment by ID and normalised FEN, filtering/re-sampling until source games have enough lead-in plies: `>= 3` for V.0, `>= 8` for V.1).
  - Fetch/verify Lichess game histories once at build time and commit `data/packs/pv_0.json`, `data/packs/pv_1.json` (storing `depth`, `set`, `band`, `track`/tag metadata) plus verified lead-in histories (e.g. `data/visualize_pv.json` or embedded directly in the pack entries).
- **Domain, config & content loading:**
  - `tactics/config.py`: add Phase V pack paths, band ranges, ply schedules (`(0, 1, 2, 2, 3)` and `(0..8)`), and deterministic build seed.
  - `app/domain/packs.py`: register `PV_0 = "pv_0"` and `PV_1 = "pv_1"`, `is_rated`, `shows_themes`, and set labels.
  - `app/content/store.py`: load Phase V packs + verified histories and expose them to `deck.py` and `views.py`.
- **Services, routes & static parity:**
  - `app/services/deck.py` & `app/services/views.py`: build V.0 theme decks, V.1 band/set groups, and `training_catalog()` entries for `data/training.json`.
  - `app/routes/pages.py` (and `scripts/build_static.py`): render the Phase V hub (`/visualize` using `.training` / `training.css` like Phases 1–3, showing V.0, V.1 grouped sets, and V.2 TBD) and the Visualize play screen (`/visualize/play` or query params).
  - `app/static/js/backend.js` + `app/static/js/runs.js` + `app/static/js/dashboard.js`: mirror `pv_0`/`pv_1` keys, visibility rules, run scoring/resume, and dashboard cards so FastAPI and GitHub Pages behave identically.
- **Trainer UI & JS (`visualize.html`, `visualize.js`, `visualize/session.js`):**
  - Handle `depth = 0` cleanly (skip "Start solving" study step and show the live board immediately).
  - Add the **Show tag** button for V.1 (with category/motif display).
  - Connect attempt/hint/reveal/completion events to `training.js` / `runs.js` (if tracked) instead of leaving sessions unrecorded.
- **Tests:**
  - Unit/data tests verifying uniqueness vs Phases 1–3, exact rating bands, theme counts, ply schedules, shuffled V.1 sets, and full replay legality of every 0–8 ply history.
  - Browser tests covering V.0 (tags shown, 0–3 plies), V.1 (tags hidden until **Show tag**, 0–8 plies), `depth = 0`, resume/completion, and FastAPI/static parity.

---

## Prototype checklist (current branch)

- [x] Done — create `feature/visualize` from `dev` and record scope.
- [x] Done — retrieved all 65 games in one Lichess export and verified each setup move and both positions.
- [x] Done — built `data/visualize.json` with six plies for every example, covering all five depths.
- [x] Done — matched the trainer layout and added frozen and blindfold input.
- [x] Done — added depth selection, assisted reveals, replies and replay.
- [x] Done — verified local and static builds, controls and progress isolation.
- [x] Done — enabled Visualize by default on `feature/visualize`.
- [x] Done — separated single-puzzle rules, board input and history from Learning navigation.
- [x] Done — verified all 650 configurations without chapter metadata on both local and static builds.
- [ ] Future — decide whether to offer Visualize in other phases.
- [ ] Future — consider progression, separate scoring and spaced repetition after playtesting.

## Try it

Visualize is enabled by default on this branch. With the project environment
active, run the following from the repository root.

```powershell
python run.py
```

Open [Visualize](http://127.0.0.1:8000/visualize) or use the sidebar.
Static builds also include Visualize by default. Set `CTART_FEATURES=visualize=off`
to disable it temporarily.

Choose Frozen board or Blindfold and a depth (default 4 plies). Each ply is
one player's action. Study the position and notation, then press **Start solving**.
Click or tap two squares to move. Select the same square twice to cancel.
Use **Reveal 1 ply** to shorten the remaining history or **Reveal position**
to play on the live board. Restart, changing depth or changing mode resets the
attempt. Use the arrow keys or replay controls after completion.

Try example 6 at six plies to practice moving from a visibly empty square.
Chapter names and ratings appear after solving or revealing the solution.
Attempts are temporary and do not update Elo, review queues or Learning progress.

## Verification

- `python -m pytest -q` checks the feature switch and replays all 65 records.
- `python -m pytest -q -m browser` requires Playwright and Chromium. It checks
  both modes on FastAPI and a static subpath, including retries, replies,
  assists, replay, unchanged browser progress and absence of write requests.
- During prototype testing, a Chromium sweep entered the stored solutions
  through square events for all 65 × 5 × 2 configurations. All 650 completed.

## Design

Freeze the earlier board or hide its pieces when solving starts. Keep notation
visible and accept any two squares, including visibly empty origins. Validate
against the actual position. Show replies in notation, then replay the game
lead-in and puzzle line on completion. Keep normal training progress untouched.
Fetch games only during preparation. Ship verified history for offline use.

## Reusing Visualize

The Learning page is the only current integration. Other trainers can reuse
the following pieces without loading that page or its deck.

- `tactics/visualize.py` provides `extract_history(puzzle, game)` for build time.
  At runtime, `exercise(puzzle, history)` combines the verified history and
  canonical puzzle. The caller supplies the matching record by puzzle ID.
- `app/static/js/visualize/session.js` exports `VisualizeSession`. Pass
  `{fen, moves, solution}` and `{depth, mode}`. The FEN precedes the historical
  UCI moves, including setup. The UCI solution begins with the solver's move.
  The mode is `frozen` or `blind`. The session requires no chapter, rating or deck.
- `app/static/js/visualize/board.js` exports `mountVisualizeBoard`. Supply a
  board host, promotion dialog, session, settings and callbacks for attempts
  and replay frames. Call `render()` after starting or revealing moves and
  `destroy()` before switching exercises or returning to normal play.
- `app/static/js/visualize.js` owns this page's controls and navigation.
  A different host can handle `retry`, `continue` and `solved` results itself.
  The session never records progress. The host decides how to score attempts.

Other packs still need verified histories before they can offer this mode.
Keep the normal trainer available for puzzles without matching history.

## Data preparation

Run `python -m scripts.build_visualize` after changing the canonical Learning pack.
It posts the game IDs to the public Lichess games export API. To reuse a local
export, append `--games path/to/games.ndjson`. Each URL fragment identifies the
ply ending at the tactic. Replay the game to verify the FEN before and after
that ply and check its UCI move. Only write the pack once every game passes.
Store just the earlier FEN and six moves keyed by puzzle ID. The solution
comes from `phase1_learn.json`, independent of the player's continuation.
Local Admin swaps are excluded so histories always refer to the original games.
