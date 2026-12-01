"""Build Phase 0 datasets (13 lesson chapters, 50-puzzle tagged check, 100-puzzle untagged test)
from the 400k candidates database.
"""
from __future__ import annotations

import json
import random
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import chess

from .chess_utils import PIECE_VALUES, compute_tactical_annotations
from .config import (
    CANDIDATES_DB,
    PACK_DIR,
    PACK_FILES,
    PART1_TRACKS,
    PART1_TRACK_BY_KEY,
    PHASE0_CHAPTERS_DIR,
    Track,
)
from .lichess import normalize_fen

PHASE0_SEED = 20261201
LEARN_TARGETS: tuple[int, ...] = (800, 1200, 1300, 1400, 1900)

TAGGED_COUNTS: dict[str, int] = {
    t.key: (3 if t.key in ("trapped_piece", "zwischenzug") else 4)
    for t in PART1_TRACKS
}
assert sum(TAGGED_COUNTS.values()) == 50

MIXED_COUNTS: dict[str, int] = {
    t.key: (
        7
        if t.key
        in ("trapped_piece", "zwischenzug", "clearance_interference", "zugzwang_quiet")
        else 8
    )
    for t in PART1_TRACKS
}
assert sum(MIXED_COUNTS.values()) == 100

PHASE0_LEARN_PATH = PACK_DIR / "phase0_learn.json"
PHASE0_TAGGED_PATH = PACK_DIR / "phase0_tagged.json"
PHASE0_MIXED_PATH = PACK_DIR / "phase0_mixed.json"

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}


def _track_matches(track: Track, themes: set[str]) -> bool:
    if track.match == "all":
        return all(t in themes for t in track.themes)
    return any(t in themes for t in track.themes)


def _load_candidates_by_track(db_path: Path) -> dict[str, list[dict]]:
    if not db_path.exists():
        raise FileNotFoundError(
            f"Missing candidate DB at {db_path}. Run: python -m scripts.build_candidates --rows 400000"
        )
    con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "SELECT id, fen, start_fen, moves, solver_moves, rating, rd, "
            "popularity, plays, game_url, opening_tags FROM candidates "
            "WHERE rating <= 2150"
        ).fetchall()
        theme_rows = con.execute(
            "SELECT candidate_id, theme FROM candidate_themes"
        ).fetchall()
    finally:
        con.close()

    themes_map: dict[str, list[str]] = {}
    for tr in theme_rows:
        themes_map.setdefault(tr["candidate_id"], []).append(tr["theme"])

    by_track: dict[str, list[dict]] = {t.key: [] for t in PART1_TRACKS}
    for row in rows:
        th = themes_map.get(row["id"], [])
        th_set = set(th)
        entry = {
            "id": row["id"],
            "fen": row["fen"],
            "start_fen": row["start_fen"],
            "moves": row["moves"].split(),
            "solver_moves": row["solver_moves"].split(),
            "rating": int(row["rating"]),
            "rd": int(row["rd"]),
            "popularity": int(row["popularity"]),
            "plays": int(row["plays"]),
            "themes": sorted(th),
            "game_url": row["game_url"] or "",
            "opening_tags": (row["opening_tags"] or "").split(),
            "norm_fen": normalize_fen(row["start_fen"]),
        }
        for track in PART1_TRACKS:
            if _track_matches(track, th_set):
                by_track[track.key].append(entry)
    return by_track


def _compute_annotations(entry: dict) -> dict:
    """Compute tactical move + attack arrows and explanation SAN for a puzzle."""
    return compute_tactical_annotations(entry["start_fen"], entry["moves"])


def _pick_nearest(
    candidates: list[dict],
    *,
    target: int,
    used_ids: set[str],
    used_fens: set[str],
    prefer_check: bool = False,
    prefer_theme: str | None = None,
    max_solver_moves: int = 3,
) -> dict:
    available = [
        c
        for c in candidates
        if c["id"] not in used_ids
        and c["norm_fen"] not in used_fens
        and len(c["solver_moves"]) <= max_solver_moves
    ]
    if not available:
        available = [
            c
            for c in candidates
            if c["id"] not in used_ids and c["norm_fen"] not in used_fens
        ]

    def rank(c: dict) -> tuple:
        th = set(c["themes"])
        check_bonus = 0 if (not prefer_check or "discoveredCheck" in th or "doubleCheck" in th or "mate" in th or "mateIn1" in th or "mateIn2" in th) else 1
        if prefer_check and not check_bonus == 0:
            # Check via python-chess whether first solver move gives check.
            b = chess.Board(c["start_fen"])
            b.push(chess.Move.from_uci(c["moves"][1]))
            check_bonus = 0 if b.is_check() else 1
        theme_bonus = 0 if (not prefer_theme or prefer_theme in th) else 1
        strict_q = 0 if (c["popularity"] >= 70 and c["plays"] >= 50 and c["rd"] <= 100) else 1
        diff = abs(c["rating"] - target)
        # Lenient bucket: exact +/- 80 first, then distance.
        bucket = 0 if diff <= 80 else 1 if diff <= 160 else 2
        return (bucket, theme_bonus, check_bonus, strict_q, diff, -c["popularity"], -c["plays"], c["id"])

    chosen = min(available, key=rank)
    used_ids.add(chosen["id"])
    used_fens.add(chosen["norm_fen"])
    return chosen


