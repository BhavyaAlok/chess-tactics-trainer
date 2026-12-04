"""Elo maths: pure functions, no database."""
from __future__ import annotations

import pytest

from app.domain import packs
from app.progress import rating


def test_equal_ratings_expect_half():
    assert rating.expected_score(1500, 1500) == pytest.approx(0.5)


def test_expected_score_is_monotonic_and_symmetric():
    assert rating.expected_score(1500, 1300) > 0.5 > rating.expected_score(1500, 1700)
    assert rating.expected_score(1500, 1700) == pytest.approx(
        1 - rating.expected_score(1700, 1500)
    )


def test_part1_uses_the_small_k_factor():
    assert rating.k_factor(packs.P1) == rating.K_FACTOR_P1
    assert rating.k_factor(packs.P2) == rating.k_factor(packs.P3) == rating.K_FACTOR


def test_score_for_outcomes():
    assert rating.score_for(clean_solve=True, stored_result="solved") == 1.0
    assert rating.score_for(clean_solve=False, stored_result="missed") == 0.0
    assert rating.score_for(clean_solve=False, stored_result="revealed") == 0.0
    assert rating.score_for(clean_solve=False, stored_result="skipped") is None


def test_even_match_win_gains_half_k():
    delta, new = rating.rating_change(
        rating=1500, puzzle_rating=1500, pack=packs.P2, score=1.0
    )
    assert delta == 12 and new == 1512


def test_loss_to_much_easier_puzzle_costs_nearly_full_k():
    delta, new = rating.rating_change(
        rating=1500, puzzle_rating=800, pack=packs.P2, score=0.0
    )
    assert (delta, new) == (-24, 1476)


def test_part1_barely_moves_the_rating():
    delta, _ = rating.rating_change(
        rating=1500, puzzle_rating=1500, pack=packs.P1, score=1.0
    )
    assert abs(delta) <= rating.K_FACTOR_P1


@pytest.mark.parametrize(
    ("start", "score", "expected"),
    [(rating.MAX_RATING, 1.0, rating.MAX_RATING), (rating.MIN_RATING, 0.0, rating.MIN_RATING)],
)
def test_rating_is_clamped(start, score, expected):
    _, new = rating.rating_change(
        rating=start, puzzle_rating=start, pack=packs.P2, score=score
    )
    assert new == expected
