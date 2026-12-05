"""Admin catalogue: theme defaults, filtering and paging."""
from __future__ import annotations

import pytest

from app import progress
from app.content import admin_state
from app.content.store import store
from app.domain import packs
from app.services import admin_catalog as catalog
from tactics.config import PART1_TRACKS

pytestmark = pytest.mark.usefixtures("state_dir", "loaded_store")

BASE = dict(
    pack=None, track=None, status="all", query="", rating_min=None, rating_max=None,
    page=1, per_page=50,
)  # fmt: skip


def _list(**overrides):
    return catalog.list_puzzles(**{**BASE, **overrides})


def test_default_themes_for_a_part1_track_come_from_the_track_config():
    track = PART1_TRACKS[0]
    assert catalog.default_themes({"track": track.key}) == list(track.themes)


def test_default_themes_without_a_track_drop_generic_ones():
    puzzle = {"themes": ["fork", "middlegame", "short", "pin", "skewer", "x", "y"]}
    assert catalog.default_themes(puzzle) == ["fork", "pin", "skewer", "x"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("any", []), (" ANY ", []), ("fork, pin", ["fork", "pin"]), ("fork  pin", ["fork", "pin"])],
)
def test_theme_filter_parsing(raw, expected):
    assert catalog.theme_filter({"themes": ["z"]}, raw) == expected


def test_empty_theme_filter_falls_back_to_the_puzzle_defaults():
    assert catalog.theme_filter({"themes": ["fork"]}, "") == ["fork"]


def test_listing_covers_every_admin_pack_and_pages():
    out = _list()
    assert out["total"] == sum(len(store.entries(p)) for p in catalog.ADMIN_PACKS)
    assert len(out["rows"]) == 50 and out["page"] == 1 and out["pages"] > 1
    assert {r["pack"] for r in _list(per_page=10_000)["rows"]} == set(catalog.ADMIN_PACKS)
    assert packs.P0_TAGGED in catalog.ADMIN_PACKS and packs.P0_MIXED in catalog.ADMIN_PACKS


def test_page_numbers_are_clamped():
    assert _list(page=0)["page"] == 1
    last = _list(page=10_000)
    assert last["page"] == last["pages"] and last["rows"]


def test_filter_by_pack_rating_and_query():
    p2 = _list(pack=packs.P2, per_page=10_000)
    assert {r["pack"] for r in p2["rows"]} == {packs.P2}
    banded = _list(pack=packs.P2, rating_min=1600, rating_max=1700, per_page=10_000)
    assert banded["rows"]
    assert all(1600 <= r["entry"]["rating"] <= 1700 for r in banded["rows"])

    target = store.entries(packs.P2)[0]
    found = _list(query=target["id"].upper())
    assert [r["entry"]["id"] for r in found["rows"]] == [target["id"]]
    assert _list(query="no-such-text-anywhere")["total"] == 0


def test_track_filter_only_applies_to_part1():
    track = PART1_TRACKS[1].key
    p1 = _list(pack=packs.P1, track=track, per_page=10_000)
    assert p1["track"] == track
    assert {r["entry"]["track"] for r in p1["rows"]} == {track}
    ordered = [r["entry"]["track_index"] for r in p1["rows"]]
    assert ordered == sorted(ordered)
    assert _list(pack=packs.P2, track=track)["track"] is None


def test_status_filters_use_progress_and_pending_flags():
    solved = store.entries(packs.P2)[0]
    missed = store.entries(packs.P2)[1]
    for entry, ok in ((solved, True), (missed, False)):
        progress.record_completion(
            puzzle_id=entry["id"], pack=packs.P2, track=None,
            result="solved" if ok else "missed", first_try=ok, elapsed_ms=1,
            hints=0, wrong_moves=0 if ok else 1, ply=2, puzzle_rating=entry["rating"],
        )  # fmt: skip
    admin_state.set_pending(missed["id"], True)

    def ids(status):
        rows = _list(pack=packs.P2, status=status, per_page=10_000)["rows"]
        return {r["entry"]["id"] for r in rows}

    assert ids("solved") == {solved["id"]}
    assert ids("mistakes") == {missed["id"]}
    assert ids("pending") == {missed["id"]}
    assert solved["id"] not in ids("unsolved") and missed["id"] in ids("unsolved")
    assert ids("swapped") == set()


def test_base_query_keeps_only_active_filters():
    out = _list(pack=packs.P2, status="solved", query="abc", per_page=25)
    assert set(out["base_query"].split("&")) == {"pack=p2", "status=solved", "q=abc", "per_page=25"}
    assert _list()["base_query"] == ""


def test_steps_follow_the_solution_line():
    puzzle = store.entries(packs.P1)[0]
    steps = catalog.build_steps(puzzle)
    assert len(steps) == len(puzzle["moves"])
    assert steps[0]["uci"] is None and steps[0]["fen"].split()[0]
    assert [s["uci"] for s in steps[1:]] == puzzle["moves"][1:]
    assert all(s["svg"].startswith("<svg") for s in steps)
    payload = catalog.step_payload(steps)
    assert payload[1]["lichess_position"].startswith("https://lichess.org/analysis/")
    assert "svg" not in payload[0]
