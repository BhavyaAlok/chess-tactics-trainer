"""Pack identifiers and the rules that depend only on which pack a puzzle is in.

Phases:
- Phase 1 (Learning): p1_learn (1.1), p1_tagged (1.2), p1_mixed (1.3)
- Phase 2 (Practice): p2_1 (2.1 Thematic Practice)
- Phase 3 (Apply the Concepts): p3_1 (3.1 Daily Mixed Sets), p3_2 (3.2 Mixed Ladder), p3_3 (3.3 Final Practice Test)
- Pre-alignment (hidden behind features.toml, footer link): pre
"""
from __future__ import annotations

P1_TAGGED = "p1_tagged"
P1_MIXED = "p1_mixed"
# Lesson examples inside the Phase 1 chapters (5 per chapter). Not a playable
# pack: they are only reachable through their lesson page and the Admin.
LEARN = "p1_learn"
PRE = "pre"
P2_1 = "p2_1"
P3_1 = "p3_1"
P3_2 = "p3_2"
P3_3 = "p3_3"

# Legacy pack keys kept for seamless SQLite / export migration.
LEGACY_PACK_MAP = {
    "p0_tagged": P1_TAGGED,
    "p0_mixed": P1_MIXED,
    "p0_learn": LEARN,
    "p1": P2_1,
    "p2": P3_2,
    "p3": P3_3,
}

PHASE1_PACKS = (P1_TAGGED, P1_MIXED)
PHASE3_PACKS = (P3_1, P3_2, P3_3)
CURRICULUM_PACKS = (P2_1, *PHASE3_PACKS)
# Packs counted in the sidebar/dashboard totals, in display order.
TRAINING_PACKS = (PRE, *CURRICULUM_PACKS)
SET_PACKS = frozenset({PRE, *PHASE3_PACKS})

# Review lists mix puzzles from every pack; they are shown after a puzzle was
# attempted, so they behave like a pack that reveals everything.
MIXED_VIEW = "mixed"
REVIEW_MODES = ("mistakes", "due", "solved")

ORDER_FIELD = {
    P2_1: "curriculum_index",
    P1_TAGGED: "ladder_index",
    P1_MIXED: "deck_index",
}

_THEMES_VISIBLE = frozenset({P2_1, P1_TAGGED, MIXED_VIEW})
_RATING_HIDDEN = frozenset({P3_3, P1_MIXED, PRE})
# Packs whose rating and tags stay hidden until the learner has tried a puzzle
# (they are shown again whenever that puzzle is revisited).
_REVEAL_WHEN_TRIED = frozenset({PRE})

PACK_TITLES = {
    P1_TAGGED: "1.2 · Tagged check",
    P1_MIXED: "1.3 · Untagged test",
    LEARN: "1.1 · Lesson example",
    PRE: "Pre-alignment",
    P2_1: "2.1 · Thematic Practice",
    P3_1: "3.1 · Daily Mixed Sets",
    P3_2: "3.2 · Mixed Ladder",
    P3_3: "3.3 · Final Practice Test",
}
PACK_SUBTITLES = {
    P1_TAGGED: "Phase 1.2 tagged readiness check: 50 positions climbing from ~1000 to ~1400 (unrated).",
    P1_MIXED: "Phase 1.3 untagged test: 100 shuffled positions (~1000–1600), motifs hidden until solved (unrated).",
    P2_1: "Solve each position. The track's difficulty climbs as you go.",
    P3_1: "Daily mixed sets (5–7 puzzles per set), 1200–2500 ascending per set, themes hidden.",
    P3_2: "Themes stay hidden. Each set climbs from ~1500 to ~2400.",
    P3_3: "Final practice test: ratings and themes hidden until solved, ascending per set (~1700–2700).",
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


def normalize_pack(pack: str | None) -> str | None:
    if pack is None:
        return None
    return LEGACY_PACK_MAP.get(pack, pack)


def is_phase1(pack: str | None) -> bool:
    return bool(pack) and pack.startswith("p1_")


def is_phase3(pack: str | None) -> bool:
    return bool(pack) and pack.startswith("p3_")


def is_rated(pack: str) -> bool:
    """Phase 1 is unrated learning; every other pack moves the Elo rating."""
    return not is_phase1(pack)


def shows_themes(pack: str, *, reveal: bool = False) -> bool:
    return reveal or pack in _THEMES_VISIBLE


def shows_rating(pack: str, *, reveal: bool = False) -> bool:
    return reveal or pack not in _RATING_HIDDEN


def reveals_when_tried(pack: str) -> bool:
    return pack in _REVEAL_WHEN_TRIED
