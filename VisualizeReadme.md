# Visualize

Practice calculating from an earlier game position. Read the next 2–6 plies,
imagine the resulting position and solve the tactic without seeing it.
Use only the five examples in each of the 13 Phase 1 Learning chapters.
Keep chapter order and original ratings. Never substitute a different puzzle.

## Prototype checklist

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
