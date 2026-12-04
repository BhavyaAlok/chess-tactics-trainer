"""Reads and writes of learner progress: states, attempts, sessions, rating."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from app.domain import packs

from . import rating, srs
from .connection import fetch_all, fetch_one, now_iso, transaction

STATE_COLUMNS = (
    "puzzle_id", "pack", "track", "attempts", "wrong", "wrong_moves", "solved",
    "revealed", "first_solved_at", "last_seen_at", "last_result", "best_time_ms",
    "total_time_ms", "hints", "box", "due_at", "streak",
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


def _insert_attempt(
    conn: sqlite3.Connection,
    *,
    state: dict,
    stored_result: str,
    clean_solve: bool,
    wrong_moves: int,
    hints: int,
    elapsed_ms: int,
    ply: int,
) -> None:
    conn.execute(
        """
        INSERT INTO attempts (
            puzzle_id, pack, track, created_at, result, correct, first_try,
            assisted, revealed, wrong_moves, hints, time_ms, ply
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            state["puzzle_id"],
            state["pack"],
            state["track"],
            state["last_seen_at"],
            stored_result,
            int(clean_solve),
            int(clean_solve),
            0,
            int(stored_result == "revealed"),
            max(0, wrong_moves),
            max(0, hints),
            max(0, elapsed_ms),
            ply,
        ),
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
        (state["last_seen_at"], after, delta, state["puzzle_id"], puzzle_rating),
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
    hints: int,
    wrong_moves: int,
    ply: int,
    puzzle_rating: int,
) -> dict:
    """Record one completed puzzle. Returns the new state and rating change.

    A puzzle counts as solved only when completed cleanly (no wrong moves or
    hints). Any wrong move, hint, or reveal records a mistake (box 1, due
    immediately) and scores 0.0 in Elo on the first ever completion.
    The user rating changes only on the first ever completion of a puzzle, so
    replaying solved puzzles cannot inflate it. Phase 0 is never rated.
    """
    clean_solve = result == "solved" and first_try
    stored_result = "missed" if (result == "solved" and not first_try) else result

    with transaction() as conn:
        row = conn.execute(
            "SELECT * FROM puzzle_state WHERE puzzle_id = ?", (puzzle_id,)
        ).fetchone()
        old = dict(row) if row else None

        state = srs.next_state(
            old,
            puzzle_id=puzzle_id,
            pack=pack,
            track=track,
            clean_solve=clean_solve,
            stored_result=stored_result,
            elapsed_ms=elapsed_ms,
            hints=hints,
            wrong_moves=wrong_moves,
            now=datetime.now(timezone.utc),
        )
        _upsert_state(conn, state)
        _insert_attempt(
            conn,
            state=state,
            stored_result=stored_result,
            clean_solve=clean_solve,
            wrong_moves=wrong_moves,
            hints=hints,
            elapsed_ms=elapsed_ms,
            ply=ply,
        )

        before = after = _current_rating(conn)
        delta = 0
        first_completion = old is None or old["attempts"] == 0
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


# ----------------------------------------------------------------- sessions


def record_session(
    *,
    pack: str | None,
    track: str | None,
    mode: str,
    started_at: str,
    total: int,
    solved: int,
    first_try: int,
    assisted: int,
    elapsed_ms: int,
) -> int:
    current = user_rating()
    with transaction() as conn:
        cur = conn.execute(
            """
            INSERT INTO sessions (
                pack, track, mode, started_at, ended_at, total, solved,
                first_try, assisted, elapsed_ms, rating_before, rating_after
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pack, track, mode, started_at, now_iso(), total, solved,
                first_try, assisted, elapsed_ms, current, current,
            ),
        )  # fmt: skip
        return int(cur.lastrowid)


# ------------------------------------------------------------ review queues


def _state_list(where: str, order: str, limit: int, args: tuple = ()) -> list[dict]:
    rows = fetch_all(
        f"SELECT * FROM puzzle_state WHERE {where} ORDER BY {order} LIMIT ?",
        (*args, limit),
    )
    return [dict(r) for r in rows]


def mistakes(limit: int = 500) -> list[dict]:
    return _state_list("wrong > 0 AND solved = 0", "last_seen_at DESC", limit)


def due_list(limit: int = 2000) -> list[dict]:
    return _state_list(
        "due_at IS NOT NULL AND due_at <= ?", "due_at ASC", limit, (now_iso(),)
    )


def solved_list(limit: int = 1000) -> list[dict]:
    return _state_list("solved = 1", "last_seen_at DESC", limit)


# ------------------------------------------------------------------ phase 0


def mark_phase0_example(chapter_key: str, example_id: str) -> None:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO phase0_learn_progress(chapter_key, example_id, completed_at) "
            "VALUES (?, ?, ?) ON CONFLICT(chapter_key, example_id) "
            "DO UPDATE SET completed_at = excluded.completed_at",
            (chapter_key, example_id, now_iso()),
        )


def phase0_completed_map() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for row in fetch_all("SELECT chapter_key, example_id FROM phase0_learn_progress"):
        out.setdefault(row["chapter_key"], set()).add(row["example_id"])
    return out
