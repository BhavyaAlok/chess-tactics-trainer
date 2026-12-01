"""Candidate filtering and deterministic ladder sampling."""
from __future__ import annotations

import bisect
from collections import Counter
from collections.abc import Iterable, Sequence

from .config import (
    FLOOR_QUALITY,
    RELAXED_QUALITY,
    STRICT_QUALITY,
    TACTICAL_THEMES,
    Quality,
    SubBucket,
    Track,
)
from .models import Puzzle, Selected, TrackReport


def quality_ok(p: Puzzle, q: Quality) -> bool:
    return (
        p.popularity >= q.min_popularity
        and p.plays >= q.min_plays
        and p.rd <= q.max_rd
    )


def theme_match(p: Puzzle, themes: Sequence[str], match: str = "any") -> bool:
    if not themes:
        return True
    if match == "all":
        return all(t in p.themes for t in themes)
    return any(t in p.themes for t in themes)


def filter_match(p: Puzzle, name: str | None) -> bool:
    if not name:
        return True
    if name == "f_sac":
        return any(s in p.sac_squares for s in ("f7", "f2"))
    if name == "g_h_sac":
        return any(s in p.sac_squares for s in ("g7", "h7", "g2", "h2"))
    if name == "draw":
        return p.ends_in_draw
    return True


class Pool:
    """The sampled puzzle pool plus the globally selected IDs/FENs."""

    def __init__(self, puzzles: Iterable[Puzzle]):
        self.all: list[Puzzle] = list(puzzles)
        self.used_ids: set[str] = set()
        self.used_fens: set[str] = set()

    def available(self, candidates: Iterable[Puzzle]) -> list[Puzzle]:
        return [
            p
            for p in candidates
            if p.id not in self.used_ids and p.norm_fen not in self.used_fens
        ]

    def mark(self, p: Puzzle) -> None:
        self.used_ids.add(p.id)
        self.used_fens.add(p.norm_fen)

    def mark_many(self, puzzles: Iterable[Puzzle]) -> None:
        for p in puzzles:
            self.mark(p)


def dedupe_fens(puzzles: Iterable[Puzzle]) -> list[Puzzle]:
    """Keep the most popular puzzle for each normalised start position."""
    best: dict[str, Puzzle] = {}
    for p in puzzles:
        old = best.get(p.norm_fen)
        if old is None:
            best[p.norm_fen] = p
            continue
        if (p.popularity, p.plays, -p.rd, -p.rating) > (
            old.popularity,
            old.plays,
            -old.rd,
            -old.rating,
        ):
            best[p.norm_fen] = p
    return list(best.values())


def _score(
    p: Puzzle,
    target: float,
    *,
    purity_themes: frozenset[str],
    own_themes: frozenset[str],
    prefer: frozenset[str],
    theme_counts: Counter[str] | None,
    soft_cap: int,
    hard_cap: int,
) -> float:
    score = abs(p.rating - target)
    if purity_themes:
        overlap = len((p.themes & purity_themes) - own_themes)
        score += overlap * 4
    if prefer and (p.themes & prefer):
        score -= 30
    if theme_counts is not None:
        for theme in p.themes:
            count = theme_counts[theme]
            if count >= hard_cap:
                score += 10_000
            elif count >= soft_cap:
                score += 250
    return score


def _best_in_window(
    candidates: Sequence[Puzzle],
    ratings: Sequence[int],
    target: float,
    window: int,
    pool: Pool,
    last_rating: int,
    *,
    purity_themes: frozenset[str],
    own_themes: frozenset[str],
    prefer: frozenset[str],
    theme_counts: Counter[str] | None,
    soft_cap: int,
    hard_cap: int,
) -> Puzzle | None:
    i0 = bisect.bisect_left(ratings, target - window)
    i1 = bisect.bisect_right(ratings, target + window)
    best: Puzzle | None = None
    best_score = float("inf")
    for p in candidates[i0:i1]:
        if p.rating < last_rating:
            continue
        if p.id in pool.used_ids or p.norm_fen in pool.used_fens:
            continue
        score = _score(
            p,
            target,
            purity_themes=purity_themes,
            own_themes=own_themes,
            prefer=prefer,
            theme_counts=theme_counts,
            soft_cap=soft_cap,
            hard_cap=hard_cap,
        )
        if score < best_score or (score == best_score and best is not None and p.id < best.id):
            best = p
            best_score = score
    return best


