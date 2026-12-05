"""Phase 3 pack assembly:

- 3.1 Daily Mixed Sets: 1,101 puzzles across 180 sets (random 5/6/7 puzzles per
  set) sampled from data/candidates.db using only puzzles matching the 13
  tracks + subtags. Each set climbs across 1200–2500.
- 3.2 Mixed Ladder & 3.3 Final Practice Test: keeps the exact existing 1,101
  puzzles from part2.json and part3.json (no rebuild) and arranges them into
  51 ascending sets: 5x10, 10x20, 25x10, 50x10, 101x1.
"""
from __future__ import annotations

import json
import random
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .config import (
    CANDIDATES_DB,
    DATA_DIR,
    MANIFEST_PATH,
    PACK_DIR,
    PART1_TRACKS,
    PREALIGNMENT_PACK_FILE,
    STRICT_QUALITY,
    Track,
)
from .lichess import normalize_fen

PHASE3_1_SEED = 20261205
PHASE3_1_BANDS: tuple[tuple[int, int], ...] = (
    (1200, 1399),
    (1400, 1599),
    (1600, 1899),
    (1900, 2299),
    (2300, 2500),
)
# Middle bands eligible for duplication when a 3.1 set has 6 or 7 puzzles.
PHASE3_1_EXTRA_BANDS = (1, 2, 3)  # 1400-1599, 1600-1899, 1900-2299
# 49*5 + 61*6 + 70*7 = 245 + 366 + 490 = 1,101 puzzles across 180 sets.
PHASE3_1_SIZE_COUNTS: tuple[tuple[int, int], ...] = ((5, 49), (6, 61), (7, 70))
PHASE3_1_MAX_SOLVER_MOVES = 5

# 5*10 + 10*20 + 25*10 + 50*10 + 101*1 = 1,101 puzzles across 51 sets.
PHASE3_LADDER_SET_GROUPS: tuple[tuple[int, int], ...] = (
    (5, 10),
    (10, 20),
    (25, 10),
    (50, 10),
    (101, 1),
)


def _matching_track(themes: set[str]) -> str | None:
    """Return the first matching track key from the 13 tracks + subtags, or None."""
    for track in PART1_TRACKS:
        if track.match == "all":
            if all(t in themes for t in track.themes):
                return track.key
        elif any(t in themes for t in track.themes):
            return track.key
        for sub in track.sub_buckets:
            if sub.match == "all":
                if all(t in themes for t in sub.themes):
                    return track.key
            elif any(t in themes for t in sub.themes):
                return track.key
    return None


def _strict(row: sqlite3.Row) -> bool:
    q = STRICT_QUALITY
    return (
        row["popularity"] >= q.min_popularity
        and row["plays"] >= q.min_plays
        and row["rd"] <= q.max_rd
    )


def _existing_reserved() -> tuple[set[str], set[str]]:
    ids: set[str] = set()
    fens: set[str] = set()

    def take(entry: dict) -> None:
        ids.add(entry["id"])
        fens.add(normalize_fen(entry["start_fen"]))

    for path in PACK_DIR.glob("*.json"):
        if path.name in {"manifest.json", "phase3_1.json"}:
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        for entry in payload.get("puzzles", []):
            take(entry)
        for chapter in payload.get("chapters", []):
            for example in chapter.get("examples", []):
                take(example)
    return ids, fens


