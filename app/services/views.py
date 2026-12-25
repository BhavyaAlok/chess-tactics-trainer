"""View-models for the server-rendered pages."""
from __future__ import annotations

import json

from app import progress
from app.content.store import store
from app.domain import packs
from tactics.config import (
    PART1_TRACKS,
    PV_0_PLIES,
    PV_0_TRACKS,
    PV_1_BANDS,
    PV_1_PLIES,
    ROOT,
)
from tactics.visualize import exercise

PHASE1_RATING_RANGE = (800, 1900)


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
        "proto_count": 65,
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
        "set_position": entry.get("set_position"),
    }


def visualize_bundle() -> dict:
    """Phase V decks serialized once for the static GitHub Pages bundle (no dev prototype)."""
    labels = track_labels()
    v0 = [
        _serialize_pv_item(e, labels)
        for e in (store.ordered(packs.PV_0) if packs.PV_0 in store.packs else [])
        if e["id"] in store.pv_histories
    ]
    v1 = [
        _serialize_pv_item(e, labels)
        for e in (store.ordered(packs.PV_1) if packs.PV_1 in store.packs else [])
        if e["id"] in store.pv_histories
    ]
    return {"pv_0": v0, "pv_1": v1}


def visualize_play_payload(pack: str, track: str | None = None, set_no: int | None = None) -> dict:
    labels = track_labels()
    if pack == "proto":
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
    if pack == packs.PV_0 and packs.PV_0 in store.packs:
        selected_track = track or PV_0_TRACKS[0]
        if selected_track == "all":
            entries = store.ordered(packs.PV_0)
            title = "V.0 · All Trial Themes"
        else:
            entries = store.ordered(packs.PV_0, track=selected_track)
            title = f"V.0 · {labels.get(selected_track, selected_track)}"
        items = [_serialize_pv_item(e, labels) for e in entries if e["id"] in store.pv_histories]
        return {
            "pack": packs.PV_0,
            "track": selected_track,
            "set": None,
            "title": title,
            "subtitle": "How to play: click the piece's square, then its destination square (no helper dots). Repeat until solved.",
            "show_tags": True,
            "can_show_tag": False,
            "lock_depth": True,
            "tracked": True,
            "items": items,
        }
    if pack == packs.PV_1 and packs.PV_1 in store.packs:
        set_num = int(set_no or 1)
        entries = store.ordered(packs.PV_1, set_no=set_num)
        items = [_serialize_pv_item(e, labels) for e in entries if e["id"] in store.pv_histories]
        band = entries[0].get("band", "") if entries else ""
        bidx = entries[0].get("band_index", set_num) if entries else set_num
        return {
            "pack": packs.PV_1,
            "track": None,
            "set": set_num,
            "title": f"V.1 · {band} · Set {bidx}",
            "subtitle": "How to play: click the piece's square, then its destination square (no helper dots). Repeat until solved.",
            "show_tags": False,
            "can_show_tag": True,
            "lock_depth": True,
            "tracked": True,
            "items": items,
        }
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
                "solved": sum(1 for s in set_states if s and s["status"] == "solved"),
                "attempted": sum(1 for s in set_states if s),
                "mistakes": sum(1 for s in set_states if s and s["times_failed"] and s["recovery_count"] < 2),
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
                "mistakes": sum(1 for s in set_states if s and s["times_failed"] and s["recovery_count"] < 2),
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
