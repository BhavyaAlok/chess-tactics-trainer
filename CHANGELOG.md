# Changelog

Notable changes to Chess Tactics Player, newest first.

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
