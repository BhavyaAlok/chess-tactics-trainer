"""Reads and writes of learner progress: states, collections, rating."""
from __future__ import annotations

import sqlite3
import json

from app.domain import packs

from . import rating
from .connection import fetch_all, fetch_one, now_iso, transaction

STATE_COLUMNS = (
    "puzzle_id", "pack", "track", "status", "first_result", "first_time_ms",
    "latest_time_ms", "times_failed", "last_solved_at", "last_played_at", "recovery_count",
)  # fmt: skip


# ---------------------------------------------------------------- meta / rating


def get_meta(key: str, default: str | None = None) -> str | None:
    row = fetch_one("SELECT value FROM meta WHERE key = ?", (key,))
    return row["value"] if row else default


def _put_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def set_meta(key: str, value: str) -> None:
    with transaction() as conn:
        _put_meta(conn, key, value)


def _parse_rating(raw: str | None) -> int:
    try:
        return int(raw) if raw else rating.START_RATING
    except ValueError:
        return rating.START_RATING


def user_rating() -> int:
    return _parse_rating(get_meta("user_rating"))


# ------------------------------------------------------------------- states


def all_states() -> dict[str, dict]:
    return {row["puzzle_id"]: dict(row) for row in fetch_all("SELECT * FROM puzzle_state")}


def get_state(puzzle_id: str) -> dict | None:
    row = fetch_one("SELECT * FROM puzzle_state WHERE puzzle_id = ?", (puzzle_id,))
    return dict(row) if row else None


def _upsert_state(conn: sqlite3.Connection, state: dict) -> None:
    columns = ", ".join(STATE_COLUMNS)
    marks = ", ".join("?" for _ in STATE_COLUMNS)
    updates = ", ".join(f"{c}=excluded.{c}" for c in STATE_COLUMNS if c != "puzzle_id")
    conn.execute(
        f"INSERT INTO puzzle_state ({columns}) VALUES ({marks}) "
        f"ON CONFLICT(puzzle_id) DO UPDATE SET {updates}",
        tuple(state[c] for c in STATE_COLUMNS),
    )


def _rate_first_completion(
    conn: sqlite3.Connection,
    *,
    state: dict,
    stored_result: str,
    clean_solve: bool,
    puzzle_rating: int,
) -> tuple[int, int, int]:
    """Apply Elo for a puzzle's first ever completion; returns before/after/delta."""
    before = _current_rating(conn)
    score = rating.score_for(clean_solve=clean_solve, stored_result=stored_result)
    if score is None:
        return before, before, 0
    delta, after = rating.rating_change(
        rating=before, puzzle_rating=puzzle_rating, pack=state["pack"], score=score
    )
    _put_meta(conn, "user_rating", str(after))
    conn.execute(
        "INSERT INTO rating_history(created_at, rating, delta, puzzle_id, puzzle_rating) "
        "VALUES (?, ?, ?, ?, ?)",
        (state["last_played_at"], after, delta, state["puzzle_id"], puzzle_rating),
    )
    return before, after, delta


def _current_rating(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM meta WHERE key = 'user_rating'").fetchone()
    return _parse_rating(row["value"] if row else None)


def record_completion(
    *,
    puzzle_id: str,
    pack: str,
    track: str | None,
    result: str,
    first_try: bool,
    elapsed_ms: int,
    puzzle_rating: int,
    changes: list[dict] | None = None,
    practice_only: bool = False,
) -> dict:
    clean_solve = result == "solved" and first_try
    stored_result = "solved" if clean_solve else "failed"
    with transaction() as conn:
        apply_changes(conn, changes or [])
        if practice_only:
            return {}
        old = get_state(puzzle_id) or {}
        now = now_iso()
        failures = old.get("times_failed", 0)
        state = dict(
            puzzle_id=puzzle_id, pack=pack, track=track, status=stored_result,
            first_result=old.get("first_result", stored_result),
            first_time_ms=old.get("first_time_ms", elapsed_ms), latest_time_ms=elapsed_ms,
            times_failed=failures + int(not clean_solve),
            last_solved_at=now if clean_solve else old.get("last_solved_at"),
            last_played_at=now,
            recovery_count=min(2, old.get("recovery_count", 0) + 1) if failures and clean_solve else 0,
        )
        _upsert_state(conn, state)
        if not changes:
            _put_meta(conn, "extra_ms", str(int(get_meta("extra_ms", "0")) + elapsed_ms))
        before = after = _current_rating(conn)
        delta = 0
        first_completion = not old
        if first_completion and packs.is_rated(pack):
            before, after, delta = _rate_first_completion(
                conn,
                state=state,
                stored_result=stored_result,
                clean_solve=clean_solve,
                puzzle_rating=puzzle_rating,
            )

    return {
        "state": state,
        "rating_before": before,
        "rating_after": after,
        "delta": delta,
    }


def apply_changes(conn, changes):
    """Reject stale tabs before overwriting a collection. Called inside a transaction."""
    from fastapi import HTTPException
    from .portability import validate_collection
    for change in changes:
        try:
            validate_collection(change)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        key, revision = change["key"], change["revision"]
        row = conn.execute("SELECT revision FROM collections WHERE key=?", (key,)).fetchone()
        if (row[0] if row else 0) != revision:
            raise HTTPException(409, "Progress changed in another tab. Reload to continue.")
        conn.execute("INSERT OR REPLACE INTO collections VALUES (?,?,?)",
                     (key, revision + 1, json.dumps(change["data"], separators=(",", ":"))))


def mistakes(limit: int = 100000) -> list[dict]:
    return [dict(r) for r in fetch_all(
        "SELECT * FROM puzzle_state WHERE times_failed > 0 AND recovery_count < 2 "
        "ORDER BY times_failed DESC, last_played_at DESC LIMIT ?", (limit,)
    )]


# ------------------------------------------------------------------ phase 1


def mark_phase1_example(chapter_key: str, example_id: str) -> None:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO phase0_learn_progress(chapter_key, example_id, completed_at) "
            "VALUES (?, ?, ?) ON CONFLICT(chapter_key, example_id) "
            "DO UPDATE SET completed_at = excluded.completed_at",
            (chapter_key, example_id, now_iso()),
        )


def phase1_completed_map() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for row in fetch_all("SELECT chapter_key, example_id FROM phase0_learn_progress"):
        out.setdefault(row["chapter_key"], set()).add(row["example_id"])
    return out
