"""Deck building: which puzzles a play session contains and how they are shown."""
from __future__ import annotations

from fastapi import HTTPException

from app import progress
from app.content.store import store
from app.domain import packs
from tactics.config import PART1_TRACKS

_REVIEW_SOURCES = {
    "mistakes": progress.mistakes,
    "due": progress.due_list,
    "solved": progress.solved_list,
}
REVIEW_LIMIT = 2000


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
        return f"{packs.PACK_TITLES[pack]} · Set {set_no}"
    if pack == packs.P2_1 and track == "all":
        return "2.1 · All Thematic Practice"
    if pack == packs.P2_1 and track:
        return f"2.1 · {track_label(track)}"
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
        if pack == packs.PRE:
            limit = store.meta(packs.PRE).get("time_limit_seconds", 600)
            subtitle = (
                f"Rated set {set_no} of {len(sets)} · {info['count']} puzzles · "
                f"{limit // 60}:00 per puzzle."
            )
        elif packs.shows_rating(pack) and info.get("min_rating") is not None:
            subtitle = (
                f"Set {set_no} of {len(sets)} · {info['count']} puzzles · "
                f"ascending {info['min_rating']}–{info['max_rating']} (themes hidden)."
            )
        else:
            subtitle = (
                f"Set {set_no} of {len(sets)} · {info['count']} puzzles · "
                "ratings and themes hidden until solved."
            )
        return deck_title(pack, track, set_no), subtitle, set_no
    return deck_title(pack, track), packs.PACK_SUBTITLES[pack], None


def puzzle_status(state: dict | None) -> str:
    if state is None:
        return "new"
    for flag in ("solved", "wrong", "revealed"):
        if state[flag]:
            return flag
    return "seen"


def matches_filter(state: dict | None, name: str, now: str) -> bool:
    """Whether a puzzle with ``state`` belongs to the deck filter ``name``."""
    solved = bool(state and state["solved"])
    if name == "new":
        return state is None
    if name == "unsolved":
        return not solved
    if name == "solved":
        return solved
    if name == "wrong":
        return bool(state and state["wrong"]) and not solved
    if name == "revealed":
        return bool(state and state["revealed"]) and not solved
    if name == "due":
        return bool(state and state["due_at"] and state["due_at"] <= now)
    return True


def _review_entries(mode: str) -> list[dict]:
    rows = _REVIEW_SOURCES[mode](REVIEW_LIMIT)
    return [p for p in (store.get(r["puzzle_id"]) for r in rows) if p]


def _deck_item(entry: dict, index: int, state: dict | None, visible: str) -> dict:
    reveal = state is not None and packs.reveals_when_tried(visible)
    show_themes = packs.shows_themes(visible, reveal=reveal)
    return {
        "id": entry["id"],
        "index": index,
        "rating": entry["rating"] if packs.shows_rating(visible, reveal=reveal) else None,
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
    now = progress.now_iso()
    pack = packs.normalize_pack(pack)

    if mode in packs.REVIEW_MODES:
        entries = _review_entries(mode)
        title = packs.MODE_TITLES[mode]
        pack, meta, filter_applies = None, {}, False
    else:
        if pack not in store.packs:
            raise HTTPException(404, "unknown pack")
        if pack in packs.SET_PACKS:
            set_no = resolve_set(pack, set_no)
        entries = store.ordered(pack, track, set_no)
        if pack == packs.P2_1 and track and track != "all" and not entries:
            raise HTTPException(404, "unknown track")
        title = deck_title(pack, track, set_no)
        meta, filter_applies = store.meta(pack), True

    visible = pack or packs.MIXED_VIEW
    items: list[dict] = []
    for entry in entries:
        state = states.get(entry["id"])
        if filter_applies and not matches_filter(state, filter, now):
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
