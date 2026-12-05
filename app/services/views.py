"""View-models for the server-rendered pages."""
from __future__ import annotations

from app import progress
from app.content.store import store
from app.domain import packs
from tactics.config import PART1_TRACKS

# Rating span shown on the Thematic Learning card (Phase 0 examples).
PHASE0_RATING_RANGE = (800, 1900)


def track_labels() -> dict[str, str]:
    labels = {t.key: t.label for t in PART1_TRACKS}
    labels["extra"] = "Extra tactics"
    return labels


def home_cards(
    dash: dict, phase0_totals: dict[str, int]
) -> list[dict]:
    phase0 = progress.phase0_summary(phase0_totals)
    chapters = store.phase0_chapters()
    tagged = phase0["per_pack"].get(packs.P0_TAGGED, {})
    mixed = phase0["per_pack"].get(packs.P0_MIXED, {})
    learn_total = sum(len(ch.get("examples", [])) for ch in chapters)
    done = phase0["learn_completed"] + tagged.get("solved", 0) + mixed.get("solved", 0)
    total = learn_total + tagged.get("total", 0) + mixed.get("total", 0)
    low, high = PHASE0_RATING_RANGE
    cards = [
        {
            "key": "p0",
            "title": "Thematic Learning",
            "subtitle": f"{len(chapters)} chapters",
            "blurb": "",
            "href": "/phase0",
            "progress": {"solved": done, "total": total},
            "meta": {"actual_lo": low, "actual_hi": high, "count": total},
        },
        {
            "key": "p1",
            "title": "Thematic Practice",
            "subtitle": f"{len(PART1_TRACKS)} tracks",
            "blurb": "",
            "href": "/part1",
            "progress": dash["per_pack"].get(packs.P1, {}),
            "meta": store.meta(packs.P1),
        },
    ]
    if packs.PRE in store.packs:  # only loaded when the feature is switched on
        cards.insert(
            1,
            {
                "key": packs.PRE,
                "title": "Pre-alignment",
                "subtitle": "10 sets · 60 puzzles",
                "blurb": "",
                "href": "/prealignment",
                "progress": dash["per_pack"].get(packs.PRE, {}),
                "meta": store.meta(packs.PRE),
            },
        )
    return cards


def prealignment_overview(states: dict[str, dict]) -> dict:
    """Hub data: per-set progress, merged totals and the next unfinished set."""
    in_pack = packs.PRE in store.packs
    entries = store.entries(packs.PRE) if in_pack else []
    limit = store.meta(packs.PRE).get("time_limit_seconds", 600) if in_pack else 600
    sets = []
    for info in store.pre_sets():
        items = [e for e in entries if e.get("set_index") == info["set_index"]]
        set_states = [states.get(e["id"]) for e in items]
        sets.append(
            {
                **info,
                "number": info["set_index"],
                "solved": sum(1 for s in set_states if s and s["solved"]),
                "attempted": sum(1 for s in set_states if s),
                "mistakes": sum(1 for s in set_states if s and s["wrong"] and not s["solved"]),
                "seconds_per_puzzle": limit,
                "total_seconds": limit * info["count"],
            }
        )
    merged = {
        "total": sum(s["count"] for s in sets),
        "solved": sum(s["solved"] for s in sets),
        "attempted": sum(s["attempted"] for s in sets),
        "mistakes": sum(s["mistakes"] for s in sets),
    }
    next_set = next(
        (s["number"] for s in sets if s["solved"] < s["count"]),
        sets[0]["number"] if sets else 1,
    )
    return {
        "sets": sets,
        "merged": merged,
        "next_set": next_set,
        "meta": store.meta(packs.PRE) if in_pack else {},
    }


def part1_overview(
    dash: dict, track_meta: dict[str, dict], total: int
) -> tuple[list[dict], dict]:
    """Per-track rows plus the merged "all tracks" totals."""
    notes = {t.key: getattr(t, "note", "") for t in PART1_TRACKS}
    rows = []
    for item in store.track_labels():
        key = item["key"]
        meta = track_meta.get(key, {})
        progress_row = dash["per_track"].get(key, {})
        rows.append(
            {
                **item,
                "note": notes.get(key, ""),
                "min_rating": meta.get("min_rating"),
                "max_rating": meta.get("max_rating"),
                "solved": progress_row.get("solved", 0),
                "attempted": progress_row.get("attempted", 0),
                "mistakes": progress_row.get("mistakes", 0),
            }
        )
    p1 = dash["per_pack"].get(packs.P1, {})
    merged = {
        "total": total,
        "solved": p1.get("solved", 0),
        "attempted": p1.get("attempted", 0),
        "mistakes": p1.get("mistakes", 0),
    }
    return rows, merged


def review_rows(states: list[dict]) -> list[dict]:
    """Attach puzzle details to progress rows, skipping puzzles no longer in the packs."""
    labels = {t.key: t.label for t in PART1_TRACKS}
    rows = []
    for state in states:
        puzzle = store.get(state["puzzle_id"])
        if not puzzle:
            continue
        track = puzzle.get("track")
        rows.append(
            {
                **state,
                "rating": puzzle["rating"],
                "themes": sorted(puzzle.get("themes") or []),
                "pack": puzzle["pack"],
                "track": track,
                "track_label": labels.get(track, track),
            }
        )
    return rows
