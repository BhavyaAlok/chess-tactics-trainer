"""View-models for the server-rendered pages."""
from __future__ import annotations

import json

from app import progress
from app.content.store import store
from app.domain import packs
from app.progress.dashboard import is_open_mistake
from tactics.config import (
    PART1_TRACKS,
    PV_0_PLIES,
    PV_0_TRACKS,
    PV_1_BANDS,
    PV_1_PLIES,
    ROOT,
)
from tactics.visualize import exercise

HUBS = {
    "phase1": {"title": "1. Learning", "next_url": "/phase2", "next_label": "Go to Thematic Practice"},
    "phase2": {
        "title": f"{packs.PACK_CODES[packs.P2_1]} {packs.PACK_TITLES[packs.P2_1]}",
        "analysis": "Analysis",
        "next_url": "/phase3",
        "next_label": "Go to Apply the Concepts",
    },
    "review": {"title": packs.MODE_TITLES["mistakes"]},
    "stats": {"title": "Progress", "analysis": "Category analysis"},
}

PHASE1_RATING_RANGE = (800, 1900)
VISUALIZE_PLAY_SUBTITLE = (
    "How to play: click the piece's square, then its destination square "
    "(no helper dots). Repeat until solved."
)


def _proto_payload() -> dict:
    return {
        "pack": "proto",
        "track": None,
        "set": None,
        "title": "Visualize · Prototype",
        "subtitle": "65 Phase 1 Learning examples (unrecorded).",
        "show_tags": False,
        "can_show_tag": False,
        "lock_depth": False,
        "tracked": False,
        "items": visualize_deck(),
    }


def phase1_chapter_cards(completed_by_track: dict[str, set[str]] | None = None) -> list[dict]:
    """Chapter summary cards shared by Phase 1 routes and static builds."""
    completed = completed_by_track or {}
    cards = []
    for chapter in store.phase1_chapters():
        done_ids = completed.get(chapter["track"], set())
        examples = chapter.get("examples", [])
        ratings = [e["rating"] for e in examples]
        concepts = chapter.get("concepts", [])
        approved = sum(1 for c in concepts if c.get("status") == "approved")
        cards.append(
            {
                "track": chapter["track"],
                "chapter_index": chapter["chapter_index"],
                "title": chapter["title"],
                "tagline": chapter["tagline"],
                "concept_count": len(concepts),
                "approved_concepts": approved,
                "all_approved": bool(concepts) and approved == len(concepts),
                "example_count": len(examples),
                "done_count": sum(1 for e in examples if e["id"] in done_ids),
                "min_rating": min(ratings) if ratings else PHASE1_RATING_RANGE[0],
                "max_rating": max(ratings) if ratings else PHASE1_RATING_RANGE[1],
            }
        )
    return cards


def visualize_deck() -> list[dict]:
    data = ROOT / "data"
    histories = json.loads((data / "visualize.json").read_text(encoding="utf-8"))
    pack = json.loads((data / "packs/phase1_learn.json").read_text(encoding="utf-8"))
    return [
        dict(exercise(e, histories[e["id"]]), chapter=chapter["title"], rating=e["rating"])
        for chapter in pack["chapters"] for e in chapter["examples"]
    ]


