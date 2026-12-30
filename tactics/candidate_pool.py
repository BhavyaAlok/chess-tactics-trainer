"""Read-only helpers for Admin and offline builders using ``data/candidates.db``."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import closing
from pathlib import Path

from .config import CANDIDATES_DB, SubBucket, Track
from .lichess import normalize_fen


def open_candidates_ro(db_path: Path = CANDIDATES_DB, *, check_same_thread: bool = True) -> sqlite3.Connection:
    """Open ``candidates.db`` read-only via SQLite URI."""
    return sqlite3.connect(
        f"{db_path.absolute().as_uri()}?mode=ro", uri=True, check_same_thread=check_same_thread
    )


def reserved_from_packs(
    pack_paths: Iterable[Path], *, required: bool = False
) -> tuple[set[str], set[str]]:
    """Reserve puzzles and lesson examples. Admin sampling requires complete packs."""
    ids: set[str] = set()
    fens: set[str] = set()

    def reserve(entry: dict) -> None:
        ids.add(entry["id"])
        fens.add(normalize_fen(entry["start_fen"]))

    for path in pack_paths:
        if not required and not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for entry in data["puzzles"] if required else data.get("puzzles", []):
            reserve(entry)
        for chapter in data.get("chapters", []):
            for example in chapter.get("examples", []):
                reserve(example)
    return ids, fens


def load_themes(conn: sqlite3.Connection, ids: list[str] | None = None) -> dict[str, list[str]]:
    """Read all themes for bulk builds or just the current Admin results."""
    query = "SELECT candidate_id, theme FROM candidate_themes"
    if ids is not None:
        if not ids:
            return {}
        marks = ", ".join("?" for _ in ids)
        query += f" WHERE candidate_id IN ({marks}) ORDER BY theme"
    themes: dict[str, list[str]] = {}
    for cid, theme in conn.execute(query, ids or ()):
        themes.setdefault(cid, []).append(theme)
    return themes


def candidate_entry(row: sqlite3.Row, themes: list[str]) -> dict:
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
        "themes": themes,
        "game_url": row["game_url"] or "",
        "opening_tags": (row["opening_tags"] or "").split(),
    }


def iter_candidates(db_path: Path, *, high: int, low: int | None = None) -> Iterator[dict]:
    """Stream in database order so seeded selection remains reproducible."""
    query = (
        "SELECT id, fen, start_fen, moves, solver_moves, rating, rd, "
        "popularity, plays, game_url, opening_tags FROM candidates WHERE rating <= ?"
    )
    params = [high]
    if low is not None:
        query += " AND rating >= ?"
        params.append(low)
    with closing(open_candidates_ro(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        themes = load_themes(conn)
        for row in conn.execute(query, params):
            yield candidate_entry(row, sorted(themes.get(row["id"], ())))


def track_matches(track: Track | SubBucket, themes: set[str] | frozenset[str]) -> bool:
    if not track.themes:
        return True
    if track.match == "all":
        return all(t in themes for t in track.themes)
    return any(t in themes for t in track.themes)
