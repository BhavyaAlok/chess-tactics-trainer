"""Build the Pre-alignment pack: 10 rated, timed sets of 6 puzzles.

Selection guarantees at least one puzzle for every Thematic Practice track and
for every expanded subtag (pin, skewer, x-ray, f7/f2 sacrifice, h7/g7 sacrifice,
kingside/queenside attacks, quiet moves, and so on). Ratings are drawn from a
normal distribution over the 800–3000 band and then matched to the closest
available Lichess puzzle, so the sets are shuffled rather than a ladder.
"""
from __future__ import annotations

import hashlib
import json
import random
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import chess

from .config import (
    CANDIDATES_DB,
    MANIFEST_PATH,
    PACK_FILES,
    PART1_TRACKS,
    PHASE0_LEARN_FILE,
    PHASE0_PACK_FILES,
    PREALIGNMENT_COUNT,
    PREALIGNMENT_MAX_SOLVER_MOVES,
    PREALIGNMENT_MEAN,
    PREALIGNMENT_PACK_FILE,
    PREALIGNMENT_RATING_HI,
    PREALIGNMENT_RATING_LO,
    PREALIGNMENT_SD,
    PREALIGNMENT_SEED,
    PREALIGNMENT_SET_SIZE,
    PREALIGNMENT_SETS,
    PREALIGNMENT_TIME_LIMIT,
    STRICT_QUALITY,
    SubBucket,
    Track,
)
from .lichess import detect_sacrifice, normalize_fen

SAC_FILTERS = {
    "f_sac": {"f7", "f2"},
    "g_h_sac": {"g7", "h7", "g2", "h2"},
}


@dataclass(frozen=True)
class Unit:
    """One coverage slot: a track itself or one of its expanded subtags."""

    track: str
    subtheme: str | None
    label: str


def _units() -> list[Unit]:
    units: list[Unit] = []
    for track in PART1_TRACKS:
        units.append(Unit(track.key, None, track.label))
        for sub in track.sub_buckets:
            units.append(Unit(track.key, sub.key, sub.label))
    return units


def _sub_bucket(track_key: str, subtheme: str) -> SubBucket | None:
    for track in PART1_TRACKS:
        if track.key != track_key:
            continue
        for sub in track.sub_buckets:
            if sub.key == subtheme:
                return sub
    return None


def _track_matches(track: Track, themes: set[str]) -> bool:
    if track.match == "all":
        return all(theme in themes for theme in track.themes)
    return any(theme in themes for theme in track.themes)


def _theme_match(themes: list[str], wanted: tuple[str, ...], match: str) -> bool:
    present = set(themes)
    if not wanted:
        return True
    if match == "all":
        return all(theme in present for theme in wanted)
    return any(theme in present for theme in wanted)


def _strict(candidate: dict) -> bool:
    q = STRICT_QUALITY
    return (
        candidate["popularity"] >= q.min_popularity
        and candidate["plays"] >= q.min_plays
        and candidate["rd"] <= q.max_rd
    )


def _reserved_from_existing() -> tuple[set[str], set[str]]:
    """All puzzle IDs/FENs already used by the committed packs and lessons."""
    ids: set[str] = set()
    fens: set[str] = set()

    def take(entry: dict) -> None:
        ids.add(entry["id"])
        fens.add(normalize_fen(entry["start_fen"]))

    for path in (*PACK_FILES.values(), *PHASE0_PACK_FILES.values()):
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        for entry in payload.get("puzzles", []):
            take(entry)
    if PHASE0_LEARN_FILE.exists():
        payload = json.loads(PHASE0_LEARN_FILE.read_text(encoding="utf-8"))
        for chapter in payload.get("chapters", []):
            for example in chapter.get("examples", []):
                take(example)
    return ids, fens


def _load_candidates(
    db_path: Path, *, exclude_ids: set[str], exclude_fens: set[str]
) -> dict[str, list[dict]]:
    if not db_path.exists():
        raise FileNotFoundError(
            f"Missing candidate DB at {db_path}. "
            "Run: python -m scripts.build_candidates --rows 400000"
        )

    con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "SELECT id, fen, start_fen, moves, solver_moves, rating, rd, "
            "popularity, plays, game_url, opening_tags FROM candidates "
            "WHERE rating BETWEEN ? AND ?",
            (PREALIGNMENT_RATING_LO, PREALIGNMENT_RATING_HI),
        ).fetchall()
        theme_rows = con.execute(
            "SELECT candidate_id, theme FROM candidate_themes"
        ).fetchall()
    finally:
        con.close()

    themes_map: dict[str, list[str]] = {}
    for row in theme_rows:
        themes_map.setdefault(row["candidate_id"], []).append(row["theme"])

    by_track: dict[str, list[dict]] = {track.key: [] for track in PART1_TRACKS}
    for row in rows:
        if row["id"] in exclude_ids:
            continue
        solver_moves = row["solver_moves"].split()
        if not solver_moves or len(solver_moves) > PREALIGNMENT_MAX_SOLVER_MOVES:
            continue
        norm_fen = normalize_fen(row["start_fen"])
        if norm_fen in exclude_fens:
            continue

        themes = sorted(themes_map.get(row["id"], []))
        entry = {
            "id": row["id"],
            "fen": row["fen"],
            "start_fen": row["start_fen"],
            "moves": row["moves"].split(),
            "solver_moves": solver_moves,
            "rating": int(row["rating"]),
            "rd": int(row["rd"]),
            "popularity": int(row["popularity"]),
            "plays": int(row["plays"]),
            "themes": themes,
            "game_url": row["game_url"] or "",
            "opening_tags": (row["opening_tags"] or "").split(),
            "norm_fen": norm_fen,
        }
        theme_set = set(themes)
        for track in PART1_TRACKS:
            if _track_matches(track, theme_set):
                by_track[track.key].append(entry)
    return by_track


