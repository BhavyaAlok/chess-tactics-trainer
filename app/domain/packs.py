"""Pack identifiers and the rules that depend only on which pack a puzzle is in.

Everything that asks "may the learner see the rating/themes here?", "is this
pack rated?" or "what is this deck called?" lives here so routes, services and
tests share one definition.
"""
from __future__ import annotations

P0_TAGGED = "p0_tagged"
P0_MIXED = "p0_mixed"
# Lesson examples inside the Phase 0 chapters (5 per chapter). Not a playable
# pack: they are only reachable through their lesson page and the Admin.
LEARN = "p0_learn"
PRE = "pre"
P1 = "p1"
P2 = "p2"
P3 = "p3"

CURRICULUM_PACKS = (P1, P2, P3)
PHASE0_PACKS = (P0_TAGGED, P0_MIXED)
# Packs counted in the sidebar/dashboard totals, in display order.
TRAINING_PACKS = (PRE, *CURRICULUM_PACKS)

# Review lists mix puzzles from every pack; they are shown after a puzzle was
# attempted, so they behave like a pack that reveals everything.
MIXED_VIEW = "mixed"
REVIEW_MODES = ("mistakes", "due", "solved")

# Which field orders puzzles inside each pack. Pre-alignment is ordered by
# (set_index, set_position) instead, see ``PackStore.ordered``.
ORDER_FIELD = {
    P1: "curriculum_index",
    P2: "ladder_index",
    P0_TAGGED: "ladder_index",
    P3: "deck_index",
    P0_MIXED: "deck_index",
}

_THEMES_VISIBLE = frozenset({P1, P0_TAGGED, MIXED_VIEW})
_RATING_HIDDEN = frozenset({P3, P0_MIXED, PRE})
# Packs whose rating and tags stay hidden until the learner has tried a puzzle
# (they are shown again whenever that puzzle is revisited).
_REVEAL_WHEN_TRIED = frozenset({PRE})

PACK_TITLES = {
    P0_TAGGED: "Phase 0 · Tagged check",
    P0_MIXED: "Phase 0 · Untagged test",
    LEARN: "Phase 0 · Lesson example",
    PRE: "Pre-alignment",
    P1: "Part 1 — Categorised tactics",
    P2: "Part 2 — Mixed ladder",
    P3: "Part 3 — Practice test",
}
PACK_SUBTITLES = {
    P0_TAGGED: "Phase 0 tagged readiness check: 50 positions climbing from ~1000 to ~1400 (unrated).",
    P0_MIXED: "Phase 0 untagged test: 100 shuffled positions (~1000–1600), motifs hidden until solved (unrated).",
    P1: "Solve each position. The track's difficulty climbs as you go.",
    P2: "Themes stay hidden. Difficulty climbs from 1500 to 2400.",
    P3: "Practice test: shuffled, first attempt scored, retries allowed.",
}
MODE_TITLES = {
    "mistakes": "Mistake review",
    "due": "Due review",
    "solved": "Solved history",
}
MODE_SUBTITLES = {
    "mistakes": "Puzzles you have missed or revealed.",
    "due": "Puzzles scheduled by the spaced-repetition ladder.",
    "solved": "Puzzles you have solved — replay any position anytime.",
}


def is_phase0(pack: str | None) -> bool:
    return bool(pack) and pack.startswith("p0_")


def is_rated(pack: str) -> bool:
    """Phase 0 is unrated practice; every other pack moves the Elo rating."""
    return not is_phase0(pack)


def shows_themes(pack: str, *, reveal: bool = False) -> bool:
    return reveal or pack in _THEMES_VISIBLE


def shows_rating(pack: str, *, reveal: bool = False) -> bool:
    return reveal or pack not in _RATING_HIDDEN


def reveals_when_tried(pack: str) -> bool:
    return pack in _REVEAL_WHEN_TRIED
