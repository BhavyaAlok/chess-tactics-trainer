"""Build the three curated packs from the 100k sample."""
from __future__ import annotations

import csv
import random
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .candidate_pool import reserved_from_packs
from .config import (
    PACK_FILES,
    PHASE1_LEARN_FILE,
    PHASE1_PACK_FILES,
    PHASE_V_PACK_FILES,
    MAX_ANY_SOLVER_MOVES,
    MAX_RATING,
    MIN_RATING,
    PART1_CURVE_POINTS,
    PART1_MAX_SOLVER_MOVES,
    PART1_TOTAL,
    PART1_TRACKS,
    PART2_COUNT,
    PART2_HI,
    PART2_LO,
    PART2_MAX_SOLVER_MOVES,
    PART3_COUNT,
    PART3_HI,
    PART3_LO,
    PART3_MAX_SOLVER_MOVES,
)
from .lichess import parse_puzzle
from .models import Puzzle, Selected, TrackReport
from .sampling import Pool, dedupe_fens, select_ladder, select_mixed, select_track


@dataclass(slots=True)
class BuildResult:
    part1: list[Selected]
    part2: list[Selected]
    part3: list[Selected]
    track_reports: list[TrackReport]
    report: dict = field(default_factory=dict)


def load_sample(path: Path) -> tuple[list[Puzzle], int]:
    """Read the sampled CSV and validate every puzzle with python-chess."""
    puzzles: list[Puzzle] = []
    bad = 0
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            p = parse_puzzle(row)
            if p is None:
                bad += 1
                continue
            if p.rating < MIN_RATING or p.rating > MAX_RATING:
                continue
            if p.solver_move_count < 1 or p.solver_move_count > MAX_ANY_SOLVER_MOVES:
                continue
            puzzles.append(p)
    return puzzles, bad


def _merge_curriculum(part1: list[Selected]) -> None:
    by_track: dict[str, list[Selected]] = {}
    for s in part1:
        by_track.setdefault(s.track or "extra", []).append(s)
    for items in by_track.values():
        items.sort(key=lambda s: (s.track_index if s.track_index is not None else 0, s.rating))
    priority = {t.key: t.priority for t in PART1_TRACKS}
    priority["extra"] = 999
    pointers = {k: 0 for k in by_track}
    curriculum: list[Selected] = []
    while True:
        best_key = None
        best_track = None
        for track, items in by_track.items():
            i = pointers[track]
            if i >= len(items):
                continue
            s = items[i]
            key = (s.rating, priority.get(track, 998), track)
            if best_key is None or key < best_key:
                best_key = key
                best_track = track
        if best_track is None:
            break
        curriculum.append(by_track[best_track][pointers[best_track]])
        pointers[best_track] += 1
    for i, s in enumerate(curriculum):
        s.curriculum_index = i


def _fill_part1_deficit(
    pool: Pool, part1: list[Selected], need: int
) -> int:
    """Last-resort Part 1 fill. Keeps the requested count."""
    if need <= 0:
        return 0
    preferred = ("fork", "mateIn2", "deflection", "pin", "skewer")
    remaining = [
        p
        for p in pool.all
        if p.id not in pool.used_ids
        and p.norm_fen not in pool.used_fens
        and p.solver_move_count <= PART1_MAX_SOLVER_MOVES
    ]
    remaining.sort(
        key=lambda p: (
            0 if any(t in p.themes for t in preferred) else 1,
            -p.popularity,
            p.rating,
            p.id,
        )
    )
    added = 0
    for p in remaining[:need]:
        pool.mark(p)
        part1.append(
            Selected(
                puzzle=p,
                track="extra",
                track_index=added,
                target_rating=float(p.rating),
                subtheme="deficit_fill",
            )
        )
        added += 1
    return added


def _select_part1(pool: Pool) -> tuple[list[Selected], list[TrackReport]]:
    purity = frozenset(t for track in PART1_TRACKS for t in track.themes)
    part1: list[Selected] = []
    reports: list[TrackReport] = []
    for track in sorted(PART1_TRACKS, key=lambda t: t.priority):
        selected, report = select_track(
            pool,
            track,
            max_solver_moves=PART1_MAX_SOLVER_MOVES,
            purity_themes=purity,
            curve=PART1_CURVE_POINTS,
        )
        part1.extend(selected)
        reports.append(report)

    if len(part1) < PART1_TOTAL:
        added = _fill_part1_deficit(pool, part1, PART1_TOTAL - len(part1))
        reports.append(
            TrackReport(
                key="extra",
                label="Extra tactics",
                requested=added,
                selected=added,
                min_rating=min((s.rating for s in part1 if s.track == "extra"), default=None),
                max_rating=max((s.rating for s in part1 if s.track == "extra"), default=None),
                quality="all",
                sub_buckets={},
                filled=added,
                notes=["Part 1 deficit fill; requested categories were exhausted."],
            )
        )
    elif len(part1) > PART1_TOTAL:
        # Keep the pack exact and release any trimmed puzzles back into the pool.
        for s in part1[PART1_TOTAL:]:
            pool.used_ids.discard(s.puzzle.id)
            pool.used_fens.discard(s.puzzle.norm_fen)
        part1 = part1[:PART1_TOTAL]

    _merge_curriculum(part1)
    report_by_key = {r.key: r for r in reports}
    ordered_reports = [report_by_key[t.key] for t in PART1_TRACKS if t.key in report_by_key]
    if "extra" in report_by_key:
        ordered_reports.append(report_by_key["extra"])
    return part1, ordered_reports