def _interp_curve(t: float, points: Sequence[tuple[float, float]]) -> float:
    if t <= points[0][0]:
        return points[0][1]
    if t >= points[-1][0]:
        return points[-1][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        if x0 <= t <= x1:
            span = x1 - x0
            if span <= 0:
                return y1
            return y0 + (y1 - y0) * ((t - x0) / span)
    return t


def select_ladder(
    pool: Pool,
    candidates: Iterable[Puzzle],
    n: int,
    lo: int,
    hi: int,
    *,
    purity_themes: frozenset[str] = frozenset(),
    own_themes: frozenset[str] = frozenset(),
    prefer: frozenset[str] = frozenset(),
    theme_caps: bool = False,
    curve: Sequence[tuple[float, float]] | None = None,
) -> list[tuple[Puzzle, float]]:
    """Pick n puzzles whose ratings climb from lo to hi.

    The search is deterministic. If the top of the range is too sparse, the
    remaining picks are filled with the closest available puzzles and the
    caller sorts/labels the result; this keeps the requested count.
    """
    if n <= 0:
        return []
    cands = pool.available(candidates)
    if not cands:
        return []
    in_band = [p for p in cands if lo <= p.rating <= hi]
    if len(in_band) >= n:
        cands = in_band
    cands.sort(key=lambda p: (p.rating, p.id))
    ratings = [p.rating for p in cands]

    min_r = ratings[0]
    max_r = ratings[-1]
    lo_eff = min(max(lo, min_r), max_r)
    hi_eff = min(max(hi, lo_eff), max_r)

    if n == 1:
        targets = [float(lo_eff)]
    elif curve:
        targets = [
            lo_eff + (hi_eff - lo_eff) * _interp_curve(i / (n - 1), curve)
            for i in range(n)
        ]
    else:
        targets = [lo_eff + (hi_eff - lo_eff) * i / (n - 1) for i in range(n)]

    soft_cap = max(25, int(n * 0.12))
    hard_cap = max(40, int(n * 0.20))
    theme_counts: Counter[str] | None = Counter() if theme_caps else None

    selected: list[tuple[Puzzle, float]] = []
    last_rating = -1

    for target in targets:
        pick: Puzzle | None = None
        for window in (20, 40, 80, 160, 320, 640, 1280, 2560, 5120, 10000):
            pick = _best_in_window(
                cands,
                ratings,
                target,
                window,
                pool,
                last_rating,
                purity_themes=purity_themes,
                own_themes=own_themes,
                prefer=prefer,
                theme_counts=theme_counts,
                soft_cap=soft_cap,
                hard_cap=hard_cap,
            )
            if pick is not None:
                break
        if pick is None:
            # Nothing at/above the last rating: take the next available upward.
            start = bisect.bisect_left(ratings, last_rating)
            for p in cands[start:]:
                if p.id not in pool.used_ids and p.norm_fen not in pool.used_fens:
                    pick = p
                    break
        if pick is None:
            break
        selected.append((pick, target))
        pool.mark(pick)
        last_rating = pick.rating
        if theme_counts is not None:
            for theme in pick.themes:
                theme_counts[theme] += 1

    # Fill a sparse top without breaking the global count. These picks are
    # allowed below last_rating, then the caller sorts the whole ladder.
    if len(selected) < n:
        for target in targets[len(selected):]:
            pick = _best_in_window(
                cands,
                ratings,
                target,
                10000,
                pool,
                -1,
                purity_themes=purity_themes,
                own_themes=own_themes,
                prefer=prefer,
                theme_counts=theme_counts,
                soft_cap=soft_cap,
                hard_cap=hard_cap,
            )
            if pick is None:
                break
            selected.append((pick, target))
            pool.mark(pick)
            if theme_counts is not None:
                for theme in pick.themes:
                    theme_counts[theme] += 1

    selected.sort(key=lambda item: (item[0].rating, item[0].id))
    return selected


def _targets_for_final(picks: Sequence[tuple[Puzzle, str | None]]) -> list[float]:
    if not picks:
        return []
    if len(picks) == 1:
        return [float(picks[0][0].rating)]
    lo = picks[0][0].rating
    hi = picks[-1][0].rating
    return [lo + (hi - lo) * i / (len(picks) - 1) for i in range(len(picks))]


def select_track(
    pool: Pool,
    track: Track,
    *,
    max_solver_moves: int,
    purity_themes: frozenset[str],
    curve: Sequence[tuple[float, float]] | None = None,
) -> tuple[list[Selected], TrackReport]:
    """Select one Part 1 track, using sub-buckets where configured."""

    def candidates_for(q: Quality | None) -> list[Puzzle]:
        out: list[Puzzle] = []
        for p in pool.all:
            if p.solver_move_count < 1 or p.solver_move_count > max_solver_moves:
                continue
            if not theme_match(p, track.themes, track.match):
                continue
            if q is not None and not quality_ok(p, q):
                continue
            out.append(p)
        return out

    tier = "strict"
    candidates = candidates_for(STRICT_QUALITY)
    if len(pool.available(candidates)) < track.count:
        tier = "relaxed"
        candidates = candidates_for(RELAXED_QUALITY)
    if len(pool.available(candidates)) < track.count:
        tier = "floor"
        candidates = candidates_for(FLOOR_QUALITY)
    if len(pool.available(candidates)) < track.count:
        tier = "all"
        candidates = candidates_for(None)

    own = frozenset(track.themes)
    prefer = frozenset(track.prefer)
    picks: list[tuple[Puzzle, str | None]] = []
    sub_counts: dict[str, int] = {}
    filled = 0

    for sb in track.sub_buckets:
        sb_cands = [
            p
            for p in candidates
            if theme_match(p, sb.themes, sb.match) and filter_match(p, sb.filter)
        ]
        sb_prefer = prefer | frozenset(sb.prefer)
        sb_own = frozenset(sb.themes)
        sb_picks = select_ladder(
            pool,
            sb_cands,
            sb.count,
            track.lo,
            track.hi,
            purity_themes=purity_themes,
            own_themes=sb_own,
            prefer=sb_prefer,
            curve=curve,
        )
        sub_counts[sb.key] = len(sb_picks)
        picks.extend((p, sb.key) for p, _ in sb_picks)

    if len(picks) < track.count:
        need = track.count - len(picks)
        extra = select_ladder(
            pool,
            candidates,
            need,
            track.lo,
            track.hi,
            purity_themes=purity_themes,
            own_themes=own,
            prefer=prefer,
            curve=curve,
        )
        picks.extend((p, "extra") for p, _ in extra)
        filled += len(extra)

    # Last resort: drop quality gates entirely for this track.
    if len(picks) < track.count:
        need = track.count - len(picks)
        broad = candidates_for(None)
        extra = select_ladder(
            pool,
            broad,
            need,
            track.lo,
            track.hi,
            purity_themes=purity_themes,
            own_themes=own,
            prefer=prefer,
            curve=curve,
        )
        picks.extend((p, "extra") for p, _ in extra)
        filled += len(extra)
        if extra:
            tier = "all"

    picks.sort(key=lambda item: (item[0].rating, item[0].id))
    targets = _targets_for_final(picks)
    selected: list[Selected] = []
    for i, ((p, subtheme), target) in enumerate(zip(picks, targets, strict=False)):
        selected.append(
            Selected(
                puzzle=p,
                track=track.key,
                track_index=i,
                target_rating=target,
                subtheme=subtheme,
            )
        )

    notes: list[str] = []
    if tier != "strict":
        notes.append(f"quality relaxed to {tier}")
    if filled:
        notes.append(f"{filled} filled from the general track pool")
    if len(selected) < track.count:
        notes.append(f"short by {track.count - len(selected)}")

    report = TrackReport(
        key=track.key,
        label=track.label,
        requested=track.count,
        selected=len(selected),
        min_rating=selected[0].rating if selected else None,
        max_rating=selected[-1].rating if selected else None,
        quality=tier,
        sub_buckets=sub_counts,
        filled=filled,
        notes=notes,
    )
    return selected, report


def select_mixed(
    pool: Pool,
    n: int,
    lo: int,
    hi: int,
    *,
    max_solver_moves: int,
) -> tuple[list[tuple[Puzzle, float]], str, int]:
    """Select an uncategorised tactical ladder."""

    def candidates_for(q: Quality | None) -> list[Puzzle]:
        out = []
        for p in pool.all:
            if p.solver_move_count < 1 or p.solver_move_count > max_solver_moves:
                continue
            if not (p.themes & TACTICAL_THEMES):
                continue
            if q is not None and not quality_ok(p, q):
                continue
            out.append(p)
        return out

    tier = "strict"
    candidates = candidates_for(STRICT_QUALITY)
    if len(pool.available(candidates)) < n:
        tier = "relaxed"
        candidates = candidates_for(RELAXED_QUALITY)
    if len(pool.available(candidates)) < n:
        tier = "floor"
        candidates = candidates_for(FLOOR_QUALITY)
    if len(pool.available(candidates)) < n:
        tier = "all"
        candidates = candidates_for(None)

    picks = select_ladder(
        pool,
        candidates,
        n,
        lo,
        hi,
        theme_caps=True,
    )
    filled = 0
    if len(picks) < n:
        # Keep the count even if the strict range is exhausted. Prefer high
        # ratings so the top of the ladder stays as hard as possible.
        remaining = sorted(
            (
                p
                for p in pool.all
                if p.id not in pool.used_ids
                and p.norm_fen not in pool.used_fens
                and p.solver_move_count <= max_solver_moves
            ),
            key=lambda p: (-p.rating, -p.popularity, p.id),
        )
        tactical = [p for p in remaining if p.themes & TACTICAL_THEMES]
        ordered = tactical + [p for p in remaining if p not in tactical]
        for p in ordered[: n - len(picks)]:
            picks.append((p, float(p.rating)))
            pool.mark(p)
            filled += 1
        picks.sort(key=lambda item: (item[0].rating, item[0].id))

    return picks, tier, filled
