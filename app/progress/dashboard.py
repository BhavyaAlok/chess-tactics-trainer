"""Aggregated progress numbers for the dashboard, stats and Phase 1 hub."""
from __future__ import annotations

from collections.abc import Iterable

from app.domain import packs

from .connection import fetch_all
from .repository import all_states, phase1_completed_map, user_rating, get_meta


def _is_open_mistake(state: dict) -> bool:
    return state["times_failed"] > 0 and state["recovery_count"] < 2


def _counts(rows: Iterable[dict]) -> dict[str, int]:
    rows = list(rows)
    return {
        "attempted": len(rows),
        "solved": sum(1 for s in rows if s["status"] == "solved"),
        "mistakes": sum(1 for s in rows if _is_open_mistake(s)),
    }


def summarize_states(
    states: dict[str, dict],
    pack_totals: dict[str, int],
    *,
    active_ids: set[str] | None = None,
) -> dict:
    """Counts derived from active ``puzzle_state`` rows (swapped/removed IDs excluded)."""
    all_rows = list(states.values())
    rows = (
        all_rows
        if active_ids is None
        else [s for s in all_rows if s["puzzle_id"] in active_ids]
    )
    known = [s for s in rows if s["first_result"]]
    per_pack = {
        pack: {"total": total, **_counts(s for s in rows if s["pack"] == pack)}
        for pack, total in pack_totals.items()
    }
    per_track: dict[str, dict] = {}
    for state in rows:
        if state["pack"] != packs.P2_1 or not state["track"]:
            continue
        bucket = per_track.setdefault(
            state["track"], {"attempted": 0, "solved": 0, "mistakes": 0}
        )
        bucket["attempted"] += 1
        bucket["solved"] += int(bool(state["status"] == "solved"))
        bucket["mistakes"] += int(_is_open_mistake(state))
    return {
        **_counts(rows),
        "accuracy": sum(s["first_result"] == "solved" for s in known) / len(known) if known else None,
        "resolved": sum(bool(s["times_failed"]) and s["recovery_count"] == 2 for s in rows),
        "per_pack": per_pack,
        "per_track": per_track,
    }


def _dicts(query: str) -> list[dict]:
    return [dict(r) for r in fetch_all(query)]


def dashboard(pack_totals: dict[str, int]) -> dict:
    from app.content.store import store

    active_ids = store.effective_ids() if store.packs else None
    summary = summarize_states(
        all_states(), pack_totals, active_ids=active_ids
    )
    from .portability import collection_rows
    records = [r["data"] for r in collection_rows()]
    total = int(get_meta("extra_ms", "0")) + sum(r.get("lifetime_ms", 0) for r in records)
    return {
        "rating": user_rating(),
        **summary,
        "total_time_ms": total,
        "rating_history": _dicts(
            "SELECT created_at, rating, delta FROM rating_history ORDER BY id DESC LIMIT 300"
        )[::-1],

    }


def phase1_summary(phase1_totals: dict[str, int]) -> dict:
    from app.content.store import store

    completed = phase1_completed_map()
    if store.learn_examples_by_id:
        active_ex = set(store.learn_examples_by_id)
        completed = {
            k: ids & active_ex for k, ids in completed.items() if ids & active_ex
        }

    active_ids = store.effective_ids() if store.packs else None
    states = [
        s
        for s in all_states().values()
        if active_ids is None or s["puzzle_id"] in active_ids
    ]
    per_pack = {}
    for pack, total in phase1_totals.items():
        counts = _counts(s for s in states if s["pack"] == pack)
        per_pack[pack] = {
            "total": total,
            "attempted": counts["attempted"],
            "solved": counts["solved"],
            "mistakes": counts["mistakes"],
        }
    return {
        "learn_completed": sum(len(v) for v in completed.values()),
        "completed_by_chapter": completed,
        "per_pack": per_pack,
    }
