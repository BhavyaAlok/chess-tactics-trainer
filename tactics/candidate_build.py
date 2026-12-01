"""Build the Admin Mode replacement pool as a compact read-only SQLite file.

The pool is intentionally separate from the curated packs. Admins can search it
for similar-rated replacements without disturbing the committed curriculum, and
a swap never rewrites the pack JSON.
"""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .config import (
    MAX_ANY_SOLVER_MOVES,
    MAX_RATING,
    MIN_RATING,
    RELAXED_QUALITY,
)
from .models import Puzzle

SCHEMA = """
CREATE TABLE candidates (
    id TEXT PRIMARY KEY,
    fen TEXT NOT NULL,
    start_fen TEXT NOT NULL,
    moves TEXT NOT NULL,
    solver_moves TEXT NOT NULL,
    rating INTEGER NOT NULL,
    rd INTEGER NOT NULL,
    popularity INTEGER NOT NULL,
    plays INTEGER NOT NULL,
    game_url TEXT NOT NULL DEFAULT '',
    opening_tags TEXT NOT NULL DEFAULT ''
);
CREATE TABLE candidate_themes (
    candidate_id TEXT NOT NULL,
    theme TEXT NOT NULL,
    PRIMARY KEY (candidate_id, theme)
) WITHOUT ROWID;
CREATE INDEX idx_cand_rating ON candidates(rating);
CREATE INDEX idx_cand_popularity ON candidates(popularity);
CREATE INDEX idx_theme ON candidate_themes(theme, candidate_id);
"""


def _quality_ok(p: Puzzle) -> bool:
    q = RELAXED_QUALITY
    return (
        p.popularity >= q.min_popularity
        and p.plays >= q.min_plays
        and p.rd <= q.max_rd
    )


def write_candidate_db(
    puzzles: Iterable[Puzzle],
    out_path: Path,
    *,
    exclude_ids: set[str],
    exclude_fens: set[str],
    source_meta: dict | None = None,
    target: int | None = None,
) -> dict:
    """Validate, de-duplicate and write the replacement pool.

    Keeps the most popular puzzle when two rows share a normalised FEN.
    """
    started = time.time()
    keep: dict[str, Puzzle] = {}
    skipped = {"bounds": 0, "quality": 0, "excluded_id": 0, "excluded_fen": 0, "duplicate": 0}

    for p in puzzles:
        if p.id in exclude_ids:
            skipped["excluded_id"] += 1
            continue
        if p.norm_fen in exclude_fens:
            skipped["excluded_fen"] += 1
            continue
        if p.rating < MIN_RATING or p.rating > MAX_RATING:
            skipped["bounds"] += 1
            continue
        if p.solver_move_count < 1 or p.solver_move_count > MAX_ANY_SOLVER_MOVES:
            skipped["bounds"] += 1
            continue
        if not _quality_ok(p):
            skipped["quality"] += 1
            continue
        old = keep.get(p.norm_fen)
        if old is not None:
            skipped["duplicate"] += 1
            if (p.popularity, p.plays) <= (old.popularity, old.plays):
                continue
        keep[p.norm_fen] = p

    chosen = sorted(keep.values(), key=lambda p: p.id)
    if target is not None and len(chosen) > target:
        chosen = chosen[:target]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    if tmp.exists():
        tmp.unlink()

    con = sqlite3.connect(tmp)
    try:
        con.executescript(SCHEMA)
        con.executemany(
            "INSERT INTO candidates "
            "(id, fen, start_fen, moves, solver_moves, rating, rd, popularity, "
            " plays, game_url, opening_tags) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    p.id,
                    p.fen,
                    p.start_fen,
                    " ".join(p.moves),
                    " ".join(p.solver_moves),
                    p.rating,
                    p.rd,
                    p.popularity,
                    p.plays,
                    p.game_url,
                    " ".join(p.opening_tags),
                )
                for p in chosen
            ],
        )
        con.executemany(
            "INSERT INTO candidate_themes (candidate_id, theme) VALUES (?, ?)",
            [(p.id, theme) for p in chosen for theme in sorted(p.themes)],
        )
        con.commit()
    finally:
        con.close()

    tmp.replace(out_path)

    ratings = [p.rating for p in chosen]
    themes = sorted({t for p in chosen for t in p.themes})
    meta = {
        "version": 1,
        "built_at": datetime.now(timezone.utc).isoformat(),
        "count": len(chosen),
        "min_rating": min(ratings) if ratings else None,
        "max_rating": max(ratings) if ratings else None,
        "themes": len(themes),
        "target": target,
        "skipped": skipped,
        "source": (source_meta or {}).get("source"),
        "source_url": (source_meta or {}).get("source_url"),
        "source_license": (source_meta or {}).get("source_license"),
        "seed": (source_meta or {}).get("seed"),
        "rows_scanned": (source_meta or {}).get("rows_scanned"),
        "elapsed_sec": round(time.time() - started, 1),
    }
    meta_path = out_path.with_name(out_path.stem + ".meta.json")
    meta_path.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


def candidate_meta_path(out_path: Path) -> Path:
    return out_path.with_name(out_path.stem + ".meta.json")
