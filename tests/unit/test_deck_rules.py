"""Deck status/filter rules (pure) and heading selection."""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.domain import packs
from app.services import deck

NOW = "2026-01-10T12:00:00+00:00"
PAST, FUTURE = "2026-01-09T00:00:00+00:00", "2026-02-01T00:00:00+00:00"


def _state(**fields):
    base = {"solved": 0, "wrong": 0, "revealed": 0, "due_at": None}
    return {**base, **fields}


@pytest.mark.parametrize(
    ("state", "status"),
    [
        (None, "new"),
        (_state(solved=1), "solved"),
        (_state(wrong=1), "wrong"),
        (_state(revealed=1), "revealed"),
        (_state(solved=1, wrong=1), "solved"),
        (_state(), "seen"),
    ],
)
def test_puzzle_status(state, status):
    assert deck.puzzle_status(state) == status


@pytest.mark.parametrize(
    ("name", "state", "expected"),
    [
        ("all", None, True),
        ("unknown-filter", _state(solved=1), True),
        ("new", None, True),
        ("new", _state(), False),
        ("unsolved", None, True),
        ("unsolved", _state(solved=1), False),
        ("solved", _state(solved=1), True),
        ("solved", None, False),
        ("wrong", _state(wrong=1), True),
        ("wrong", _state(wrong=1, solved=1), False),
        ("revealed", _state(revealed=1), True),
        ("revealed", _state(revealed=1, solved=1), False),
        ("due", _state(due_at=PAST), True),
        ("due", _state(due_at=FUTURE), False),
        ("due", _state(), False),
        ("due", None, False),
    ],
)
def test_matches_filter(name, state, expected):
    assert deck.matches_filter(state, name, NOW) is expected


def test_deck_titles():
    assert deck.deck_title(packs.P2, None) == packs.PACK_TITLES[packs.P2]
    assert deck.deck_title(packs.P1, "all") == "All Part 1"
    assert deck.deck_title(packs.P1, "mate_in_1").startswith("Part 1 · ")
    assert deck.deck_title(packs.P1, "made_up") == "Part 1 · made_up"
    assert deck.deck_title(packs.P1, None) == packs.PACK_TITLES[packs.P1]


def test_review_mode_heading_ignores_pack(loaded_store):
    assert deck.heading("due", "nonsense", None) == (
        packs.MODE_TITLES["due"],
        packs.MODE_SUBTITLES["due"],
        None,
    )


def test_unknown_pack_heading_is_404(loaded_store):
    with pytest.raises(HTTPException) as exc:
        deck.heading(None, "nope", None)
    assert exc.value.status_code == 404


def test_prealignment_heading_and_set_resolution(loaded_store):
    title, subtitle, set_no = deck.heading(None, packs.PRE, None, None)
    assert (title, set_no) == ("Pre-alignment · Set 1", 1)
    assert "set 1 of 10" in subtitle
    assert deck.heading(None, packs.PRE, None, 10)[2] == 10
    for bad in (0, 11, -1):
        with pytest.raises(HTTPException) as exc:
            deck.resolve_set(bad)
        assert exc.value.status_code == 404
