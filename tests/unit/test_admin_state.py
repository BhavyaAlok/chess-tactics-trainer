"""Admin Mode persistence: swaps, pending flags, notes, custom puzzles, audit."""
from __future__ import annotations

import json

import pytest

from app.content import admin_state


@pytest.fixture()
def state(state_dir):
    return admin_state


def test_starts_empty(state):
    snap = state.snapshot()
    assert snap["swaps"] == {} and snap["pending"] == [] and snap["audit"] == []
    assert not state.PATH.exists(), "reading must not create the file"


def test_swap_persists_to_disk_and_survives_reload(state):
    state.apply_swap("p1", "old", "new", old_rating=1500, new_rating=1510)
    assert state.swaps_for("p1") == {"old": "new"}
    on_disk = json.loads(state.PATH.read_text(encoding="utf-8"))
    assert on_disk["swaps"] == {"p1": {"old": "new"}}

    state._state = None  # simulate a restart
    assert state.all_swaps() == {"p1": {"old": "new"}}


def test_remove_swap_reports_whether_it_existed_and_prunes_empty_packs(state):
    state.apply_swap("p1", "old", "new")
    assert state.remove_swap("p1", "old") is True
    assert state.remove_swap("p1", "old") is False
    assert state.all_swaps() == {}


def test_pending_flags_toggle_and_stay_sorted(state):
    state.set_pending("b", True)
    state.set_pending("a", True)
    assert sorted(state.pending_ids()) == ["a", "b"] and state.is_pending("a")
    state.set_pending("a", False)
    assert state.pending_ids() == {"b"}
    assert state.snapshot()["pending"] == ["b"]


def test_notes_are_trimmed_and_cleared_when_empty(state):
    saved = state.set_note("p", "  before  ", "after ")
    assert saved == {"before": "before", "after": "after"}
    assert state.get_note("p") == saved
    state.set_note("p", "", "   ")
    assert state.get_note("p") == {"before": "", "after": ""}
    assert "p" not in state.snapshot()["notes"]


def test_unknown_note_is_empty(state):
    assert state.get_note("missing") == {"before": "", "after": ""}


def test_custom_puzzles_round_trip_as_copies(state):
    entry = {"id": "custom_1", "start_fen": "8/8/8/8/8/8/8/K6k w - - 0 1", "moves": ["", "a1a2"]}
    assert state.put_custom(entry) == "custom_1"
    fetched = state.get_custom("custom_1")
    assert fetched == entry
    fetched["moves"].append("x")
    assert state.get_custom("custom_1") == entry, "callers get copies"
    assert state.get_custom("nope") is None


def test_every_mutation_is_audited_and_the_log_is_capped(state):
    state.apply_swap("p1", "a", "b")
    state.set_pending("a", True)
    state.set_note("a", "n")
    assert [e["action"] for e in state.snapshot()["audit"]] == ["swap", "pending", "note"]
    for i in range(1005):  # in memory only; the cap is independent of persistence
        state._audit("pending", puzzle_id=f"id{i}")
    audit = state.snapshot()["audit"]
    assert len(audit) == 1000 and audit[-1]["puzzle_id"] == "id1004"


@pytest.mark.parametrize(
    "garbage",
    ["{not json", "[]", '"text"', "null", json.dumps({"swaps": "x", "pending": 5, "custom": []})],
)
def test_corrupt_state_file_falls_back_to_empty(state, garbage):
    state.PATH.write_text(garbage, encoding="utf-8")
    state._state = None
    snap = state.snapshot()
    assert snap["swaps"] == {} and snap["pending"] == [] and snap["custom"] == {}


def test_normalise_drops_malformed_entries():
    raw = {
        "swaps": {"p1": {"a": "b", "": "x", "c": ""}, "p2": "bad"},
        "pending": ["x", "", None, "x"],
        "custom": {"ok": {"start_fen": "f", "moves": ["m"]}, "bad": {"start_fen": "f"}},
        "notes": {"n": {"before": " b "}, "empty": {"before": "", "after": ""}, "": {"before": "x"}},
        "audit": [{"action": "x"}, "junk"],
    }
    clean = admin_state._normalise(raw)
    assert clean["swaps"] == {"p1": {"a": "b"}}
    assert clean["pending"] == ["x"]
    assert list(clean["custom"]) == ["ok"]
    assert clean["notes"] == {"n": {"before": "b", "after": ""}}
    assert clean["audit"] == [{"action": "x"}]


def test_reset_removes_everything_including_the_file(state):
    state.apply_swap("p1", "a", "b")
    state.reset()
    assert state.all_swaps() == {} and not state.PATH.exists()


def test_write_is_atomic_no_temp_file_left_behind(state):
    state.set_pending("a", True)
    assert [p.name for p in state.PATH.parent.iterdir() if p.name.endswith(".tmp")] == []
