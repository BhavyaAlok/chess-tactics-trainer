"""Leitner-box spaced repetition and the per-puzzle state transition."""
from __future__ import annotations

from datetime import datetime, timedelta

MAX_BOX = 6
BOX_DAYS = {0: 0, 1: 1, 2: 3, 3: 7, 4: 14, 5: 30, 6: 60}
# Boxes at or above this count a puzzle as "mastered" on the dashboard.
MASTERED_BOX = 4

MISSED_RESULTS = ("missed", "revealed", "wrong")


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def schedule(
    *,
    old: dict | None,
    clean_solve: bool,
    stored_result: str,
    now: datetime,
) -> tuple[int, int, str]:
    """Return ``(box, streak, due_at)`` after one completion.

    A clean solve climbs one box and is next due after that box's interval. Any
    miss falls back to box 1 and is due again immediately.
    """
    if clean_solve:
        box = min((old["box"] if old else 0) + 1, MAX_BOX)
        streak = (old["streak"] if old else 0) + 1
        return box, streak, _iso(now + timedelta(days=BOX_DAYS.get(box, 1)))
    if stored_result in MISSED_RESULTS or not old:
        due = _iso(now)
    else:
        due = old["due_at"]
    return 1, 0, due


def next_state(
    old: dict | None,
    *,
    puzzle_id: str,
    pack: str,
    track: str | None,
    clean_solve: bool,
    stored_result: str,
    elapsed_ms: int,
    hints: int,
    wrong_moves: int,
    now: datetime,
) -> dict:
    """Fold one completion into a ``puzzle_state`` row (``old`` may be None)."""
    created = _iso(now)
    prev = old or {}
    box, streak, due_at = schedule(
        old=old, clean_solve=clean_solve, stored_result=stored_result, now=now
    )

    best_time = prev.get("best_time_ms")
    if clean_solve and elapsed_ms > 0:
        best_time = elapsed_ms if best_time is None else min(best_time, elapsed_ms)

    first_solved_at = prev.get("first_solved_at")
    if clean_solve and not first_solved_at:
        first_solved_at = created

    return {
        "puzzle_id": puzzle_id,
        "pack": pack,
        "track": track,
        "attempts": prev.get("attempts", 0) + 1,
        "wrong": prev.get("wrong", 0) + (0 if clean_solve else 1),
        "wrong_moves": prev.get("wrong_moves", 0) + max(0, wrong_moves),
        "solved": int(bool(prev.get("solved")) or clean_solve),
        "revealed": int(bool(prev.get("revealed")) or stored_result == "revealed"),
        "first_solved_at": first_solved_at,
        "last_seen_at": created,
        "last_result": stored_result,
        "best_time_ms": best_time,
        "total_time_ms": prev.get("total_time_ms", 0) + max(0, elapsed_ms),
        "hints": prev.get("hints", 0) + max(0, hints),
        "box": box,
        "due_at": due_at,
        "streak": streak,
    }
