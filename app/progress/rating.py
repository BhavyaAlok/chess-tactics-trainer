"""Elo-style rating maths. Pure functions; persistence lives elsewhere."""
from __future__ import annotations

from app.domain import packs

START_RATING = 1500
MIN_RATING = 400
MAX_RATING = 3000
K_FACTOR = 24
# Phase 2.1 is a long, easy curriculum; a tiny K keeps it from swinging the rating.
K_FACTOR_P2 = 2


def expected_score(user: int, puzzle: int) -> float:
    return 1.0 / (1.0 + 10.0 ** ((puzzle - user) / 400.0))


def k_factor(pack: str) -> int:
    return K_FACTOR_P2 if pack == packs.P2_1 else K_FACTOR


def score_for(*, clean_solve: bool, stored_result: str) -> float | None:
    """Elo score of a first completion, or None when it must not be rated."""
    if clean_solve:
        return 1.0
    if stored_result == "skipped":
        return None
    return 0.0


def rating_change(
    *, rating: int, puzzle_rating: int, pack: str, score: float
) -> tuple[int, int]:
    """Return ``(delta, new_rating)``; the new rating is clamped to the bounds."""
    delta = round(k_factor(pack) * (score - expected_score(rating, puzzle_rating)))
    return delta, max(MIN_RATING, min(MAX_RATING, rating + delta))
