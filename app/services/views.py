"""View-models for the server-rendered pages."""
from __future__ import annotations

from app import progress
from app.content.store import store
from app.domain import packs
from tactics.config import PART1_TRACKS

PHASE1_RATING_RANGE = (800, 1900)


def track_labels() -> dict[str, str]:
    labels = {t.key: t.label for t in PART1_TRACKS}
    labels["extra"] = "Extra tactics"
    return labels


def home_cards(
    dash: dict, phase1_totals: dict[str, int]
) -> list[dict]:
    phase1 = progress.phase1_summary(phase1_totals)
    chapters = store.phase1_chapters()
    tagged = phase1["per_pack"].get(packs.P1_TAGGED, {})
    mixed = phase1["per_pack"].get(packs.P1_MIXED, {})
    learn_total = sum(len(ch.get("examples", [])) for ch in chapters)
    p1_done = phase1["learn_completed"] + tagged.get("solved", 0) + mixed.get("solved", 0)
    p1_total = learn_total + tagged.get("total", 0) + mixed.get("total", 0)

    p3_total = sum(len(store.entries(k)) for k in packs.PHASE3_PACKS if k in store.packs)
    p3_solved = sum(
        dash["per_pack"].get(k, {}).get("solved", 0)
        for k in packs.PHASE3_PACKS
        if k in store.packs
    )
    low, high = PHASE1_RATING_RANGE
    return [
        {
            "key": "phase1",
            "title": "1. Learning",
            "subtitle": f"1.1–1.3 · {len(chapters)} chapters + drills",
            "href": "/phase1",
            "progress": {"solved": p1_done, "total": p1_total},
            "meta": {"actual_lo": low, "actual_hi": high, "count": p1_total},
        },
        {
            "key": "phase2",
            "title": "2. Practice",
            "subtitle": f"2.1 · {len(PART1_TRACKS)} tracks",
            "href": "/phase2",
            "progress": dash["per_pack"].get(packs.P2_1, {}),
            "meta": store.meta(packs.P2_1),
        },
        {
            "key": "phase3",
            "title": "3. Apply the Concepts",
            "subtitle": "3.1–3.3 · Mixed sets, ladder & test",
            "href": "/phase3",
            "progress": {"solved": p3_solved, "total": p3_total},
            "meta": {"count": p3_total},
        },
    ]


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


def phase2_overview(
    dash: dict, track_meta: dict[str, dict], total: int
) -> tuple[list[dict], dict]:
    """Per-track rows plus the merged "all tracks" totals for Phase 2.1."""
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
    p2_totals = dash["per_pack"].get(packs.P2_1, {})
    merged = {
        "total": total,
        "solved": p2_totals.get("solved", 0),
        "attempted": p2_totals.get("attempted", 0),
        "mistakes": p2_totals.get("mistakes", 0),
    }
    return rows, merged


def phase3_overview(dash: dict) -> list[dict]:
    """Summary cards for Phase 3.1, 3.2, and 3.3."""
    specs = [
        (1, packs.P3_1, "3.1 · Daily Mixed Sets", "180 sets · 5–7 puzzles per set · ascending 1200–2500 · themes hidden", "/phase3/1"),
        (2, packs.P3_2, "3.2 · Mixed Ladder", "51 sets (5×10, 10×20, 25×10, 50×10, 101×1) · ascending 1500–2400 · themes hidden", "/phase3/2"),
        (3, packs.P3_3, "3.3 · Final Practice Test", "51 sets (5×10, 10×20, 25×10, 50×10, 101×1) · ascending 1700–2700 · ratings & themes hidden", "/phase3/3"),
    ]
    out = []
    for num, pack, title, desc, href in specs:
        prog = dash["per_pack"].get(pack, {})
        meta = store.meta(pack) if pack in store.packs else {}
        sets = store.pack_sets(pack) if pack in store.packs else []
        out.append(
            {
                "num": f"3.{num}",
                "pack": pack,
                "title": title,
                "desc": desc,
                "href": href,
                "sets_count": len(sets),
                "total": prog.get("total", meta.get("count", 0)),
                "solved": prog.get("solved", 0),
                "attempted": prog.get("attempted", 0),
                "mistakes": prog.get("mistakes", 0),
                "shows_rating": packs.shows_rating(pack),
            }
        )
    return out


def phase3_section_sets(pack: str, states: dict[str, dict]) -> dict:
    """Per-set progress and grouping for a Phase 3 subsection (3.1, 3.2, or 3.3)."""
    entries = store.ordered(pack)
    by_set: dict[int, list[dict]] = {}
    for entry in entries:
        by_set.setdefault(entry.get("set_index", 0), []).append(entry)

    show_rating = packs.shows_rating(pack)
    sets = []
    for set_index in sorted(by_set):
        items = by_set[set_index]
        set_states = [states.get(e["id"]) for e in items]
        ratings = [e["rating"] for e in items]
        sets.append(
            {
                "number": set_index,
                "count": len(items),
                "solved": sum(1 for s in set_states if s and s["solved"]),
                "attempted": sum(1 for s in set_states if s),
                "mistakes": sum(1 for s in set_states if s and s["wrong"] and not s["solved"]),
                "min_rating": min(ratings) if show_rating else None,
                "max_rating": max(ratings) if show_rating else None,
            }
        )

    if pack in (packs.P3_2, packs.P3_3):
        group_map: dict[int, list[dict]] = {}
        for s in sets:
            group_map.setdefault(s["count"], []).append(s)
        groups = [
            {"label": f"{size}-puzzle sets ({len(group_map[size])})", "sets": group_map[size]}
            for size in (5, 10, 25, 50, 101)
            if size in group_map
        ]
    else:
        groups = [{"label": f"Daily Mixed Sets ({len(sets)} sets · 5–7 puzzles each)", "sets": sets}]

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
        "pack": pack,
        "title": packs.PACK_TITLES[pack],
        "subtitle": packs.PACK_SUBTITLES[pack],
        "shows_rating": show_rating,
        "sets": sets,
        "groups": groups,
        "merged": merged,
        "next_set": next_set,
    }


def review_rows(rows: list[dict]) -> list[dict]:
    out = []
    for row in rows:
        puzzle = store.get(row["puzzle_id"])
        if not puzzle:
            continue
        out.append(
            {
                "id": row["puzzle_id"],
                "pack": row["pack"],
                "track": puzzle.get("track"),
                "rating": puzzle["rating"],
                "solved": bool(row["solved"]),
                "wrong": bool(row["wrong"]),
                "revealed": bool(row["revealed"]),
                "attempts": row["attempts"],
                "box": row["box"],
                "last_seen": (row["last_seen_at"] or "")[:10],
            }
        )
    return out