def _unit_pool(
    unit: Unit,
    by_track: dict[str, list[dict]],
    sac_cache: dict[str, tuple[str, ...]],
) -> list[dict]:
    pool = by_track[unit.track]
    if unit.subtheme is None:
        return pool

    sub = _sub_bucket(unit.track, unit.subtheme)
    if sub is None:
        return pool

    matched = [
        candidate
        for candidate in pool
        if _theme_match(candidate["themes"], sub.themes, sub.match)
    ]

    if sub.filter in SAC_FILTERS:
        wanted = SAC_FILTERS[sub.filter]
        matched = [
            candidate
            for candidate in matched
            if set(_sac_squares(candidate, sac_cache)) & wanted
        ]
    elif sub.filter == "draw":
        # The 400k candidate sample contains no line that literally ends in a
        # draw, so use the equality tag as the closest "hold the draw" motif.
        equality = [
            candidate for candidate in pool if "equality" in candidate["themes"]
        ]
        matched = equality or matched

    return matched or pool


def _sac_squares(
    candidate: dict, cache: dict[str, tuple[str, ...]]
) -> tuple[str, ...]:
    cached = cache.get(candidate["id"])
    if cached is not None:
        return cached
    board = chess.Board(candidate["start_fen"])
    squares = detect_sacrifice(board, candidate["solver_moves"][0])
    cache[candidate["id"]] = squares
    return squares


def _pick(
    pool: list[dict],
    *,
    target: float,
    used_ids: set[str],
    used_fens: set[str],
) -> dict:
    available = [
        candidate
        for candidate in pool
        if candidate["id"] not in used_ids
        and candidate["norm_fen"] not in used_fens
    ]
    if not available:
        raise RuntimeError("Pre-alignment candidate pool exhausted")

    strict = [candidate for candidate in available if _strict(candidate)]
    source = strict if len(strict) >= 8 else available

    chosen = min(
        source,
        key=lambda candidate: (
            abs(candidate["rating"] - target),
            -candidate["popularity"],
            -candidate["plays"],
            candidate["id"],
        ),
    )
    used_ids.add(chosen["id"])
    used_fens.add(chosen["norm_fen"])
    return chosen


