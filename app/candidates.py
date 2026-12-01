"""Read-only access to the Admin Mode replacement pool."""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from tactics.config import CANDIDATES_DB, CANDIDATES_META_PATH

DB_PATH: Path = CANDIDATES_DB
META_PATH: Path = CANDIDATES_META_PATH
_meta_lock = threading.RLock()
_meta_cache: dict | None = None


def available() -> bool:
    return DB_PATH.exists()


def meta() -> dict:
    global _meta_cache
    with _meta_lock:
        if _meta_cache is None:
            _meta_cache = (
                json.loads(META_PATH.read_text(encoding="utf-8"))
                if META_PATH.exists()
                else {}
            )
        return _meta_cache


def reload_meta() -> None:
    global _meta_cache
    with _meta_lock:
        _meta_cache = None


def _connect() -> sqlite3.Connection | None:
    if not DB_PATH.exists():
        return None
    con = sqlite3.connect(
        f"file:{DB_PATH.as_posix()}?mode=ro",
        uri=True,
        check_same_thread=False,
    )
    con.row_factory = sqlite3.Row
    return con


def _row_to_entry(row: sqlite3.Row, themes: list[str] | None = None) -> dict:
    return {
        "id": row["id"],
        "fen": row["fen"],
        "start_fen": row["start_fen"],
        "moves": (row["moves"] or "").split(),
        "solver_moves": (row["solver_moves"] or "").split(),
        "rating": row["rating"],
        "rd": row["rd"],
        "popularity": row["popularity"],
        "plays": row["plays"],
        "game_url": row["game_url"] or "",
        "opening_tags": (row["opening_tags"] or "").split(),
        "themes": themes or [],
    }


def _themes_for(con: sqlite3.Connection, ids: list[str]) -> dict[str, list[str]]:
    if not ids:
        return {}
    marks = ", ".join("?" for _ in ids)
    rows = con.execute(
        f"SELECT candidate_id, theme FROM candidate_themes "
        f"WHERE candidate_id IN ({marks}) ORDER BY theme",
        ids,
    ).fetchall()
    out: dict[str, list[str]] = {}
    for row in rows:
        out.setdefault(row["candidate_id"], []).append(row["theme"])
    return out


def get(candidate_id: str) -> dict | None:
    con = _connect()
    if con is None:
        return None
    try:
        row = con.execute(
            "SELECT * FROM candidates WHERE id = ?", (candidate_id,)
        ).fetchone()
        if row is None:
            return None
        themes = _themes_for(con, [candidate_id]).get(candidate_id, [])
        return _row_to_entry(row, themes)
    finally:
        con.close()


def search(
    *,
    rating: int,
    window: int = 60,
    themes: list[str] | None = None,
    exclude_ids: set[str] | None = None,
    limit: int = 25,
    min_popularity: int = 40,
    min_solver_moves: int = 1,
    max_solver_moves: int = 6,
) -> list[dict]:
    """Return candidates centred on ``rating``, closest first."""
    con = _connect()
    if con is None:
        return []
    window = max(1, min(int(window), 400))
    min_solver_moves = max(1, min(int(min_solver_moves), max_solver_moves))
    exclude_ids = exclude_ids or set()
    themes = [t for t in (themes or []) if t]
    try:
        common = ["c.popularity >= ?"]
        common_args: list = [min_popularity]
        if themes:
            marks = ", ".join("?" for _ in themes)
            common.append(
                "EXISTS (SELECT 1 FROM candidate_themes t "
                f"WHERE t.candidate_id = c.id AND t.theme IN ({marks}))"
            )
            common_args.extend(themes)

        # Scan outward from the target rating in both directions. Ordering by
        # the rating index avoids sorting the whole window, which is the
        # difference between a few milliseconds and a second on a 400k pool.
        fetch = max(200, limit * 16)
        by_id: dict[str, sqlite3.Row] = {}
        for low, high, direction in (
            (rating - window, rating, "DESC"),
            (rating, rating + window, "ASC"),
        ):
            sql = " ".join(
                [
                    "SELECT c.* FROM candidates c",
                    "WHERE c.rating BETWEEN ? AND ?",
                    "AND " + " AND ".join(common),
                    f"ORDER BY c.rating {direction}",
                    "LIMIT ?",
                ]
            )
            rows = con.execute(sql, [low, high, *common_args, fetch]).fetchall()
            for row in rows:
                by_id.setdefault(row["id"], row)

        usable = [
            row
            for row in by_id.values()
            if row["id"] not in exclude_ids
            and min_solver_moves
            <= len((row["solver_moves"] or "").split())
            <= max_solver_moves
        ]
        usable.sort(
            key=lambda row: (
                abs(row["rating"] - rating),
                -row["popularity"],
                -row["plays"],
                row["id"],
            )
        )
        usable = usable[:limit]
        themes_by_id = _themes_for(con, [row["id"] for row in usable])
        return [
            _row_to_entry(row, themes_by_id.get(row["id"], []))
            for row in usable
        ]
    finally:
        con.close()
