"""Spaced repetition scheduling and the puzzle-state transition."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.progress import srs

NOW = datetime(2026, 1, 10, 12, 0, 0, tzinfo=timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def _step(old, **overrides):
    args = dict(
        puzzle_id="abc",
        pack="p2",
        track=None,
        clean_solve=True,
        stored_result="solved",
        elapsed_ms=2000,
        hints=0,
        wrong_moves=0,
        now=NOW,
    )
    args.update(overrides)
    return srs.next_state(old, **args)


def test_first_clean_solve_enters_box_one_due_tomorrow():
    state = _step(None)
    assert state["box"] == 1 and state["streak"] == 1
    assert state["due_at"] == _iso(NOW + timedelta(days=srs.BOX_DAYS[1]))
    assert state["solved"] == 1 and state["attempts"] == 1 and state["wrong"] == 0
    assert state["first_solved_at"] == _iso(NOW)
    assert state["best_time_ms"] == 2000


def test_clean_solves_climb_boxes_up_to_the_cap():
    state = None
    for expected_box in (1, 2, 3, 4, 5, 6, 6, 6):
        state = _step(state)
        assert state["box"] == expected_box
    assert state["streak"] == 8
    assert state["due_at"] == _iso(NOW + timedelta(days=srs.BOX_DAYS[srs.MAX_BOX]))


@pytest.mark.parametrize("result", ["missed", "revealed"])
def test_a_miss_resets_to_box_one_due_now(result):
    solved = _step(_step(_step(None)))
    missed = _step(
        solved, clean_solve=False, stored_result=result, wrong_moves=2, hints=1
    )
    assert missed["box"] == 1 and missed["streak"] == 0
    assert missed["due_at"] == _iso(NOW)
    assert missed["solved"] == 1, "a past clean solve is never un-solved"
    assert missed["wrong"] == 1
    assert missed["wrong_moves"] == 2 and missed["hints"] == 1


def test_first_ever_miss_is_not_solved_and_counts_as_wrong():
    state = _step(None, clean_solve=False, stored_result="missed", wrong_moves=1)
    assert state["solved"] == 0 and state["wrong"] == 1
    assert state["first_solved_at"] is None and state["best_time_ms"] is None


def test_revealed_flag_is_sticky():
    revealed = _step(None, clean_solve=False, stored_result="revealed")
    assert revealed["revealed"] == 1
    later = _step(revealed)
    assert later["revealed"] == 1


def test_best_time_keeps_the_minimum_and_ignores_zero():
    first = _step(None, elapsed_ms=5000)
    faster = _step(first, elapsed_ms=3000)
    slower = _step(faster, elapsed_ms=9000)
    untimed = _step(slower, elapsed_ms=0)
    assert [s["best_time_ms"] for s in (first, faster, slower, untimed)] == [
        5000, 3000, 3000, 3000,
    ]  # fmt: skip
    assert untimed["total_time_ms"] == 5000 + 3000 + 9000


def test_first_solved_at_is_never_overwritten():
    first = _step(None)
    later = _step(first, now=NOW + timedelta(days=3))
    assert later["first_solved_at"] == _iso(NOW)


def test_negative_client_numbers_are_ignored():
    state = _step(None, elapsed_ms=-5, hints=-1, wrong_moves=-2)
    assert state["total_time_ms"] == 0 and state["hints"] == 0 and state["wrong_moves"] == 0


def test_non_clean_unknown_result_keeps_existing_due_date():
    old = _step(None)
    box, streak, due = srs.schedule(
        old=old, clean_solve=False, stored_result="seen", now=NOW + timedelta(days=1)
    )
    assert (box, streak, due) == (1, 0, old["due_at"])