def arrange_into_ladder_sets(
    puzzles: list[dict], *, groups: tuple[tuple[int, int], ...] = PHASE3_LADDER_SET_GROUPS
) -> tuple[list[dict], list[dict]]:
    """Assign existing puzzles into ascending mini-ladder sets without replacing any puzzle."""
    expected_total = sum(size * count for size, count in groups)
    if len(puzzles) != expected_total:
        raise ValueError(f"Expected {expected_total} puzzles, got {len(puzzles)}")

    # Build (set_index, set_size, slot_fraction) in exact set order.
    set_defs: list[tuple[int, int, str]] = []
    slots: list[tuple[float, int]] = []
    set_index = 1
    for size, count in groups:
        label = f"{size}-puzzle set"
        for _ in range(count):
            set_defs.append((set_index, size, label))
            for j in range(size):
                frac = j / (size - 1) if size > 1 else 0.5
                slots.append((frac, set_index))
            set_index += 1

    # Pair rating-sorted puzzles against quantile-sorted slots so every single
    # set spans evenly from the lowest rating to the highest rating.
    ordered_puzzles = sorted(puzzles, key=lambda p: (p["rating"], p["id"]))
    ordered_slots = sorted(slots, key=lambda s: (s[0], s[1]))
    by_set: dict[int, list[dict]] = {s_idx: [] for s_idx, _, _ in set_defs}
    for puzzle, (_, s_idx) in zip(ordered_puzzles, ordered_slots):
        by_set[s_idx].append(dict(puzzle))

    arranged: list[dict] = []
    set_summaries: list[dict] = []
    for s_idx, size, label in set_defs:
        items = sorted(by_set[s_idx], key=lambda p: (p["rating"], p["id"]))
        for pos, item in enumerate(items, start=1):
            item["set_index"] = s_idx
            item["set_position"] = pos
            arranged.append(item)
        set_summaries.append(
            {
                "set_index": s_idx,
                "count": len(items),
                "group": label,
                "min_rating": items[0]["rating"],
                "max_rating": items[-1]["rating"],
            }
        )
    return arranged, set_summaries


def build_phase3_1_pack(
    db_path: Path = CANDIDATES_DB,
    *,
    seed: int = PHASE3_1_SEED,
) -> tuple[dict, list[dict]]:
    """Sample 1,101 puzzles across 180 random 5/6/7-puzzle ascending sets from candidates.db."""
    if not db_path.exists():
        raise FileNotFoundError(f"Missing candidate DB at {db_path}")

    exclude_ids, exclude_fens = _existing_reserved()
    con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "SELECT id, fen, start_fen, moves, solver_moves, rating, rd, "
            "popularity, plays, game_url, opening_tags FROM candidates "
            "WHERE rating BETWEEN 1200 AND 2500"
        ).fetchall()
        theme_rows = con.execute("SELECT candidate_id, theme FROM candidate_themes").fetchall()
    finally:
        con.close()

    themes_map: dict[str, list[str]] = {}
    for tr in theme_rows:
        themes_map.setdefault(tr["candidate_id"], []).append(tr["theme"])

    pools: list[list[dict]] = [[] for _ in PHASE3_1_BANDS]
    seen_fens = set(exclude_fens)
    for row in rows:
        if row["id"] in exclude_ids or not _strict(row):
            continue
        solver_moves = row["solver_moves"].split()
        if not solver_moves or len(solver_moves) > PHASE3_1_MAX_SOLVER_MOVES:
            continue
        themes = themes_map.get(row["id"], [])
        track_key = _matching_track(set(themes))
        if track_key is None:
            continue
        nfen = normalize_fen(row["start_fen"])
        if nfen in seen_fens:
            continue
        seen_fens.add(nfen)
        rating = row["rating"]
        band_idx = next(
            (i for i, (lo, hi) in enumerate(PHASE3_1_BANDS) if lo <= rating <= hi),
            None,
        )
        if band_idx is None:
            continue
        pools[band_idx].append(
            {
                "id": row["id"],
                "fen": row["fen"],
                "start_fen": row["start_fen"],
                "moves": row["moves"].split(),
                "solver_moves": solver_moves,
                "rating": rating,
                "rd": row["rd"],
                "popularity": row["popularity"],
                "plays": row["plays"],
                "themes": sorted(themes),
                "track": track_key,
                "game_url": row["game_url"] or "",
                "opening_tags": row["opening_tags"].split() if row["opening_tags"] else [],
            }
        )

    rng = random.Random(seed)
    for pool in pools:
        rng.shuffle(pool)

    sizes: list[int] = []
    for size, count in PHASE3_1_SIZE_COUNTS:
        sizes.extend([size] * count)
    rng.shuffle(sizes)

    band_ptrs = [0] * len(PHASE3_1_BANDS)
    puzzles: list[dict] = []
    set_summaries: list[dict] = []
    deck_idx = 0

    for set_index, size in enumerate(sizes, start=1):
        band_choices = list(range(len(PHASE3_1_BANDS)))
        if size == 6:
            band_choices.append(rng.choice(PHASE3_1_EXTRA_BANDS))
        elif size == 7:
            band_choices.extend(rng.sample(PHASE3_1_EXTRA_BANDS, 2))

        chosen: list[dict] = []
        for b_idx in band_choices:
            ptr = band_ptrs[b_idx]
            if ptr >= len(pools[b_idx]):
                raise RuntimeError(f"Exhausted band {PHASE3_1_BANDS[b_idx]} at set {set_index}")
            chosen.append(dict(pools[b_idx][ptr]))
            band_ptrs[b_idx] += 1

        chosen.sort(key=lambda p: (p["rating"], p["id"]))
        for pos, item in enumerate(chosen, start=1):
            deck_idx += 1
            item["pack"] = "p3_1"
            item["set_index"] = set_index
            item["set_position"] = pos
            item["deck_index"] = deck_idx
            puzzles.append(item)

        set_summaries.append(
            {
                "set_index": set_index,
                "count": len(chosen),
                "min_rating": chosen[0]["rating"],
                "max_rating": chosen[-1]["rating"],
            }
        )

    payload = {
        "schema_version": 1,
        "pack": "p3_1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "meta": {
            "count": len(puzzles),
            "sets": len(sizes),
            "min_rating": min(p["rating"] for p in puzzles),
            "max_rating": max(p["rating"] for p in puzzles),
            "themes_hidden": True,
            "rating_hidden": False,
            "rated": True,
            "set_sizes": "5–7 (random per set, 180 sets)",
            "source": "candidates.db (13 tracks + subtags)",
        },
        "puzzles": puzzles,
    }
    return payload, set_summaries


