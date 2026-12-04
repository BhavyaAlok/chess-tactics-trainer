"""Progress persistence against a real (temporary) SQLite file."""
from __future__ import annotations

import pytest

from app import progress
from app.domain import packs
from app.progress import rating
from app.progress.dashboard import summarize_states

pytestmark = pytest.mark.usefixtures("state_dir")


def _complete(puzzle_id="p-1", *, pack=packs.P2, track=None, result="solved",
              first_try=True, puzzle_rating=1500, **extra):
    return progress.record_completion(
        puzzle_id=puzzle_id,
        pack=pack,
        track=track,
        result=result,
        first_try=first_try,
        elapsed_ms=extra.get("elapsed_ms", 1000),
        hints=extra.get("hints", 0),
        wrong_moves=extra.get("wrong_moves", 0),
        ply=extra.get("ply", 2),
        puzzle_rating=puzzle_rating,
    )  # fmt: skip


def test_fresh_database_starts_at_the_default_rating():
    assert progress.user_rating() == rating.START_RATING
    assert progress.all_states() == {}
    assert progress.get_state("nope") is None


def test_first_clean_solve_raises_rating_and_is_logged():
    out = _complete()
    assert out["delta"] == 12
    assert out["rating_before"] == 1500 and out["rating_after"] == 1512
    assert progress.user_rating() == 1512
    assert out["state"]["solved"] == 1 and out["state"]["box"] == 1
    history = progress.dashboard({packs.P2: 1})["rating_history"]
    assert [h["rating"] for h in history] == [1512]


def test_replaying_a_puzzle_cannot_inflate_the_rating():
    _complete()
    again = _complete()
    assert again["delta"] == 0
    assert progress.user_rating() == 1512
    assert progress.get_state("p-1")["attempts"] == 2


def test_a_miss_on_first_completion_costs_rating_and_is_due_now():
    out = _complete(result="missed", first_try=False, wrong_moves=1)
    assert out["delta"] < 0
    assert out["state"]["solved"] == 0 and out["state"]["wrong"] == 1
    assert [s["puzzle_id"] for s in progress.mistakes()] == ["p-1"]
    assert [s["puzzle_id"] for s in progress.due_list()] == ["p-1"]
    assert progress.solved_list() == []


def test_solved_with_help_is_stored_as_missed():
    out = _complete(result="solved", first_try=False, hints=1)
    assert out["state"]["last_result"] == "missed"
    assert out["state"]["solved"] == 0


def test_revealing_after_solving_keeps_it_solved_but_resets_the_box():
    _complete()
    out = _complete(result="revealed", first_try=False)
    assert out["state"]["solved"] == 1 and out["state"]["revealed"] == 1
    assert out["state"]["box"] == 1 and out["delta"] == 0


def test_phase0_never_changes_the_rating():
    out = _complete(pack=packs.P0_TAGGED, result="missed", first_try=False)
    assert out["delta"] == 0 and progress.user_rating() == rating.START_RATING
    assert progress.dashboard({})["rating_history"] == []


def test_part1_uses_the_small_k_factor():
    out = _complete(pack=packs.P1, track="fork")
    assert out["delta"] == 1  # round(2 * 0.5)


def test_rating_stored_with_garbage_falls_back_to_default():
    progress.set_meta("user_rating", "not-a-number")
    assert progress.user_rating() == rating.START_RATING


def test_attempts_are_logged_with_clamped_numbers():
    _complete(elapsed_ms=-10, hints=-1, wrong_moves=-1)
    row = progress.dashboard({packs.P2: 1})["recent"][0]
    assert (row["time_ms"], row["hints"], row["wrong_moves"]) == (0, 0, 0)
    assert row["correct"] == 1 and row["first_try"] == 1


def test_session_is_recorded_with_the_current_rating():
    _complete()
    sid = progress.record_session(
        pack="p2", track=None, mode="train", started_at="2026-01-01T00:00:00+00:00",
        total=5, solved=4, first_try=3, assisted=1, elapsed_ms=60_000,
    )  # fmt: skip
    session = progress.dashboard({})["sessions"][0]
    assert session["id"] == sid and session["total"] == 5
    assert session["rating_before"] == session["rating_after"] == 1512


def test_review_queues_are_ordered_and_limited():
    for i in range(3):
        _complete(f"m{i}", result="missed", first_try=False)
    assert len(progress.mistakes(limit=2)) == 2
    _complete("ok")
    assert [s["puzzle_id"] for s in progress.solved_list()] == ["ok"]


def test_phase0_example_progress_is_idempotent():
    progress.mark_phase0_example("fork", "ex1")
    progress.mark_phase0_example("fork", "ex1")
    progress.mark_phase0_example("pin", "ex2")
    assert progress.phase0_completed_map() == {"fork": {"ex1"}, "pin": {"ex2"}}
    summary = progress.phase0_summary({packs.P0_TAGGED: 50})
    assert summary["learn_completed"] == 2
    assert summary["per_pack"][packs.P0_TAGGED] == {
        "total": 50, "attempted": 0, "solved": 0, "mistakes": 0,
    }  # fmt: skip


def test_dashboard_aggregates_packs_tracks_and_accuracy():
    _complete("a", pack=packs.P1, track="fork")
    _complete("b", pack=packs.P1, track="fork", result="missed", first_try=False)
    _complete("c", pack=packs.P2)
    d = progress.dashboard({packs.P1: 10, packs.P2: 5})
    assert d["attempted"] == 3 and d["solved"] == 2 and d["mistakes"] == 1
    assert d["per_pack"][packs.P1] == {
        "total": 10, "attempted": 2, "solved": 1, "revealed": 0, "mistakes": 1,
    }  # fmt: skip
    assert d["per_track"]["fork"]["attempted"] == 2
    assert d["attempts"] == 3
    assert d["accuracy"] == pytest.approx(2 / 3)
    assert d["first_try_rate"] == pytest.approx(2 / 3)


def test_dashboard_on_empty_database_has_no_rates():
    d = progress.dashboard({packs.P1: 3})
    assert d["accuracy"] is None and d["first_try_rate"] is None
    assert d["per_pack"][packs.P1]["total"] == 3
    assert d["rating"] == rating.START_RATING


def test_summarize_states_counts_due_and_mastered():
    def row(**over):
        base = {"pack": "p1", "track": "fork", "solved": 1, "wrong": 0, "revealed": 0,
                "box": 1, "due_at": None, "total_time_ms": 10}  # fmt: skip
        return {**base, **over}

    states = {
        "a": row(box=4, due_at="2026-01-01"),
        "b": row(box=6, due_at="2999-01-01"),
        "c": row(solved=0, wrong=1, revealed=1),
    }
    out = summarize_states(states, {"p1": 3}, "2026-06-01")
    assert out["due"] == 1 and out["mastered"] == 2
    assert out["total_time_ms"] == 30
    assert out["per_track"]["fork"] == {
        "attempted": 3, "solved": 2, "revealed": 1, "mistakes": 1,
    }  # fmt: skip


def test_a_failed_completion_rolls_back_everything(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr("app.progress.repository._rate_first_completion", boom)
    with pytest.raises(RuntimeError):
        _complete()
    assert progress.all_states() == {}
    assert progress.dashboard({})["attempts"] == 0
