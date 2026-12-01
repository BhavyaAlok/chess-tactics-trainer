"""SQLite progress store: puzzle states, attempts, sessions, rating."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tactics.config import PROGRESS_DB

DB_PATH = PROGRESS_DB
_lock = threading.RLock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS puzzle_state (
    puzzle_id TEXT PRIMARY KEY,
    pack TEXT NOT NULL,
    track TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    wrong INTEGER NOT NULL DEFAULT 0,
    wrong_moves INTEGER NOT NULL DEFAULT 0,
    solved INTEGER NOT NULL DEFAULT 0,
    revealed INTEGER NOT NULL DEFAULT 0,
    first_solved_at TEXT,
    last_seen_at TEXT NOT NULL,
    last_result TEXT,
    best_time_ms INTEGER,
    total_time_ms INTEGER NOT NULL DEFAULT 0,
    hints INTEGER NOT NULL DEFAULT 0,
    box INTEGER NOT NULL DEFAULT 0,
    due_at TEXT,
    streak INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_state_due ON puzzle_state(due_at);
CREATE INDEX IF NOT EXISTS idx_state_pack ON puzzle_state(pack, track);

CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    puzzle_id TEXT NOT NULL,
    pack TEXT NOT NULL,
    track TEXT,
    created_at TEXT NOT NULL,
    result TEXT NOT NULL,
    correct INTEGER NOT NULL,
    first_try INTEGER NOT NULL DEFAULT 0,
    assisted INTEGER NOT NULL DEFAULT 0,
    revealed INTEGER NOT NULL DEFAULT 0,
    wrong_moves INTEGER NOT NULL DEFAULT 0,
    hints INTEGER NOT NULL DEFAULT 0,
    time_ms INTEGER,
    ply INTEGER
);
CREATE INDEX IF NOT EXISTS idx_attempts_puzzle ON attempts(puzzle_id);
CREATE INDEX IF NOT EXISTS idx_attempts_created ON attempts(created_at);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack TEXT,
    track TEXT,
    mode TEXT,
    started_at TEXT NOT NULL,
    ended_at TEXT NOT NULL,
    total INTEGER NOT NULL DEFAULT 0,
    solved INTEGER NOT NULL DEFAULT 0,
    first_try INTEGER NOT NULL DEFAULT 0,
    assisted INTEGER NOT NULL DEFAULT 0,
    elapsed_ms INTEGER NOT NULL DEFAULT 0,
    rating_before INTEGER,
    rating_after INTEGER
);

CREATE TABLE IF NOT EXISTS rating_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    rating INTEGER NOT NULL,
    delta INTEGER NOT NULL,
    puzzle_id TEXT,
    puzzle_rating INTEGER
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS phase0_learn_progress (
    chapter_key TEXT NOT NULL,
    example_id TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    PRIMARY KEY (chapter_key, example_id)
);
"""

BOX_DAYS = {0: 0, 1: 1, 2: 3, 3: 7, 4: 14, 5: 30, 6: 60}
K_FACTOR = 24
K_FACTOR_P1 = 2
START_RATING = 1500


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA synchronous=NORMAL")
        _conn.execute("PRAGMA foreign_keys=ON")
        _conn.executescript(SCHEMA)
        _conn.commit()
    return _conn


def init() -> None:
    with _lock:
        _connect()


def close() -> None:
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
            _conn = None


def _conn_row(query: str, args: tuple = ()) -> sqlite3.Row | None:
    with _lock:
        return _connect().execute(query, args).fetchone()


def _rows(query: str, args: tuple = ()) -> list[sqlite3.Row]:
    with _lock:
        return list(_connect().execute(query, args).fetchall())


def get_meta(key: str, default: str | None = None) -> str | None:
    row = _conn_row("SELECT value FROM meta WHERE key = ?", (key,))
    return row["value"] if row else default


def set_meta(key: str, value: str) -> None:
    with _lock:
        conn = _connect()
        conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        conn.commit()


def user_rating() -> int:
    try:
        return int(get_meta("user_rating", str(START_RATING)) or START_RATING)
    except ValueError:
        return START_RATING


def _expected(user: int, puzzle: int) -> float:
    return 1.0 / (1.0 + 10.0 ** ((puzzle - user) / 400.0))


