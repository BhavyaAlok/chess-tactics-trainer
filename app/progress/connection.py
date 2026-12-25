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
    status TEXT NOT NULL CHECK(status IN ('solved','failed')),
    first_result TEXT CHECK(first_result IN ('solved','failed')),
    first_time_ms INTEGER,
    latest_time_ms INTEGER,
    times_failed INTEGER NOT NULL DEFAULT 0,
    last_solved_at TEXT,
    last_played_at TEXT NOT NULL,
    recovery_count INTEGER NOT NULL CHECK(recovery_count BETWEEN 0 AND 2)
);
CREATE TABLE IF NOT EXISTS collections (
    key TEXT PRIMARY KEY,
    revision INTEGER NOT NULL,
    data TEXT NOT NULL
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
    "collections",
    "rating_history",
    "meta",
    "phase0_learn_progress",
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def migrate_legacy_packs(conn: sqlite3.Connection) -> None:
    """Idempotently rename legacy pack keys (p0_*, p1, p2, p3 -> p1_*, p2_1, p3_*)."""
    from app.domain.packs import LEGACY_PACK_MAP

    for old, new in LEGACY_PACK_MAP.items():
        conn.execute("UPDATE puzzle_state SET pack = ? WHERE pack = ?", (new, old))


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
            # Keep a restorable pre-upgrade copy, including any committed WAL pages.
            # A separate file lets the previous application read its original schema.
            if "attempts" in {r["name"] for r in conn.execute("PRAGMA table_info(puzzle_state)")}:
                from contextlib import closing
                from uuid import uuid4
                backup = DB_PATH.with_name(DB_PATH.name + "-v1-" + uuid4().hex + ".bak")
                with closing(sqlite3.connect(backup)) as old:
                    conn.backup(old)
            from .portability import initialize
            try:
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    initialize(conn, SCHEMA)
            except Exception:
                conn.close()
                raise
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
