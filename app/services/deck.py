"""Deck building: which puzzles a play session contains and how they are shown."""
from __future__ import annotations

import hashlib
import json

from fastapi import HTTPException

from app import progress
from app.content import admin_state
from app.content.store import store
from app.domain import packs
from tactics.analysis import classify_priority
from tactics.config import PART1_TRACKS

def motif(entry: dict) -> str:
    return entry.get("track") or classify_priority(entry.get("themes") or [])


def serialize_pack_entry(entry: dict) -> dict:
    """Learner-facing effective pack entry shared by FastAPI and static Pages."""
    note = admin_state.note_for(entry)
    return {
        "id": entry["id"],
        "pack": entry["pack"],
        "start_fen": entry["start_fen"],
        "moves": list(entry.get("moves") or []),
        "solver_moves": list(entry.get("solver_moves") or []),
        "rating": entry["rating"],
        "themes": sorted(entry.get("themes") or []),
        "track": entry.get("track"),
        "subtheme": entry.get("subtheme"),
        "track_index": entry.get("track_index"),
        "curriculum_index": entry.get("curriculum_index"),
        "ladder_index": entry.get("ladder_index"),
        "deck_index": entry.get("deck_index"),
        "set_index": entry.get("set_index"),
        "set_position": entry.get("set_position"),
        "game_url": entry.get("game_url") or "",
        "note_before": note["before"],
        "note_after": note["after"],
    }


def phase1_chapters_payload() -> dict:
    return {
        ch["track"]: {
            "track": ch["track"],
            "title": ch["title"],
            "examples": ch.get("examples", []),
        }
        for ch in store.phase1_chapters()
    }


def training_catalog(ids=None) -> dict:
    """The same lookup drives analytics and filtered review on both runtimes."""
    entries = store.effective_by_id
    catalog = {
        "puzzles": {pid: [entries[pid]["rating"], motif(entries[pid])]
                    for pid in (entries if ids is None else ids) if pid in entries},
        "chapters": {ch["track"]: [ex["id"] for ex in ch["examples"]]
                     for ch in store.phase1_chapters()},
        "totals": {key: len(store.entries(key)) for key in store.packs},
        "sets": {key: [s["count"] for s in store.pack_sets(key)]
                 for key in packs.SET_PACKS if key in store.packs},
        "tracks": store.track_labels(),
    }
    digest = hashlib.sha256(
        json.dumps(catalog, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:12]
    catalog["version"] = digest
    return catalog


def track_label(track: str) -> str:
    return next((t.label for t in PART1_TRACKS if t.key == track), track)


def resolve_set(pack: str, set_no: int | None) -> int:
    """Resolve set number for set-based packs: defaults to 1, 404 outside ``1..sets``."""
    sets = store.pack_sets(pack)
    set_count = len(sets) or store.meta(pack).get("sets", 1)
    set_no = 1 if set_no is None else set_no
    if not 1 <= set_no <= set_count:
        raise HTTPException(404, "unknown set")
    return set_no


def deck_title(pack: str, track: str | None, set_no: int | None = None) -> str:
    if pack in packs.SET_PACKS:
        return f"{packs.PACK_TITLES[pack]} · {packs.set_label(pack, set_no)}"
    if pack == packs.P2_1 and track == "all":
        return "All Thematic Practice"
    if pack in (packs.P2_1, packs.PV_0) and track:
        return track_label(track)
    return packs.PACK_TITLES[pack]


def heading(
    mode: str | None, pack: str | None, track: str | None, set_no: int | None = None
) -> tuple[str, str, int | None]:
    """Title, subtitle and resolved set number for the play page; 404s for bad input."""
    if mode in packs.REVIEW_MODES:
        return packs.MODE_TITLES[mode], packs.MODE_SUBTITLES[mode], None
    pack = packs.normalize_pack(pack)
    if pack not in store.packs:
        raise HTTPException(404, "unknown pack")
    if pack in packs.SET_PACKS:
        set_no = resolve_set(pack, set_no)
        sets = store.pack_sets(pack)
        info = next((s for s in sets if s["set_index"] == set_no), {"count": 0})
        subtitle = f"Set {set_no} of {len(sets)} · {info['count']} puzzles"
        return deck_title(pack, track, set_no), subtitle, set_no
    return deck_title(pack, track), packs.PACK_SUBTITLES[pack], None


def puzzle_status(state: dict | None) -> str:
    return state["status"] if state else "new"


def matches_filter(state, name):
    return name in ("all", puzzle_status(state)) or (name == "unsolved" and puzzle_status(state) != "solved")


def _deck_item(entry: dict, index: int, state: dict | None, visible: str) -> dict:
    show_themes = packs.shows_themes(visible)
    return {
        "id": entry["id"],
        "index": index,
        "rating": entry["rating"] if packs.shows_rating(visible) else None,
        "track": entry.get("track") if show_themes else None,
        "subtheme": entry.get("subtheme") if show_themes else None,
        "themes": sorted(entry.get("themes") or []) if show_themes else None,
        "set_index": entry.get("set_index"),
        "set_position": entry.get("set_position"),
        "state": puzzle_status(state),
    }


def build_deck(
    *,
    pack: str | None,
    track: str | None,
    filter: str = "all",
    mode: str | None = None,
    set_no: int | None = None,
) -> dict:
    states = progress.all_states()
    pack = packs.normalize_pack(pack)

    if mode in packs.REVIEW_MODES:
        entries = [store.effective_by_id[r["puzzle_id"]] for r in progress.mistakes()
                   if r["puzzle_id"] in store.effective_by_id
                   and (not pack or r["pack"] == pack)
                   and (pack or not packs.is_phase_v(r["pack"]))
                   and (not track or motif(store.effective_by_id[r["puzzle_id"]]) == track)]
        title = packs.MODE_TITLES[mode]
        pack, meta, filter_applies = None, {}, False
    else:
        if pack not in store.packs:
            raise HTTPException(404, "unknown pack")
        if pack in packs.SET_PACKS:
            set_no = resolve_set(pack, set_no)
        entries = store.ordered(pack, track, set_no)
        if pack in (packs.P2_1, packs.PV_0) and track and track != "all" and not entries:
            raise HTTPException(404, "unknown track")
        title = deck_title(pack, track, set_no)
        meta, filter_applies = store.meta(pack), True

    visible = pack or packs.MIXED_VIEW
    items: list[dict] = []
    for entry in entries:
        state = states.get(entry["id"])
        if filter_applies and not matches_filter(state, filter):
            continue
        items.append(_deck_item(entry, len(items), state, visible))

    return {
        "pack": pack,
        "track": track,
        "mode": mode,
        "filter": filter,
        "title": title,
        "count": len(items),
        "total": len(entries),
        "meta": meta,
        "items": items,
    }


def trial_pools() -> list[dict]:
    """Disjoint rating bands. Only IDs are needed to draw a trial in the browser."""
    bands = (
        (packs.P1_TAGGED, 0, 1200),
        (packs.P2_1, 1200, 1600),
        (packs.P3_1, 1600, 2000),
        (packs.P3_2, 2000, 3000),
    )
    return [
        {"pack": pack, "ids": [p["id"] for p in store.ordered(pack) if low <= p["rating"] < high]}
        for pack, low, high in bands
    ]
