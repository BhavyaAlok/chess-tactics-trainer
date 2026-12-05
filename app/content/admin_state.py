"""Persistent Admin Mode state: swaps, pending flags and an audit trail.

Edits live in ``data/admin.json`` rather than in the committed pack JSON, so the
original curriculum stays reproducible and every change can be reverted.
"""
from __future__ import annotations

import copy
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from tactics.config import ADMIN_PATH

PATH: Path = ADMIN_PATH
_lock = threading.RLock()
_state: dict | None = None


def _empty() -> dict:
    return {"version": 1, "swaps": {}, "pending": [], "custom": {}, "notes": {}, "audit": []}


def _normalise(raw: dict) -> dict:
    state = _empty()
    if isinstance(raw, dict):
        state["version"] = int(raw.get("version", 1) or 1)
        swaps = raw.get("swaps")
        if isinstance(swaps, dict):
            state["swaps"] = {
                str(pack): {
                    str(old): str(new)
                    for old, new in (mapping or {}).items()
                    if old and new
                }
                for pack, mapping in swaps.items()
                if isinstance(mapping, dict)
            }
        pending = raw.get("pending")
        if isinstance(pending, list):
            state["pending"] = sorted({str(x) for x in pending if x})
        custom = raw.get("custom")
        if isinstance(custom, dict):
            state["custom"] = {
                str(cid): copy.deepcopy(entry)
                for cid, entry in custom.items()
                if isinstance(entry, dict) and entry.get("start_fen") and entry.get("moves")
            }
        notes = raw.get("notes")
        if isinstance(notes, dict):
            cleaned_notes: dict[str, dict[str, str]] = {}
            for pid, entry in notes.items():
                if not isinstance(entry, dict) or not pid:
                    continue
                before = str(entry.get("before") or "").strip()
                after = str(entry.get("after") or "").strip()
                if before or after:
                    cleaned_notes[str(pid)] = {"before": before, "after": after}
            state["notes"] = cleaned_notes
        audit = raw.get("audit")
        if isinstance(audit, list):
            state["audit"] = [x for x in audit if isinstance(x, dict)][-1000:]
    return state


def load() -> dict:
    global _state
    with _lock:
        if _state is None:
            if PATH.exists():
                try:
                    _state = _normalise(json.loads(PATH.read_text(encoding="utf-8")))
                except (json.JSONDecodeError, OSError, TypeError, ValueError):
                    _state = _empty()
            else:
                _state = _empty()
        return _state


def snapshot() -> dict:
    with _lock:
        return copy.deepcopy(load())


def _persist() -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = PATH.with_name(PATH.name + ".tmp")
    tmp.write_text(
        json.dumps(load(), ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    os.replace(tmp, PATH)


def _audit(action: str, **fields) -> None:
    load()["audit"].append(
        {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "action": action, **fields}
    )
    load()["audit"] = load()["audit"][-1000:]


def all_swaps() -> dict[str, dict[str, str]]:
    with _lock:
        return copy.deepcopy(load()["swaps"])


def swaps_for(pack: str) -> dict[str, str]:
    with _lock:
        return dict(load()["swaps"].get(pack, {}))


def pending_ids() -> set[str]:
    with _lock:
        return set(load()["pending"])


def is_pending(puzzle_id: str) -> bool:
    return puzzle_id in pending_ids()


def set_pending(puzzle_id: str, pending: bool, *, note: str = "") -> None:
    with _lock:
        state = load()
        values = set(state["pending"])
        if pending:
            values.add(puzzle_id)
        else:
            values.discard(puzzle_id)
        state["pending"] = sorted(values)
        _audit(
            "pending" if pending else "unpending",
            puzzle_id=puzzle_id,
            note=note,
        )
        _persist()


def apply_swap(
    pack: str,
    old_id: str,
    new_id: str,
    *,
    old_rating: int | None = None,
    new_rating: int | None = None,
) -> None:
    with _lock:
        state = load()
        mapping = state["swaps"].setdefault(pack, {})
        mapping[old_id] = new_id
        _audit(
            "swap",
            pack=pack,
            old_id=old_id,
            new_id=new_id,
            old_rating=old_rating,
            new_rating=new_rating,
        )
        _persist()


def remove_swap(pack: str, old_id: str) -> bool:
    with _lock:
        state = load()
        mapping = state["swaps"].get(pack, {})
        existed = old_id in mapping
        if existed:
            del mapping[old_id]
            if not mapping:
                state["swaps"].pop(pack, None)
            _audit("restore", pack=pack, old_id=old_id)
            _persist()
        return existed


def get_custom(puzzle_id: str) -> dict | None:
    with _lock:
        entry = load()["custom"].get(puzzle_id)
        return copy.deepcopy(entry) if entry else None


def put_custom(entry: dict) -> str:
    """Store a user-written FEN puzzle and return its id."""
    with _lock:
        state = load()
        puzzle_id = str(entry["id"])
        state["custom"][puzzle_id] = copy.deepcopy(entry)
        _audit(
            "custom",
            puzzle_id=puzzle_id,
            rating=entry.get("rating"),
            fen=entry.get("start_fen"),
        )
        _persist()
        return puzzle_id


def get_note(puzzle_id: str) -> dict[str, str]:
    with _lock:
        entry = load()["notes"].get(puzzle_id) or {}
        return {
            "before": str(entry.get("before") or ""),
            "after": str(entry.get("after") or ""),
        }


def note_for(puzzle: dict) -> dict[str, str]:
    """Effective note: local ``admin.json`` edit if present, else baked pack note."""
    with _lock:
        notes = load()["notes"]
        pid = str(puzzle.get("id") or "")
        if pid in notes:
            entry = notes[pid]
            return {
                "before": str(entry.get("before") or ""),
                "after": str(entry.get("after") or ""),
            }
    return {
        "before": str(puzzle.get("note_before") or ""),
        "after": str(puzzle.get("note_after") or ""),
    }


def clear_published(files: list[str]) -> None:
    """Clear swaps, custom entries, and notes after baking them into pack JSONs."""
    with _lock:
        state = load()
        state["swaps"] = {}
        state["custom"] = {}
        state["notes"] = {}
        _audit("publish", note=", ".join(files))
        _persist()


def set_note(puzzle_id: str, before: str = "", after: str = "") -> dict[str, str]:
    clean_before = (before or "").strip()
    clean_after = (after or "").strip()
    with _lock:
        state = load()
        if clean_before or clean_after:
            state["notes"][puzzle_id] = {"before": clean_before, "after": clean_after}
        else:
            state["notes"].pop(puzzle_id, None)
        _audit(
            "note",
            puzzle_id=puzzle_id,
            has_before=bool(clean_before),
            has_after=bool(clean_after),
        )
        _persist()
        return {"before": clean_before, "after": clean_after}


def reset() -> None:
    global _state
    with _lock:
        _state = _empty()
        if PATH.exists():
            PATH.unlink()
