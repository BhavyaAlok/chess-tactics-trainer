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

Implemented on the live `/play` page. Not pushed. Visualize play still uses the older two-column layout.

Current play layout:

- Header: Back, title, puzzle count, timer, Full screen, Settings.
- Turn banner above the board.
- Larger board, with feedback directly under it.
- Hint, Solution, and Skip under the feedback, then move navigation.
- Prompt and Prev / Browse set / jump remain under that, so a puzzle can still be reached without opening Settings.
- Theme tags, mate chips, move pips, and session solved/failed counts are hidden while solving.

## UI UX changelog

### Quiet header

- Moved the timer out of the side panel and into the header.
- Hid the long subtitle during normal solving. It still appears for trial and mistake-review runs.
- Stopped repeating `Mate in 2` as a panel title and a mate chip when the page title already says it.
- Hid the rating chip on the play panel. Rating stays in the sidebar.

### Settings and full screen

- Added a Settings menu for deck badge, filter, run state, Restart run, Browse set, Analyze, 3D board, Flip board, and Sound.
- Added Full screen. It hides the sidebar and the lower panel, and gives the board more room.
- Escape closes Settings or leaves full screen.

### Board first

- Moved Hint, Solution, Skip, and Next under the board.
- Removed the side column so the board can grow into that space.
- Sized the board from the window height so Hint, Solution, Skip, and move navigation stay on screen.
- Kept 2D and 3D as separate layouts. 3D uses the wider board frame.

### Less clutter while solving

- Hid Lichess theme tags such as `endgame`, `mate`, and `short` on the play screen.
- Hid the duplicate puzzle heading, progress bar, move pips, and solved/failed counters.
- Moved feedback under the board so a wrong move or hint is visible without looking at a side panel.
- Kept Prev, Browse set, and jump-to-number under the board. Browse set is also in Settings.

### Mockups

- `mockups/play-screens.html` holds the earlier layout studies: quiet play, settings, browse grid, full screen, and mobile.
- Those mockups are sketches. The live page is the current implementation.

## Left for later

- Quiet the Visualize play screen in the same way.
- Decide whether Prev / Browse set / jump should stay under the board or move fully into Settings.
- Review this file and the live play screen, then adjust.
