"""Pack identifiers and the single metadata registry driving Python & JS rules.

Phases:
- Phase 1 (Learning): p1_learn (1.1), p1_tagged (1.2), p1_mixed (1.3)
- Phase 2 (Practice): p2_1 (2.1 Thematic Practice)
- Phase 3 (Apply the Concepts): p3_1 (3.1 Daily Mixed Sets), p3_2 (3.2 Mixed Ladder), p3_3 (3.3 Final Practice Test)
- Phase V (Visualize, behind features.toml): pv_0 (V.0 Trial), pv_1 (V.1 Elementary)
"""
from __future__ import annotations

P1_TAGGED = "p1_tagged"
P1_MIXED = "p1_mixed"
# Lesson examples inside the Phase 1 chapters (5 per chapter). Not a playable
# pack: they are only reachable through their lesson page and the Admin.
LEARN = "p1_learn"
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
PHASE3_PACK_BY_SUB = {1: P3_1, 2: P3_2, 3: P3_3}
PHASE_V_PACKS = (PV_0, PV_1)
VISUALIZE_STAGE_TITLES = {0: "Trial", 1: "Elementary", 2: "Advanced"}
CURRICULUM_PACKS = (P2_1, *PHASE3_PACKS)
# Packs counted in the sidebar/dashboard totals, in display order.
TRAINING_PACKS = CURRICULUM_PACKS
SET_PACKS = frozenset({*PHASE3_PACKS, PV_1})

# Review lists mix puzzles from every pack; they are shown after a puzzle was
# attempted, so they behave like a pack that reveals everything.
MIXED_VIEW = "mixed"
REVIEW_MODES = ("mistakes",)

PACK_META: dict[str, dict] = {
    P1_TAGGED: {
        "code": "1.2",
        "title": "Tagged check",
        "subtitle": "Tagged readiness check: 50 positions (unrated).",
        "badge": "TAGGED CHECK",
        "badge_tone": "blue",
        "back_url": "/phase1",
        "nav_url": "/phase1",
        "order_field": "ladder_index",
    },
    P1_MIXED: {
        "code": "1.3",
        "title": "Untagged test",
        "subtitle": "Untagged test: 100 shuffled positions (unrated).",
        "badge": "UNTAGGED TEST",
        "badge_tone": "purple",
        "back_url": "/phase1",
        "nav_url": "/phase1",
        "order_field": "deck_index",
    },
    LEARN: {
        "code": "1.1",
        "title": "Lesson example",
        "subtitle": "",
        "badge": "LESSON",
        "badge_tone": "green",
        "back_url": "/phase1/chapters",
        "nav_url": "/phase1",
    },
    P2_1: {
        "code": "2.1",
        "title": "Thematic Practice",
        "subtitle": "Solve each position. The track's difficulty climbs as you go.",
        "badge": "PRACTICE",
        "badge_tone": "green",
        "back_url": "/phase2",
        "nav_url": "/phase2",
        "order_field": "curriculum_index",
    },
    P3_1: {
        "code": "3.1",
        "title": "Daily Mixed Sets",
        "subtitle": "Daily mixed sets.",
        "badge": "SET",
        "badge_tone": "blue",
        "back_url": "/phase3/1",
        "nav_url": "/phase3",
        "default_sets": 180,
    },
    P3_2: {
        "code": "3.2",
        "title": "Mixed Ladder",
        "subtitle": "Mixed ladder.",
        "badge": "SET",
        "badge_tone": "blue",
        "back_url": "/phase3/2",
        "nav_url": "/phase3",
        "default_sets": 123,
    },
    P3_3: {
        "code": "3.3",
        "title": "Final Practice Test",
        "subtitle": "Final practice test.",
        "badge": "SET",
        "badge_tone": "purple",
        "back_url": "/phase3/3",
        "nav_url": "/phase3",
        "default_sets": 123,
    },
    PV_0: {
        "code": "V.0",
        "title": "Visualize · V.0 Trial",
        "subtitle": "First 10 motifs at 1–3 plies before the tactic (unrated, tags shown).",
        "badge": "V.0",
        "badge_tone": "green",
        "back_url": "/visualize/0",
        "nav_url": "/visualize",
        "order_field": "curriculum_index",
    },
    PV_1: {
        "code": "V.1",
        "title": "Visualize · V.1 Elementary",
        "subtitle": "9 rating bands × 4 sets of 9 puzzles at 1–7 plies (unrated, Show tag available).",
        "badge": "V.1",
        "badge_tone": "blue",
        "back_url": "/visualize/1",
        "nav_url": "/visualize",
        "default_sets": 36,
    },
}

ORDER_FIELD = {k: m["order_field"] for k, m in PACK_META.items() if "order_field" in m}
_THEMES_VISIBLE = frozenset({P2_1, P1_TAGGED, PV_0, MIXED_VIEW})
_RATING_HIDDEN = frozenset({P3_3, P1_MIXED})

PACK_TITLES = {k: m["title"] for k, m in PACK_META.items()}
PACK_SUBTITLES = {k: m["subtitle"] for k, m in PACK_META.items() if m["subtitle"]}
PACK_CODES = {k: m["code"] for k, m in PACK_META.items() if k != LEARN}
MODE_TITLES = {"mistakes": "Mistake Notebook"}
MODE_SUBTITLES = {"mistakes": "Solve independently twice to resolve a failure."}


def set_label(pack: str, number: int) -> str:
    return "Starter Set" if pack in (P3_2, P3_3) and number == 1 else f"Set {number}"


def pack_back_url(pack: str | None) -> str:
    return PACK_META.get(pack or "", {}).get("back_url", "/review")


def pack_nav_url(pack: str | None) -> str | None:
    return PACK_META.get(pack or "", {}).get("nav_url")


def pack_badge(pack: str | None, set_no: int | None = None, mode: str | None = None) -> tuple[str, str]:
    """Return ``(badge_tone, badge_text)`` for header and admin pills."""
    if mode:
        return "green", mode
    meta = PACK_META.get(pack or "")
    if not meta:
        return "green", (pack.upper() if pack else "review")
    text = f"SET {set_no or 1}" if pack in SET_PACKS else meta["badge"]
    return meta["badge_tone"], text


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
