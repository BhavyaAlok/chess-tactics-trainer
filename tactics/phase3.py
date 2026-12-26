"""Phase 3 pack assembly:

- 3.1 Daily Mixed Sets: 1,101 puzzles across 180 sets (random 5/6/7 puzzles per
  set) sampled from data/candidates.db using only puzzles matching the 13
  tracks + subtags. Each set climbs across 1200–2500.
- 3.2 Mixed Ladder & 3.3 Final Practice Test: keep the existing puzzle order
  and split each pack into a 3-puzzle Starter Set and 122 sets of 9.
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timezone
from pathlib import Path

from .candidate_pool import iter_candidates, reserved_from_packs, track_matches
from .config import (
    CANDIDATES_DB,
    MANIFEST_PATH,
    PACK_DIR,
    PACK_FILES,
    PART1_TRACKS,
    SCHEMA_VERSION,
    STRICT_QUALITY,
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

PHASE3_LADDER_SET_GROUPS: tuple[tuple[int, int], ...] = ((3, 1), (9, 122))
PHASE3_LADDER_SET_DESCRIPTION = ", ".join(
    f"{size}x{count}" for size, count in PHASE3_LADDER_SET_GROUPS
)


def _matching_track(themes: set[str]) -> str | None:
    """Return the first matching track key from the 13 tracks + subtags, or None."""
    for track in PART1_TRACKS:
        if track_matches(track, themes) or any(track_matches(sub, themes) for sub in track.sub_buckets):
            return track.key
    return None


def arrange_into_ladder_sets(
    puzzles: list[dict], *, groups: tuple[tuple[int, int], ...] = PHASE3_LADDER_SET_GROUPS
) -> tuple[list[dict], list[dict]]:
    """Split the existing puzzle sequence into contiguous sets."""
    expected_total = sum(size * count for size, count in groups)
    if len(puzzles) != expected_total:
        raise ValueError(f"Expected {expected_total} puzzles, got {len(puzzles)}")

    arranged: list[dict] = []
    set_summaries: list[dict] = []
    for size, count in groups:
        for _ in range(count):
            set_index = len(set_summaries) + 1
            offset = len(arranged)
            items = puzzles[offset:offset + size]
            for position, item in enumerate(items, start=1):
                arranged.append({**item, "set_index": set_index, "set_position": position})
            set_summaries.append(
                {
                    "set_index": set_index,
                    "count": size,
                    "min_rating": min(item["rating"] for item in items),
                    "max_rating": max(item["rating"] for item in items),
                }
            )
    return arranged, set_summaries


def build_phase3_1_pack(
    db_path: Path = CANDIDATES_DB,
    *,
    seed: int = PHASE3_1_SEED,
    pack_dir: Path = PACK_DIR,
) -> tuple[dict, list[dict]]:
    """Sample 1,101 puzzles across 180 random 5/6/7-puzzle ascending sets from candidates.db."""
    if not db_path.exists():
        raise FileNotFoundError(f"Missing candidate DB at {db_path}")

    exclude_ids, seen_fens = reserved_from_packs(
        path for path in pack_dir.glob("*.json")
        if path.name not in (MANIFEST_PATH.name, PACK_FILES["p3_1"].name)
    )
    pools: list[list[dict]] = [[] for _ in PHASE3_1_BANDS]
    for row in iter_candidates(db_path, low=PHASE3_1_BANDS[0][0], high=PHASE3_1_BANDS[-1][1]):
        if row["id"] in exclude_ids or not STRICT_QUALITY.accepts(row["popularity"], row["plays"], row["rd"]):
            continue
        solver_moves = row["solver_moves"]
        if not solver_moves or len(solver_moves) > PHASE3_1_MAX_SOLVER_MOVES:
            continue
        track_key = _matching_track(set(row["themes"]))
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
        row["track"] = track_key
        pools[band_idx].append(row)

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
        band_choices.extend(rng.sample(PHASE3_1_EXTRA_BANDS, size - len(band_choices)))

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
        "schema_version": SCHEMA_VERSION,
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
            "set_sizes": f"{min(sizes)}–{max(sizes)} (random per set, {len(sizes)} sets)",
            "source": f"{db_path.name} ({len(PART1_TRACKS)} tracks + subtags)",
        },
        "puzzles": puzzles,
    }
    return payload, set_summaries


def ladder_pack(key: str, payload: dict) -> dict:
    """Apply the same set layout to newly selected and previously saved ladders."""
    puzzles, sets = arrange_into_ladder_sets(payload["puzzles"])
    for item in puzzles:
        item["pack"] = key
    meta = {
        **payload.get("meta", {}),
        "count": len(puzzles),
        "sets": len(sets),
        "set_groups": PHASE3_LADDER_SET_DESCRIPTION,
    }
    return {**payload, "pack": key, "meta": meta, "puzzles": puzzles}


def build_all(pack_dir: Path = PACK_DIR) -> dict:
    """Build Phase 3.1 and regroup the existing Phase 3.2 and 3.3 packs."""
    outputs = {}
    for key, legacy_name in (("p3_2", "part2.json"), ("p3_3", "part3.json")):
        path = pack_dir / PACK_FILES[key].name
        source = path if path.exists() else pack_dir / legacy_name
        payload = json.loads(source.read_text(encoding="utf-8"))
        outputs[key] = ladder_pack(key, payload)

    outputs["p3_1"], _ = build_phase3_1_pack(pack_dir=pack_dir)
    for key, payload in outputs.items():
        (pack_dir / PACK_FILES[key].name).write_text(json.dumps(payload, indent=1), encoding="utf-8")
    return {
        key: {"count": payload["meta"]["count"], "sets": payload["meta"]["sets"]}
        for key, payload in outputs.items()
    }
