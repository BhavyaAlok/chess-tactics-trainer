"""Export, import and reset of the whole progress database."""
from __future__ import annotations

import json

import pytest

from app import progress
from app.domain import packs

pytestmark = pytest.mark.usefixtures("state_dir")


def _seed():
    for i, ok in enumerate((True, False, True)):
        progress.record_completion(
            puzzle_id=f"p{i}", pack=packs.P2, track=None,
            result="solved" if ok else "missed", first_try=ok,
            elapsed_ms=900, hints=0, wrong_moves=0 if ok else 1, ply=2,
            puzzle_rating=1500 + i * 50,
        )  # fmt: skip
    progress.mark_phase0_example("fork", "ex1")
    progress.record_session(
        pack="p2", track=None, mode="train", started_at="2026-01-01T00:00:00+00:00",
        total=3, solved=2, first_try=2, assisted=0, elapsed_ms=1,
    )  # fmt: skip


def test_export_contains_every_table_and_is_json_safe():
    _seed()
    payload = progress.export_all()
    assert set(payload["tables"]) == {
        "puzzle_state", "attempts", "sessions", "rating_history", "meta",
        "phase0_learn_progress",
    }  # fmt: skip
    assert len(payload["tables"]["puzzle_state"]) == 3
    json.dumps(payload)


def test_round_trip_through_reset_restores_identical_data():
    _seed()
    before = progress.export_all()
    progress.reset()
    assert progress.all_states() == {} and progress.user_rating() == 1500
    counts = progress.import_all(before)
    assert counts["puzzle_state"] == 3 and counts["phase0_learn_progress"] == 1
    after = progress.export_all()
    assert after["tables"] == before["tables"]
    assert progress.user_rating() == int(
        next(r["value"] for r in before["tables"]["meta"] if r["key"] == "user_rating")
    )


def test_import_replaces_existing_progress():
    _seed()
    snapshot = progress.export_all()
    progress.record_completion(
        puzzle_id="extra", pack=packs.P2, track=None, result="solved", first_try=True,
        elapsed_ms=1, hints=0, wrong_moves=0, ply=2, puzzle_rating=1500,
    )  # fmt: skip
    progress.import_all(snapshot)
    assert "extra" not in progress.all_states()


def test_reset_restarts_autoincrement_ids():
    _seed()
    progress.reset()
    sid = progress.record_session(
        pack=None, track=None, mode="train", started_at="x", total=0, solved=0,
        first_try=0, assisted=0, elapsed_ms=0,
    )  # fmt: skip
    assert sid == 1


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        "text",
        {},
        {"tables": []},
        {"tables": {"puzzle_state": "nope"}},
        {"tables": {"puzzle_state": ["not a row"]}},
        {"tables": {"puzzle_state": [{"hacked_column": 1}]}},
        {"tables": {"puzzle_state": [{"puzzle_id": "x"}]}},  # misses NOT NULL columns
    ],
)
def test_invalid_imports_are_rejected_and_leave_progress_untouched(payload):
    _seed()
    before = progress.export_all()["tables"]
    with pytest.raises(ValueError):
        progress.import_all(payload)
    assert progress.export_all()["tables"] == before


def test_import_of_an_empty_tables_dict_clears_everything():
    _seed()
    counts = progress.import_all({"tables": {}})
    assert set(counts.values()) == {0}
    assert progress.all_states() == {}
