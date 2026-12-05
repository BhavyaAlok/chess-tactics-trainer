"""SQLite connection, schema and transaction helpers for learner progress."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from tactics.config import PROGRESS_DB

DB_PATH: Path = PROGRESS_DB
lock = threading.RLock()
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

# Every table a learner export contains, in a stable order.
TABLES = (
    "puzzle_state",
    "attempts",
    "sessions",
    "rating_history",
    "meta",
    "phase0_learn_progress",
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def migrate_legacy_packs(conn: sqlite3.Connection) -> None:
    """Idempotently rename legacy pack keys (p0_*, p1, p2, p3 -> p1_*, p2_1, p3_*)."""
    from app.domain.packs import LEGACY_PACK_MAP

    for table in ("puzzle_state", "attempts", "sessions"):
        for old, new in LEGACY_PACK_MAP.items():
            conn.execute(f"UPDATE {table} SET pack = ? WHERE pack = ?", (new, old))


def connect() -> sqlite3.Connection:
    """Return the shared connection, opening it (and the schema) on first use."""
    global _conn
    with lock:
        if _conn is None:
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(DB_PATH, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.executescript(SCHEMA)
            migrate_legacy_packs(conn)
            conn.commit()
            _conn = conn
        return _conn


def init() -> None:
    connect()


def close() -> None:
    global _conn
    with lock:
        if _conn is not None:
            _conn.close()
            _conn = None


def use_database(path: Path) -> None:
    """Point the store at another file (tests, tooling); reopens lazily."""
    global DB_PATH
    with lock:
        close()
        DB_PATH = Path(path)


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Hold the lock and commit on success, roll back on error."""
    with lock:
        conn = connect()
        with conn:
            yield conn


def fetch_one(query: str, args: tuple = ()) -> sqlite3.Row | None:
    with lock:
        return connect().execute(query, args).fetchone()


def fetch_all(query: str, args: tuple = ()) -> list[sqlite3.Row]:
    with lock:
        return list(connect().execute(query, args).fetchall())