def build_all(pack_dir: Path = PACK_DIR) -> dict:
    """Create phase3_1.json (new) and phase3_2.json / phase3_3.json (rearranged from part2/part3)."""
    p2_src = pack_dir / "part2.json"
    if not p2_src.exists():
        p2_src = pack_dir / "phase3_2.json"
    p3_src = pack_dir / "part3.json"
    if not p3_src.exists():
        p3_src = pack_dir / "phase3_3.json"

    p2_payload = json.loads(p2_src.read_text(encoding="utf-8"))
    p3_payload = json.loads(p3_src.read_text(encoding="utf-8"))

    p2_arranged, p2_sets = arrange_into_ladder_sets(p2_payload["puzzles"])
    for item in p2_arranged:
        item["pack"] = "p3_2"
    p2_out = {
        **p2_payload,
        "pack": "p3_2",
        "meta": {
            **p2_payload.get("meta", {}),
            "count": len(p2_arranged),
            "sets": len(p2_sets),
            "set_groups": "5x10, 10x20, 25x10, 50x10, 101x1",
        },
        "puzzles": p2_arranged,
    }

    p3_arranged, p3_sets = arrange_into_ladder_sets(p3_payload["puzzles"])
    for item in p3_arranged:
        item["pack"] = "p3_3"
    p3_out = {
        **p3_payload,
        "pack": "p3_3",
        "meta": {
            **p3_payload.get("meta", {}),
            "count": len(p3_arranged),
            "sets": len(p3_sets),
            "set_groups": "5x10, 10x20, 25x10, 50x10, 101x1",
        },
        "puzzles": p3_arranged,
    }

    (pack_dir / "phase3_2.json").write_text(json.dumps(p2_out, indent=1), encoding="utf-8")
    (pack_dir / "phase3_3.json").write_text(json.dumps(p3_out, indent=1), encoding="utf-8")

    p31_out, p31_sets = build_phase3_1_pack()
    (pack_dir / "phase3_1.json").write_text(json.dumps(p31_out, indent=1), encoding="utf-8")

    return {
        "p3_1": {"count": len(p31_out["puzzles"]), "sets": len(p31_sets)},
        "p3_2": {"count": len(p2_arranged), "sets": len(p2_sets)},
        "p3_3": {"count": len(p3_arranged), "sets": len(p3_sets)},
    }