def _pack_entry(
    candidate: dict,
    *,
    unit: Unit,
    target: float,
    set_index: int,
    set_position: int,
    pre_index: int,
) -> dict:
    return {
        "id": candidate["id"],
        "fen": candidate["fen"],
        "start_fen": candidate["start_fen"],
        "moves": list(candidate["moves"]),
        "solver_moves": list(candidate["solver_moves"]),
        "rating": candidate["rating"],
        "rd": candidate["rd"],
        "popularity": candidate["popularity"],
        "plays": candidate["plays"],
        "themes": list(candidate["themes"]),
        "game_url": candidate["game_url"],
        "opening_tags": list(candidate["opening_tags"]),
        "track": unit.track,
        "subtheme": unit.subtheme,
        "target_rating": round(target, 1),
        "set_index": set_index,
        "set_position": set_position,
        "pre_index": pre_index,
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024 * 8), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_prealignment_pack(
    db_path: Path = CANDIDATES_DB,
    out_path: Path = PREALIGNMENT_PACK_FILE,
) -> dict:
    """Select and write ``prealignment.json`` (deterministic for a given seed)."""
    reserved_ids, reserved_fens = _reserved_from_existing()
    by_track = _load_candidates(
        db_path, exclude_ids=reserved_ids, exclude_fens=reserved_fens
    )

    rng = random.Random(PREALIGNMENT_SEED)
    sac_cache: dict[str, tuple[str, ...]] = {}

    units = _units()
    slots = list(units)
    extra = PREALIGNMENT_COUNT - len(slots)
    if extra < 0:
        raise RuntimeError("Pre-alignment has fewer slots than coverage units")
    if extra:
        # Spread the extra slots across the full unit list so no motif is
        # over-represented just because it appears early in the config.
        for i in range(extra):
            position = round(i * (len(units) - 1) / max(1, extra - 1))
            slots.append(units[position])
    rng.shuffle(slots)

    targets = [
        min(
            PREALIGNMENT_RATING_HI,
            max(
                PREALIGNMENT_RATING_LO,
                rng.gauss(PREALIGNMENT_MEAN, PREALIGNMENT_SD),
            ),
        )
        for _ in slots
    ]

    used_ids: set[str] = set()
    used_fens: set[str] = set()
    picks: list[dict] = []
    for slot, target in zip(slots, targets, strict=True):
        pool = _unit_pool(slot, by_track, sac_cache)
        candidate = _pick(
            pool, target=target, used_ids=used_ids, used_fens=used_fens
        )
        picks.append(
            _pack_entry(
                candidate,
                unit=slot,
                target=target,
                set_index=0,
                set_position=0,
                pre_index=0,
            )
        )

    # Split the shuffled slots into sequential sets of six and number them.
    ordered: list[dict] = []
    for index, candidate in enumerate(picks):
        candidate["set_index"] = index // PREALIGNMENT_SET_SIZE + 1
        candidate["set_position"] = index % PREALIGNMENT_SET_SIZE + 1
        candidate["pre_index"] = index
        ordered.append(candidate)

    track_counts = Counter(entry["track"] for entry in ordered)
    subtheme_counts = Counter(
        entry["subtheme"] for entry in ordered if entry["subtheme"]
    )
    missing_tracks = [
        track.key for track in PART1_TRACKS if track_counts.get(track.key, 0) == 0
    ]
    missing_subthemes = [
        sub.key
        for track in PART1_TRACKS
        for sub in track.sub_buckets
        if subtheme_counts.get(sub.key, 0) == 0
    ]
    if missing_tracks or missing_subthemes:
        raise RuntimeError(
            "Pre-alignment is missing coverage: "
            f"tracks={missing_tracks}, subthemes={missing_subthemes}"
        )

    ratings = [entry["rating"] for entry in ordered]
    per_set = []
    for set_index in range(1, PREALIGNMENT_SETS + 1):
        set_entries = [
            entry for entry in ordered if entry["set_index"] == set_index
        ]
        set_ratings = [entry["rating"] for entry in set_entries]
        per_set.append(
            {
                "set_index": set_index,
                "count": len(set_entries),
                "min_rating": min(set_ratings),
                "max_rating": max(set_ratings),
            }
        )

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = {
        "meta": {
            "schema_version": 1,
            "pack": "pre",
            "title": "Pre-alignment",
            "description": (
                "10 rated, timed sets of 6 puzzles. Difficulty is normally "
                "distributed across 800–3000 and every motif + subtag appears."
            ),
            "count": len(ordered),
            "sets": PREALIGNMENT_SETS,
            "set_size": PREALIGNMENT_SET_SIZE,
            "rating_lo": PREALIGNMENT_RATING_LO,
            "rating_hi": PREALIGNMENT_RATING_HI,
            "actual_lo": min(ratings),
            "actual_hi": max(ratings),
            "seed": PREALIGNMENT_SEED,
            "distribution": "normal",
            "normal_mean": PREALIGNMENT_MEAN,
            "normal_sd": PREALIGNMENT_SD,
            "time_limit_seconds": PREALIGNMENT_TIME_LIMIT,
            "rated": True,
            "generated_at": now,
            "source": "Lichess/chess-puzzles (Hugging Face Parquet mirror)",
            "source_url": "https://huggingface.co/datasets/Lichess/chess-puzzles",
            "source_license": "CC0",
            "track_coverage": dict(sorted(track_counts.items())),
            "subtheme_coverage": dict(sorted(subtheme_counts.items())),
            "sets_summary": per_set,
        },
        "puzzles": ordered,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        manifest.setdefault("packs", {})["pre"] = {
            "file": out_path.name,
            "count": len(ordered),
            "sha256": _sha256(out_path),
            "bytes": out_path.stat().st_size,
        }
        manifest.setdefault("report", {})["prealignment"] = {
            "count": len(ordered),
            "min_rating": min(ratings),
            "max_rating": max(ratings),
            "sets": per_set,
            "tracks": dict(track_counts),
            "subthemes": dict(subtheme_counts),
        }
        MANIFEST_PATH.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
        )

    return {
        "count": len(ordered),
        "sets": PREALIGNMENT_SETS,
        "min_rating": min(ratings),
        "max_rating": max(ratings),
        "mean_rating": round(sum(ratings) / len(ratings)),
        "tracks": len(track_counts),
        "subthemes": len(subtheme_counts),
        "path": str(out_path),
    }