def all_states() -> dict[str, dict]:
    return {row["puzzle_id"]: dict(row) for row in _rows("SELECT * FROM puzzle_state")}


def get_state(puzzle_id: str) -> dict | None:
    row = _conn_row("SELECT * FROM puzzle_state WHERE puzzle_id = ?", (puzzle_id,))
    return dict(row) if row else None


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
    replaying solved puzzles cannot inflate it.
    """
    clean_solve = result == "solved" and first_try
    stored_result = "missed" if (result == "solved" and not first_try) else result
    solved = clean_solve
    revealed = stored_result == "revealed"
    created = now_iso()

    with _lock:
        conn = _connect()
        with conn:
            old = conn.execute(
                "SELECT * FROM puzzle_state WHERE puzzle_id = ?", (puzzle_id,)
            ).fetchone()
            old = dict(old) if old else None

            attempts = (old["attempts"] if old else 0) + 1
            wrong = (old["wrong"] if old else 0) + (0 if clean_solve else 1)
            total_wrong_moves = (old["wrong_moves"] if old else 0) + max(0, wrong_moves)
            total_hints = (old["hints"] if old else 0) + max(0, hints)
            total_time = (old["total_time_ms"] if old else 0) + max(0, elapsed_ms)
            was_solved = bool(old["solved"]) if old else False

            if clean_solve:
                box = min((old["box"] if old else 0) + 1, 6)
                streak = (old["streak"] if old else 0) + 1
                due = (
                    datetime.now(timezone.utc) + timedelta(days=BOX_DAYS.get(box, 1))
                ).isoformat(timespec="seconds")
            else:
                box = 1
                streak = 0
                if stored_result in ("missed", "revealed", "wrong"):
                    # Missed or revealed puzzles are available for review at once.
                    due = created
                elif old:
                    due = old["due_at"]
                else:
                    due = created

            best_time = old["best_time_ms"] if old else None
            if clean_solve and elapsed_ms > 0:
                best_time = (
                    min(best_time, elapsed_ms) if best_time is not None else elapsed_ms
                )

            first_solved_at = old["first_solved_at"] if old else None
            if clean_solve and not first_solved_at:
                first_solved_at = created

            conn.execute(
                """
                INSERT INTO puzzle_state (
                    puzzle_id, pack, track, attempts, wrong, wrong_moves, solved,
                    revealed, first_solved_at, last_seen_at, last_result,
                    best_time_ms, total_time_ms, hints, box, due_at, streak
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(puzzle_id) DO UPDATE SET
                    pack=excluded.pack, track=excluded.track,
                    attempts=excluded.attempts, wrong=excluded.wrong,
                    wrong_moves=excluded.wrong_moves, solved=excluded.solved,
                    revealed=excluded.revealed, first_solved_at=excluded.first_solved_at,
                    last_seen_at=excluded.last_seen_at, last_result=excluded.last_result,
                    best_time_ms=excluded.best_time_ms, total_time_ms=excluded.total_time_ms,
                    hints=excluded.hints, box=excluded.box, due_at=excluded.due_at,
                    streak=excluded.streak
                """,
                (
                    puzzle_id,
                    pack,
                    track,
                    attempts,
                    wrong,
                    total_wrong_moves,
                    int(was_solved or clean_solve),
                    int((old["revealed"] if old else 0) or revealed),
                    first_solved_at,
                    created,
                    stored_result,
                    best_time,
                    total_time,
                    total_hints,
                    box,
                    due,
                    streak,
                ),
            )
            conn.execute(
                """
                INSERT INTO attempts (
                    puzzle_id, pack, track, created_at, result, correct, first_try,
                    assisted, revealed, wrong_moves, hints, time_ms, ply
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    puzzle_id,
                    pack,
                    track,
                    created,
                    stored_result,
                    int(clean_solve),
                    int(clean_solve),
                    0,
                    int(revealed),
                    max(0, wrong_moves),
                    max(0, hints),
                    max(0, elapsed_ms),
                    ply,
                ),
            )

            rating_before = user_rating()
            rating_after = rating_before
            delta = 0
            if (old is None or old["attempts"] == 0) and not pack.startswith("p0_"):
                if clean_solve:
                    score = 1.0
                elif stored_result == "skipped":
                    score = None
                else:
                    score = 0.0
                if score is not None:
                    k_factor = K_FACTOR_P1 if pack == "p1" else K_FACTOR
                    delta = round(k_factor * (score - _expected(rating_before, puzzle_rating)))
                    rating_after = max(400, min(3000, rating_before + delta))
                    conn.execute(
                        "INSERT INTO meta(key, value) VALUES('user_rating', ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (str(rating_after),),
                    )
                    conn.execute(
                        "INSERT INTO rating_history(created_at, rating, delta, puzzle_id, puzzle_rating) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (created, rating_after, delta, puzzle_id, puzzle_rating),
                    )

            new_state = dict(
                conn.execute(
                    "SELECT * FROM puzzle_state WHERE puzzle_id = ?", (puzzle_id,)
                ).fetchone()
            )

    return {
        "state": new_state,
        "rating_before": rating_before,
        "rating_after": rating_after,
        "delta": delta,
    }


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
    ended = now_iso()
    rating = user_rating()
    with _lock:
        conn = _connect()
        with conn:
            cur = conn.execute(
                """
                INSERT INTO sessions (
                    pack, track, mode, started_at, ended_at, total, solved,
                    first_try, assisted, elapsed_ms, rating_before, rating_after
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pack,
                    track,
                    mode,
                    started_at,
                    ended,
                    total,
                    solved,
                    first_try,
                    assisted,
                    elapsed_ms,
                    rating,
                    rating,
                ),
            )
            return int(cur.lastrowid)


def dashboard(pack_totals: dict[str, int]) -> dict:
    rating = user_rating()
    now = now_iso()
    states = all_states()
    attempted = len(states)
    solved = sum(1 for s in states.values() if s["solved"])
    revealed = sum(1 for s in states.values() if s["revealed"] and not s["solved"])
    mistakes = sum(1 for s in states.values() if s["wrong"] and not s["solved"])
    due = sum(1 for s in states.values() if s["due_at"] and s["due_at"] <= now)
    mastered = sum(1 for s in states.values() if s["box"] >= 4)
    total_time = sum(s["total_time_ms"] for s in states.values())

    per_pack = {}
    for pack, total in pack_totals.items():
        rows = [s for s in states.values() if s["pack"] == pack]
        per_pack[pack] = {
            "total": total,
            "attempted": len(rows),
            "solved": sum(1 for s in rows if s["solved"]),
            "revealed": sum(1 for s in rows if s["revealed"] and not s["solved"]),
            "mistakes": sum(1 for s in rows if s["wrong"] and not s["solved"]),
        }

    per_track: dict[str, dict] = {}
    for s in states.values():
        if s["pack"] != "p1" or not s["track"]:
            continue
        t = per_track.setdefault(
            s["track"], {"attempted": 0, "solved": 0, "revealed": 0, "mistakes": 0}
        )
        t["attempted"] += 1
        t["solved"] += int(bool(s["solved"]))
        t["revealed"] += int(bool(s["revealed"]) and not s["solved"])
        t["mistakes"] += int(bool(s["wrong"]) and not s["solved"])

    attempts = _rows(
        "SELECT COUNT(*) n, SUM(correct) correct, SUM(first_try) first_try, "
        "SUM(assisted) assisted, SUM(time_ms) time_ms FROM attempts"
    )
    a = dict(attempts[0]) if attempts else {}
    total_attempts = a.get("n") or 0
    correct_attempts = a.get("correct") or 0

    sessions = [
        dict(r)
        for r in _rows("SELECT * FROM sessions ORDER BY id DESC LIMIT 12")
    ]
    history = [
        dict(r)
        for r in _rows(
            "SELECT created_at, rating, delta FROM rating_history ORDER BY id DESC LIMIT 300"
        )
    ][::-1]
    recent = [
        dict(r)
        for r in _rows("SELECT * FROM attempts ORDER BY id DESC LIMIT 25")
    ]

    return {
        "rating": rating,
        "attempted": attempted,
        "solved": solved,
        "revealed": revealed,
        "mistakes": mistakes,
        "due": due,
        "mastered": mastered,
        "total_time_ms": total_time,
        "accuracy": (correct_attempts / total_attempts) if total_attempts else None,
        "first_try_rate": (
            (a.get("first_try") or 0) / total_attempts if total_attempts else None
        ),
        "attempts": total_attempts,
        "per_pack": per_pack,
        "per_track": per_track,
        "sessions": sessions,
        "rating_history": history,
        "recent": recent,
    }


def mistakes(limit: int = 500) -> list[dict]:
    return [
        dict(r)
        for r in _rows(
            "SELECT * FROM puzzle_state WHERE wrong > 0 AND solved = 0 "
            "ORDER BY last_seen_at DESC LIMIT ?",
            (limit,),
        )
    ]


def due_list(limit: int = 2000) -> list[dict]:
    return [
        dict(r)
        for r in _rows(
            "SELECT * FROM puzzle_state WHERE due_at IS NOT NULL AND due_at <= ? "
            "ORDER BY due_at ASC LIMIT ?",
            (now_iso(), limit),
        )
    ]


def solved_list(limit: int = 1000) -> list[dict]:
    return [
        dict(r)
        for r in _rows(
            "SELECT * FROM puzzle_state WHERE solved = 1 "
            "ORDER BY last_seen_at DESC LIMIT ?",
            (limit,),
        )
    ]


def mark_phase0_example(chapter_key: str, example_id: str) -> None:
    completed_at = now_iso()
    with _lock:
        conn = _connect()
        with conn:
            conn.execute(
                "INSERT INTO phase0_learn_progress(chapter_key, example_id, completed_at) "
                "VALUES (?, ?, ?) "
                "ON CONFLICT(chapter_key, example_id) DO UPDATE SET completed_at = excluded.completed_at",
                (chapter_key, example_id, completed_at),
            )


def phase0_completed_map() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for row in _rows("SELECT chapter_key, example_id FROM phase0_learn_progress"):
        out.setdefault(row["chapter_key"], set()).add(row["example_id"])
    return out


def phase0_summary(phase0_totals: dict[str, int]) -> dict:
    completed = phase0_completed_map()
    states = all_states()
    per_pack = {}
    for pack, total in phase0_totals.items():
        rows = [s for s in states.values() if s["pack"] == pack]
        per_pack[pack] = {
            "total": total,
            "attempted": len(rows),
            "solved": sum(1 for s in rows if s["solved"]),
            "mistakes": sum(1 for s in rows if s["wrong"] and not s["solved"]),
        }
    return {
        "learn_completed": sum(len(v) for v in completed.values()),
        "completed_by_chapter": completed,
        "per_pack": per_pack,
    }


TABLES = (
    "puzzle_state",
    "attempts",
    "sessions",
    "rating_history",
    "meta",
    "phase0_learn_progress",
)


def export_all() -> dict:
    return {
        "version": 1,
        "exported_at": now_iso(),
        "tables": {t: [dict(r) for r in _rows(f"SELECT * FROM {t}")] for t in TABLES},
    }


def import_all(data: dict) -> dict:
    if not isinstance(data, dict):
        raise ValueError("not a valid export file")
    tables = data.get("tables")
    if not isinstance(tables, dict):
        raise ValueError("not a valid export file")
    counts = {}
    with _lock:
        conn = _connect()
        with conn:
            for table in TABLES:
                rows = tables.get(table, [])
                conn.execute(f"DELETE FROM {table}")
                if not rows:
                    counts[table] = 0
                    continue
                cols = list(rows[0].keys())
                allowed = {
                    r["name"]
                    for r in conn.execute(f"PRAGMA table_info({table})").fetchall()
                }
                if not set(cols) <= allowed:
                    raise ValueError(f"unknown columns for {table}")
                placeholders = ", ".join("?" for _ in cols)
                sql = (
                    f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})"
                )
                conn.executemany(sql, [tuple(r.get(c) for c in cols) for r in rows])
                counts[table] = len(rows)
    return counts


def reset() -> None:
    with _lock:
        conn = _connect()
        with conn:
            for table in TABLES:
                conn.execute(f"DELETE FROM {table}")
            conn.execute(f"DELETE FROM sqlite_sequence")
