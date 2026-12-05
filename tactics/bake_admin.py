"""Bake local Admin swaps, custom FEN puzzles, and notes into committed pack JSONs.

Once baked, commit the updated pack files and push to ``dev`` and ``main`` so
GitHub Pages reflects the curated positions and notes.
"""
from __future__ import annotations

import json
from pathlib import Path

from app.content import admin_state
from app.content.store import store
from app.domain import packs
from tactics.config import (
    PACK_FILES,
    PHASE1_LEARN_FILE,
    PHASE1_PACK_FILES,
    PREALIGNMENT_PACK_FILE,
)

TRANSIENT_FIELDS = ("pack", "slot_id", "swapped_from")


def _clean_pack_entry(entry: dict, *, note: dict[str, str]) -> dict:
    out = {k: v for k, v in entry.items() if k not in TRANSIENT_FIELDS}
    before = note.get("before", "").strip()
    after = note.get("after", "").strip()
    if before:
        out["note_before"] = before
    else:
        out.pop("note_before", None)
    if after:
        out["note_after"] = after
    else:
        out.pop("note_after", None)
    return out


def _effective_note(entry: dict, notes_map: dict[str, dict[str, str]]) -> dict[str, str]:
    pid = entry["id"]
    if pid in notes_map:
        return notes_map[pid]
    return {
        "before": str(entry.get("note_before") or ""),
        "after": str(entry.get("note_after") or ""),
    }


def _pack_paths() -> dict[str, Path]:
    paths: dict[str, Path] = {**PACK_FILES, **PHASE1_PACK_FILES}
    if PREALIGNMENT_PACK_FILE.exists():
        paths[packs.PRE] = PREALIGNMENT_PACK_FILE
    return paths


def bake_admin_to_packs(
    *,
    pack_paths: dict[str, Path] | None = None,
    learn_path: Path | None = None,
) -> dict:
    """Materialise active Admin swaps, custom puzzles, and notes into pack JSONs."""
    store.load()
    state = admin_state.snapshot()
    swaps = state.get("swaps", {})
    notes_map = state.get("notes", {})
    paths = pack_paths if pack_paths is not None else _pack_paths()
    learn_file = learn_path if learn_path is not None else PHASE1_LEARN_FILE

    updated_files: list[str] = []
    baked_swaps = 0
    baked_notes = 0

    for key, path in paths.items():
        if key not in store.packs or not path.exists():
            continue
        pack_swaps = swaps.get(key, {})
        current_ids = {p["id"] for p in store.entries(key)}
        has_note_edit = any(pid in notes_map for pid in current_ids)
        if not pack_swaps and not has_note_edit:
            continue

        payload = json.loads(path.read_text(encoding="utf-8"))
        new_puzzles: list[dict] = []
        for entry in store.entries(key):
            note = _effective_note(entry, notes_map)
            if entry["id"] in notes_map:
                baked_notes += 1
            new_puzzles.append(_clean_pack_entry(entry, note=note))

        payload["puzzles"] = new_puzzles
        if "meta" in payload and isinstance(payload["meta"], dict):
            ratings = [p["rating"] for p in new_puzzles]
            if "actual_lo" in payload["meta"] and ratings:
                payload["meta"]["actual_lo"] = min(ratings)
            if "actual_hi" in payload["meta"] and ratings:
                payload["meta"]["actual_hi"] = max(ratings)

        path.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        baked_swaps += len(pack_swaps)
        updated_files.append(path.name)

    learn_swaps = swaps.get(packs.LEARN, {})
    if learn_swaps and learn_file.exists():
        payload = json.loads(learn_file.read_text(encoding="utf-8"))
        by_track = {ch["track"]: ch for ch in store.phase1_chapters()}
        for ch_json in payload.get("chapters", []):
            live_ch = by_track.get(ch_json["track"])
            if not live_ch:
                continue
            ch_json["examples"] = [
                {k: v for k, v in ex.items() if k not in TRANSIENT_FIELDS}
                for ex in live_ch.get("examples", [])
            ]
        learn_file.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        baked_swaps += len(learn_swaps)
        updated_files.append(learn_file.name)

    if updated_files:
        admin_state.clear_published(updated_files)
        store.load()

    return {
        "swaps": baked_swaps,
        "notes": baked_notes,
        "files": updated_files,
    }