def visualize_overview() -> dict:
    labels = track_labels()
    v0_tracks = []
    if packs.PV_0 in store.packs:
        v0_entries = store.ordered(packs.PV_0)
        for key in PV_0_TRACKS:
            items = [e for e in v0_entries if e.get("track") == key]
            ratings = [e["rating"] for e in items]
            v0_tracks.append({
                "key": key,
                "label": labels.get(key, key),
                "count": len(items),
                "min_rating": min(ratings) if ratings else None,
                "max_rating": max(ratings) if ratings else None,
                "plies": [e.get("depth", PV_0_PLIES[i]) for i, e in enumerate(items)],
            })

    v1_bands = []
    if packs.PV_1 in store.packs:
        v1_entries = store.ordered(packs.PV_1)
        by_band: dict[str, dict[int, list[dict]]] = {}
        for entry in v1_entries:
            band = entry.get("band", "")
            by_band.setdefault(band, {}).setdefault(entry.get("set_index", 0), []).append(entry)
        for lo, hi in PV_1_BANDS:
            band_label = f"{lo}-{hi}"
            sets_map = by_band.get(band_label, {})
            sets_out = []
            for set_index in sorted(sets_map):
                items = sets_map[set_index]
                ratings = [e["rating"] for e in items]
                sets_out.append({
                    "number": set_index,
                    "band_index": items[0].get("band_index", 1),
                    "label": f"Set {items[0].get('band_index', set_index)}",
                    "count": len(items),
                    "min_rating": min(ratings),
                    "max_rating": max(ratings),
                })
            v1_bands.append({
                "label": band_label,
                "lo": lo,
                "hi": hi,
                "sets": sets_out,
                "count": sum(s["count"] for s in sets_out),
            })

    totals_map = {
        **{f"pv_0:{t['key']}": t["count"] for t in v0_tracks},
        **{f"pv_1:{s['number']}": s["count"] for b in v1_bands for s in b["sets"]},
    }
    return {
        "has_v0": bool(v0_tracks),
        "has_v1": bool(v1_bands),
        "v0_tracks": v0_tracks,
        "v0_total": sum(t["count"] for t in v0_tracks),
        "v1_bands": v1_bands,
        "v1_total": sum(b["count"] for b in v1_bands),
        "v1_plies": list(PV_1_PLIES),
        "totals_map": totals_map,
    }


def _serialize_pv_item(entry: dict, labels: dict[str, str]) -> dict:
    hist = store.pv_histories[entry["id"]]
    tlabel = labels.get(entry.get("track"), "Tactic")
    return {
        **exercise(entry, hist),
        "pack": entry["pack"],
        "depth": entry.get("depth", len(hist["moves"])),
        "rating": entry["rating"],
        "track": entry.get("track"),
        "track_label": tlabel,
        "chapter": tlabel,
        "band": entry.get("band"),
        "set_index": entry.get("set_index"),
        "band_index": entry.get("band_index"),
        "set_position": entry.get("set_position"),
    }


def _visualize_options(pack: str) -> dict:
    return {
        "pack": pack,
        "subtitle": VISUALIZE_PLAY_SUBTITLE,
        "show_tags": pack == packs.PV_0,
        "can_show_tag": pack == packs.PV_1,
        "lock_depth": True,
        "tracked": True,
    }


def visualize_bundle() -> dict:
    """Ship each exercise once, with the same mode flags as the local player."""
    labels = track_labels()
    bundle = {"options": {}, "default_track": PV_0_TRACKS[0]}
    for pack in (packs.PV_0, packs.PV_1):
        bundle["options"][pack] = _visualize_options(pack)
        entries = store.ordered(pack) if pack in store.packs else []
        bundle[pack] = [_serialize_pv_item(e, labels) for e in entries if e["id"] in store.pv_histories]
    return bundle


def visualize_play_payload(pack: str, track: str | None = None, set_no: int | None = None) -> dict:
    if pack not in (packs.PV_0, packs.PV_1) or pack not in store.packs:
        return _proto_payload()
    labels = track_labels()
    code = packs.PACK_CODES[pack]
    if pack == packs.PV_0:
        track, set_no = track or PV_0_TRACKS[0], None
        entries = store.ordered(pack) if track == "all" else store.ordered(pack, track=track)
        title = "All Trial Themes" if track == "all" else labels.get(track, track)
    else:
        track, set_no = None, int(set_no or 1)
        entries = store.ordered(pack, set_no=set_no)
        first = entries[0] if entries else {}
        title = f"{first.get('band', '')} · Set {first.get('band_index', set_no)}"
    return {
        **_visualize_options(pack),
        "track": track,
        "set": set_no,
        "title": f"{code} · {title}",
        "items": [_serialize_pv_item(e, labels) for e in entries if e["id"] in store.pv_histories],
    }