def _pick_band(
    candidates: list[dict],
    *,
    count: int,
    lo: int,
    hi: int,
    used_ids: set[str],
    used_fens: set[str],
    rng: random.Random,
) -> list[dict]:
    """Select ``count`` puzzles spaced across [lo, hi] with lenient fallback."""
    pool = [
        c
        for c in candidates
        if c["id"] not in used_ids
        and c["norm_fen"] not in used_fens
        and lo <= c["rating"] <= hi
    ]
    if len(pool) < count:
        pool = [
            c
            for c in candidates
            if c["id"] not in used_ids
            and c["norm_fen"] not in used_fens
            and (lo - 100) <= c["rating"] <= (hi + 100)
        ]

    # Prefer strict quality when abundant, otherwise include relaxed pool.
    strict = [
        c for c in pool if c["popularity"] >= 70 and c["plays"] >= 50 and c["rd"] <= 100
    ]
    source = strict if len(strict) >= count * 2 else pool
    source = sorted(source, key=lambda c: (c["rating"], -c["popularity"], c["id"]))

    picks: list[dict] = []
    if count == 1:
        targets = [(lo + hi) // 2]
    else:
        step = (hi - lo) / (count - 1)
        targets = [round(lo + i * step) for i in range(count)]

    for target in targets:
        avail = [
            c for c in source if c["id"] not in used_ids and c["norm_fen"] not in used_fens
        ]
        if not avail:
            break
        # Take top-6 nearest to target and pick deterministically with rng for variety.
        avail.sort(key=lambda c: (abs(c["rating"] - target), -c["popularity"], c["id"]))
        top = avail[: min(6, len(avail))]
        chosen = rng.choice(top)
        used_ids.add(chosen["id"])
        used_fens.add(chosen["norm_fen"])
        picks.append(chosen)
    return picks


def _pack_entry(
    raw: dict,
    *,
    track: str,
    ladder_index: int | None = None,
    deck_index: int | None = None,
) -> dict:
    entry = {
        "id": raw["id"],
        "fen": raw["fen"],
        "start_fen": raw["start_fen"],
        "moves": list(raw["moves"]),
        "solver_moves": list(raw["solver_moves"]),
        "rating": raw["rating"],
        "rd": raw["rd"],
        "popularity": raw["popularity"],
        "plays": raw["plays"],
        "themes": list(raw["themes"]),
        "game_url": raw["game_url"],
        "opening_tags": list(raw["opening_tags"]),
        "track": track,
    }
    if ladder_index is not None:
        entry["ladder_index"] = ladder_index
    if deck_index is not None:
        entry["deck_index"] = deck_index
    return entry


def build_phase0_packs(db_path: Path = CANDIDATES_DB) -> dict:
    """Build and write all three Phase 0 JSON packs from ``candidates.db``."""
    rng = random.Random(PHASE0_SEED)
    by_track = _load_candidates_by_track(db_path)
    used_ids: set[str] = set()
    used_fens: set[str] = set()
    for path in PACK_FILES.values():
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
            for p in payload.get("puzzles", []):
                used_ids.add(p["id"])
                used_fens.add(normalize_fen(p["start_fen"]))

    # 1. Learn chapters (13 chapters x 5 progressive examples = 65 examples).
    # Theory & concept diagrams live exclusively in data/phase0/chapters/<track>/lesson.json.
    chapters_out: list[dict] = []
    for ch_idx, track in enumerate(PART1_TRACKS):
        cands = by_track[track.key]
        examples: list[dict] = []
        sub_themes = [sb.themes[0] for sb in track.sub_buckets if sb.themes]
        for ex_idx, target in enumerate(LEARN_TARGETS):
            prefer_theme = sub_themes[ex_idx % len(sub_themes)] if sub_themes else None
            prefer_check = track.key == "fork" and ex_idx == 1
            raw = _pick_nearest(
                cands,
                target=target,
                used_ids=used_ids,
                used_fens=used_fens,
                prefer_check=prefer_check,
                prefer_theme=prefer_theme,
            )
            ann = _compute_annotations(raw)
            examples.append(
                {
                    "id": raw["id"],
                    "track": track.key,
                    "example_index": ex_idx,
                    "target_rating": target,
                    "rating": raw["rating"],
                    "fen": raw["fen"],
                    "start_fen": raw["start_fen"],
                    "orientation": "w"
                    if chess.Board(raw["start_fen"]).turn == chess.WHITE
                    else "b",
                    "moves": list(raw["moves"]),
                    "solver_moves": list(raw["solver_moves"]),
                    "themes": list(raw["themes"]),
                    "game_url": raw["game_url"],
                    "arrows": ann["arrows"],
                    "markers": ann["markers"],
                    "explanation": ann["explanation"],
                }
            )
        examples.sort(key=lambda e: e["rating"])
        for ex_idx, ex in enumerate(examples):
            ex["example_index"] = ex_idx

        chapters_out.append(
            {
                "track": track.key,
                "chapter_index": ch_idx,
                "title": track.label,
                "examples": examples,
            }
        )

    # 2. 50-puzzle Tagged Check (1000-1400, ascending rating, tags shown)
    tagged_raw: list[tuple[str, dict]] = []
    for track in PART1_TRACKS:
        count = TAGGED_COUNTS[track.key]
        picks = _pick_band(
            by_track[track.key],
            count=count,
            lo=1000,
            hi=1400,
            used_ids=used_ids,
            used_fens=used_fens,
            rng=rng,
        )
        for p in picks:
            tagged_raw.append((track.key, p))
    tagged_raw.sort(key=lambda item: (item[1]["rating"], item[1]["id"]))
    tagged_puzzles = [
        _pack_entry(raw, track=trk, ladder_index=i)
        for i, (trk, raw) in enumerate(tagged_raw)
    ]

    # 3. 100-puzzle Untagged Test (1000-1600, shuffled, tags hidden)
    mixed_raw: list[tuple[str, dict]] = []
    for track in PART1_TRACKS:
        count = MIXED_COUNTS[track.key]
        picks = _pick_band(
            by_track[track.key],
            count=count,
            lo=1000,
            hi=1600,
            used_ids=used_ids,
            used_fens=used_fens,
            rng=rng,
        )
        for p in picks:
            mixed_raw.append((track.key, p))
    random.Random(PHASE0_SEED + 2).shuffle(mixed_raw)
    mixed_puzzles = [
        _pack_entry(raw, track=trk, deck_index=i)
        for i, (trk, raw) in enumerate(mixed_raw)
    ]

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    learn_payload = {
        "schema_version": 1,
        "pack": "p0_learn",
        "seed": PHASE0_SEED,
        "generated_at": now,
        "chapters": chapters_out,
    }
    tagged_payload = {
        "schema_version": 1,
        "pack": "p0_tagged",
        "meta": {
            "count": len(tagged_puzzles),
            "target_lo": 1000,
            "target_hi": 1400,
            "actual_lo": min(p["rating"] for p in tagged_puzzles),
            "actual_hi": max(p["rating"] for p in tagged_puzzles),
            "seed": PHASE0_SEED,
        },
        "puzzles": tagged_puzzles,
    }
    mixed_payload = {
        "schema_version": 1,
        "pack": "p0_mixed",
        "meta": {
            "count": len(mixed_puzzles),
            "target_lo": 1000,
            "target_hi": 1600,
            "actual_lo": min(p["rating"] for p in mixed_puzzles),
            "actual_hi": max(p["rating"] for p in mixed_puzzles),
            "seed": PHASE0_SEED + 2,
        },
        "puzzles": mixed_puzzles,
    }

    PACK_DIR.mkdir(parents=True, exist_ok=True)
    PHASE0_LEARN_PATH.write_text(json.dumps(learn_payload, indent=2), encoding="utf-8")
    PHASE0_TAGGED_PATH.write_text(json.dumps(tagged_payload, indent=2), encoding="utf-8")
    PHASE0_MIXED_PATH.write_text(json.dumps(mixed_payload, indent=2), encoding="utf-8")

    return {
        "learn_chapters": len(chapters_out),
        "learn_examples": sum(len(c["examples"]) for c in chapters_out),
        "tagged_count": len(tagged_puzzles),
        "tagged_range": (
            tagged_payload["meta"]["actual_lo"],
            tagged_payload["meta"]["actual_hi"],
        ),
        "mixed_count": len(mixed_puzzles),
        "mixed_range": (
            mixed_payload["meta"]["actual_lo"],
            mixed_payload["meta"]["actual_hi"],
        ),
    }
