# UI UX Changes

Working notes for the play-screen redesign on branch `uiux-developments`. This file is for review later. It is separate from `CHANGELOG.md`.

## Overall idea

The rest of the app can stay as it is. The playing screens had too many labels, buttons, and repeated titles competing with the board.

The direction is quieter play:

- The board is the main thing on the screen.
- The puzzle title appears once.
- Solve actions sit under the board: Hint, Solution, Skip.
- Secondary controls live in Settings: filter, browse, analyze, 3D, flip, sound, restart.
- Full screen hides the sidebar and the leftover side panel.
- 2D stays 2D. The 3D board is still the optional toggle.
- Visualize play was left for later. This pass is the tactics play screen.

## Where we are

Implemented on both `/play` and `/visualize/play` on branch `uiux-developments` and verified across **31** core + **48** Chromium browser tests.

Current edge-to-edge 3-column layout:

- **Left rail:** `← Back`, title (once), count, rating (on its own line when pack shows ratings), and motif tag (on its own line when pack shows tags).
- **Turn banner:** `← Prev` | centered turn label | `Skip →` (swaps to `Next →` on solve/fail). On Visualize, lead-in moves render on row 2 as atomic non-splitting full-move chunks.
- **Board + single toolbar row:** `Hint · Solution | ⏮ ◀ ▶ ⏭ | Clear arrows` on `/play`; `Reveal 1 ply · Reveal position · Solution | ⏮ ◀ ▶ ⏭ | ? How to` on `/visualize/play`.
- **Right rail:** timer, icon buttons (`⛶` Full screen, `≡` Set menu, `⚙` Settings), right-rail status stack (feedback, last move once played, admin notes). Visualize adds a bold gold **`Click or drag start → end square`** callout.
- **Visualize 3D drag + yellow preview arrow:** dragging square → square makes a move even on empty/blindfold squares (drag outside the board to orbit), and click-then-hover shows a live golden-yellow preview arrow in both 2D and 3D.

## Left for later

- Extend the 3D board framing to a wider panoramic view.
- Fix the pre-existing 3D board coordinate-texture orientation when Black is at the bottom.
- Optional orbit-lock toggle, ghost drag ring, or SAN quick-entry on Visualize.
- Resolve the `4,892` vs `4,518` Phase V coverage denominator display in `/stats` (functional change, deferred from this UI/UX branch).