def _part1_report_dict(part1: list[Selected], reports: list[TrackReport]) -> dict:
    return {
        "count": len(part1),
        "tracks": [
            {
                "key": r.key,
                "label": r.label,
                "requested": r.requested,
                "selected": r.selected,
                "min_rating": r.min_rating,
                "max_rating": r.max_rating,
                "quality": r.quality,
                "sub_buckets": r.sub_buckets,
                "filled": r.filled,
                "notes": r.notes,
            }
            for r in reports
        ],
        "min_rating": min((s.rating for s in part1), default=None),
        "max_rating": max((s.rating for s in part1), default=None),
    }


def _selection_pool(puzzles: list[Puzzle], *, practice_only: bool = False) -> Pool:
    """Audit and build against the same positions, excluding packs we preserve."""
    pool = Pool(dedupe_fens(puzzles))
    pool.used_ids, pool.used_fens = reserved_from_packs((
        PHASE1_LEARN_FILE, *PHASE1_PACK_FILES.values(), PACK_FILES["p3_1"], *PHASE_V_PACK_FILES.values()
    ))
    if practice_only:
        ids, fens = reserved_from_packs((PACK_FILES["p3_2"], PACK_FILES["p3_3"]), required=True)
        pool.used_ids.update(ids)
        pool.used_fens.update(fens)
    return pool


def build_part1_only(puzzles: list[Puzzle]) -> tuple[list[Selected], list[TrackReport], dict]:
    """Rebuild Thematic Practice while preserving all other packs."""
    pool = _selection_pool(puzzles, practice_only=True)
    part1, reports = _select_part1(pool)
    return part1, reports, _part1_report_dict(part1, reports)


def build_all(puzzles: list[Puzzle], seed: int) -> BuildResult:
    pool = _selection_pool(puzzles)
    part1, reports = _select_part1(pool)

    # Build the test before the mixed ladder so the scarce high-rating tail
    # is not consumed by Part 2.
    picks3, tier3, filled3 = select_mixed(
        pool,
        PART3_COUNT,
        PART3_LO,
        PART3_HI,
        max_solver_moves=PART3_MAX_SOLVER_MOVES,
    )
    if len(picks3) < PART3_COUNT:
        raise RuntimeError(
            f"Part 3 short: {len(picks3)}/{PART3_COUNT} even after relaxed fill"
        )
    rng = random.Random(seed + 3)
    rng.shuffle(picks3)
    part3 = [
        Selected(
            puzzle=p,
            deck_index=i,
            target_rating=target,
            subtheme=None,
        )
        for i, (p, target) in enumerate(picks3)
    ]

    picks2, tier2, filled2 = select_mixed(
        pool,
        PART2_COUNT,
        PART2_LO,
        PART2_HI,
        max_solver_moves=PART2_MAX_SOLVER_MOVES,
    )
    if len(picks2) < PART2_COUNT:
        raise RuntimeError(
            f"Part 2 short: {len(picks2)}/{PART2_COUNT} even after relaxed fill"
        )
    picks2.sort(key=lambda item: (item[0].rating, item[0].id))
    if len(picks2) == 1:
        p2_targets = [float(picks2[0][0].rating)]
    else:
        lo2 = picks2[0][0].rating
        hi2 = picks2[-1][0].rating
        p2_targets = [lo2 + (hi2 - lo2) * i / (len(picks2) - 1) for i in range(len(picks2))]
    part2 = [
        Selected(
            puzzle=p,
            ladder_index=i,
            target_rating=target,
            subtheme=None,
        )
        for i, ((p, _), target) in enumerate(zip(picks2, p2_targets, strict=False))
    ]

    def theme_summary(selected: list[Selected]) -> dict[str, int]:
        c: Counter[str] = Counter()
        for s in selected:
            c.update(s.puzzle.themes)
        return dict(c.most_common())

    report = {
        "sample_puzzles": len(puzzles),
        "deduped_pool": len(pool.all),
        "part1": _part1_report_dict(part1, reports),
        "part2": {
            "count": len(part2),
            "min_rating": min((s.rating for s in part2), default=None),
            "max_rating": max((s.rating for s in part2), default=None),
            "quality": tier2,
            "filled": filled2,
            "themes": theme_summary(part2),
        },
        "part3": {
            "count": len(part3),
            "min_rating": min((s.rating for s in part3), default=None),
            "max_rating": max((s.rating for s in part3), default=None),
            "quality": tier3,
            "filled": filled3,
            "themes": theme_summary(part3),
        },
        "seed": seed,
    }
    return BuildResult(
        part1=part1,
        part2=part2,
        part3=part3,
        track_reports=reports,
        report=report,
    )
