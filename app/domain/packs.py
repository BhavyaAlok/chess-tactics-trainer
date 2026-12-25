"""Pack identifiers and the rules that depend only on which pack a puzzle is in.

Phases:
- Phase 1 (Learning): p1_learn (1.1), p1_tagged (1.2), p1_mixed (1.3)
- Phase 2 (Practice): p2_1 (2.1 Thematic Practice)
- Phase 3 (Apply the Concepts): p3_1 (3.1 Daily Mixed Sets), p3_2 (3.2 Mixed Ladder), p3_3 (3.3 Final Practice Test)
- Phase V (Visualize, behind features.toml): pv_0 (V.0 Trial), pv_1 (V.1 Elementary)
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
PV_0 = "pv_0"
PV_1 = "pv_1"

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
PHASE_V_PACKS = (PV_0, PV_1)
CURRICULUM_PACKS = (P2_1, *PHASE3_PACKS)
# Packs counted in the sidebar/dashboard totals, in display order.
TRAINING_PACKS = (PRE, *CURRICULUM_PACKS)
SET_PACKS = frozenset({PRE, *PHASE3_PACKS, PV_1})


def set_label(pack: str, number: int) -> str:
    return "Starter Set" if pack in (P3_2, P3_3) and number == 1 else f"Set {number}"

# Review lists mix puzzles from every pack; they are shown after a puzzle was
# attempted, so they behave like a pack that reveals everything.
MIXED_VIEW = "mixed"
REVIEW_MODES = ("mistakes",)

ORDER_FIELD = {
    P2_1: "curriculum_index",
    P1_TAGGED: "ladder_index",
    P1_MIXED: "deck_index",
    PV_0: "curriculum_index",
}

_THEMES_VISIBLE = frozenset({P2_1, P1_TAGGED, PV_0, MIXED_VIEW})
_RATING_HIDDEN = frozenset({P3_3, P1_MIXED, PRE})
# Packs whose rating and tags stay hidden until the learner has tried a puzzle
# (they are shown again whenever that puzzle is revisited).
_REVEAL_WHEN_TRIED = frozenset({PRE})

PACK_TITLES = {
    P1_TAGGED: "Tagged check",
    P1_MIXED: "Untagged test",
    LEARN: "Lesson example",
    PRE: "Pre-alignment",
    P2_1: "Thematic Practice",
    P3_1: "Daily Mixed Sets",
    P3_2: "Mixed Ladder",
    P3_3: "Final Practice Test",
    PV_0: "Visualize · V.0 Trial",
    PV_1: "Visualize · V.1 Elementary",
}
PACK_SUBTITLES = {
    P1_TAGGED: "Tagged readiness check: 50 positions (unrated).",
    P1_MIXED: "Untagged test: 100 shuffled positions (unrated).",
    P2_1: "Solve each position. The track's difficulty climbs as you go.",
    P3_1: "Daily mixed sets.",
    P3_2: "Mixed ladder.",
    P3_3: "Final practice test.",
    PV_0: "First 10 motifs at 0–3 plies before the tactic (unrated, tags shown).",
    PV_1: "9 rating bands × 4 sets of 9 puzzles at 0–8 plies (unrated, Show tag available).",
}
MODE_TITLES = {"mistakes": "Mistake Notebook"}
MODE_SUBTITLES = {"mistakes": "Solve independently twice to resolve a failure."}


def normalize_pack(pack: str | None) -> str | None:
    if pack is None:
        return None
    return LEGACY_PACK_MAP.get(pack, pack)


def is_phase1(pack: str | None) -> bool:
    return bool(pack) and pack.startswith("p1_")


def is_phase3(pack: str | None) -> bool:
    return bool(pack) and pack.startswith("p3_")


def is_phase_v(pack: str | None) -> bool:
    return bool(pack) and pack.startswith("pv_")


def is_rated(pack: str) -> bool:
    """Phase 1 and Phase V are unrated; every other pack moves the Elo rating."""
    return not is_phase1(pack) and not is_phase_v(pack)


def shows_themes(pack: str, *, reveal: bool = False) -> bool:
    return reveal or pack in _THEMES_VISIBLE


def shows_rating(pack: str, *, reveal: bool = False) -> bool:
    return reveal or pack not in _RATING_HIDDEN


def reveals_when_tried(pack: str) -> bool:
    return pack in _REVEAL_WHEN_TRIED