def track_labels() -> dict[str, str]:
    return {item["key"]: item["label"] for item in store.track_labels()}


def home_cards(
    dash: dict, phase1_totals: dict[str, int]
) -> list[dict]:
    phase1 = progress.phase1_summary(phase1_totals)
    chapters = store.phase1_chapters()
    tagged = phase1["per_pack"].get(packs.P1_TAGGED, {})
    mixed = phase1["per_pack"].get(packs.P1_MIXED, {})
    learn_total = sum(len(ch.get("examples", [])) for ch in chapters)
    p1_done = phase1["learn_completed"] + tagged.get("attempted", 0) + mixed.get("attempted", 0)
    p1_total = learn_total + tagged.get("total", 0) + mixed.get("total", 0)

    p3_total = sum(len(store.entries(k)) for k in packs.PHASE3_PACKS if k in store.packs)
    p3_attempted = sum(
        dash["per_pack"].get(k, {}).get("attempted", 0)
        for k in packs.PHASE3_PACKS
        if k in store.packs
    )
    low, high = PHASE1_RATING_RANGE
    return [
        {
            "key": "phase1",
            "title": "Thematic Learning",
            "subtitle": "13 chapters and drills",
            "href": "/phase1",
            "progress": {"attempted": p1_done, "total": p1_total},
            "meta": {"actual_lo": low, "actual_hi": high, "count": p1_total},
        },
        {
            "key": "phase2",
            "title": "Thematic Practice",
            "subtitle": "1000 puzzles · 13 tracks",
            "href": "/phase2",
            "progress": dash["per_pack"].get(packs.P2_1, {}),
            "meta": store.meta(packs.P2_1),
        },
        {
            "key": "phase3",
            "title": "Apply the Concepts",
            "subtitle": "3000+ puzzles",
            "href": "/phase3",
            "progress": {"attempted": p3_attempted, "total": p3_total},
            "meta": {"count": p3_total},
        },
    ]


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
    """Summary cards for the Apply the Concepts subsections."""
    specs = [
        (packs.P3_1, "Drills", "Daily Mixed Sets", "/phase3/1"),
        (packs.P3_2, "Ladder", "Mixed Ladder", "/phase3/2"),
        (packs.P3_3, "Test", "Final Practice Test", "/phase3/3"),
    ]
    out = []
    for pack, label, title, href in specs:
        prog = dash["per_pack"].get(pack, {})
        meta = store.meta(pack) if pack in store.packs else {}
        sets = store.pack_sets(pack) if pack in store.packs else []
        out.append(
            {
                "label": label,
                "pack": pack,
                "title": title,
                "href": href,
                "sets_count": len(sets),
                "total": prog.get("total", meta.get("count", 0)),
                "solved": prog.get("solved", 0),
                "attempted": prog.get("attempted", 0),
                "mistakes": prog.get("mistakes", 0),
            }
        )
    return out


def phase3_section_sets(pack: str, states: dict[str, dict]) -> dict:
    """Per-set progress for an Apply the Concepts subsection."""
    entries = store.ordered(pack)
    by_set: dict[int, list[dict]] = {}
    for entry in entries:
        by_set.setdefault(entry.get("set_index", 0), []).append(entry)

    sets = []
    for set_index in sorted(by_set):
        items = by_set[set_index]
        set_states = [states.get(e["id"]) for e in items]
        sets.append(
            {
                "number": set_index,
                "label": packs.set_label(pack, set_index),
                "count": len(items),
                "solved": sum(1 for s in set_states if s and s["status"] == "solved"),
                "attempted": sum(1 for s in set_states if s),
                "mistakes": sum(1 for s in set_states if s and is_open_mistake(s)),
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
        "pack": pack,
        "title": packs.PACK_TITLES[pack],
        "sets": sets,
        "next_set_label": packs.set_label(pack, next_set),
        "merged": merged,
        "next_set": next_set,
    }
