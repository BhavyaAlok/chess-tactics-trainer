"""Hand-written puzzles for Admin Mode: validation and construction."""
from __future__ import annotations

import pytest

from app.services import custom_puzzles as cp
from tactics.config import MAX_ANY_SOLVER_MOVES, MAX_RATING, MIN_RATING

START = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"  # white to play Ra8#


def test_single_move_line():
    fen, line, solver = cp.parse_custom_line(START, "a1a8")
    assert fen == START and line == ["a1a8"] and solver == ["a1a8"]


def test_san_moves_are_accepted_and_whitespace_normalised():
    _, line, _ = cp.parse_custom_line("  " + START.replace(" ", "   "), "Ra8#")
    assert line == ["a1a8"]


def test_opponent_replies_sit_between_solver_moves():
    fen = "4k3/8/8/8/8/8/4P3/4K2R w - - 0 1"
    _, line, solver = cp.parse_custom_line(fen, "h1h8 e8e7 h8h7")
    assert line == ["h1h8", "e8e7", "h8h7"]
    assert solver == ["h1h8", "h8h7"]


@pytest.mark.parametrize(
    ("fen", "moves", "message"),
    [
        ("not a fen", "e2e4", "not a valid chess position"),
        ("8/8/8/8/8/8/8/8 w - - 0 1", "e2e4", "not a legal position"),
        (START, "", "at least one"),
        ("4k3/8/8/8/8/8/4P3/4K2R w - - 0 1", "h1h8 e8e7", "End the line with the solver"),
    ],
)
def test_invalid_lines_raise_helpful_errors(fen, moves, message):
    with pytest.raises(ValueError, match=message):
        cp.parse_custom_line(fen, moves)


def test_illegal_move_is_rejected():
    with pytest.raises(ValueError):
        cp.parse_custom_line(START, "a1a9")


def test_too_many_solver_moves_is_rejected():
    # A rook and a king shuffling back and forth gives an arbitrarily long legal line.
    rook, king = ["a1a2", "a2a1"], ["e8d8", "d8e8"]
    line = []
    for i in range(MAX_ANY_SOLVER_MOVES + 1):
        line.append(rook[i % 2])
        if i < MAX_ANY_SOLVER_MOVES:
            line.append(king[i % 2])
    with pytest.raises(ValueError, match="limited to"):
        cp.parse_custom_line("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", " ".join(line))


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ["custom"]),
        (None, ["custom"]),
        ("fork, pin  fork", ["fork", "pin"]),
        ("we!rd $theme-1_x", ["werd", "theme-1_x"]),
        (" ".join(f"t{i}" for i in range(30)), [f"t{i}" for i in range(cp.MAX_CUSTOM_THEMES)]),
    ],
)
def test_theme_sanitising(raw, expected):
    assert cp.parse_themes(raw) == expected


def test_built_puzzle_has_the_pack_entry_shape():
    puzzle = cp.build_custom_puzzle(
        fen_raw=START, moves_raw="a1a8", rating=1650, themes_raw="backRankMate"
    )
    assert puzzle["id"].startswith("custom_") and puzzle["custom"] is True
    assert puzzle["moves"] == ["", "a1a8"] and puzzle["solver_moves"] == ["a1a8"]
    assert puzzle["start_fen"] == puzzle["fen"] == START
    assert puzzle["themes"] == ["backRankMate"] and puzzle["rating"] == 1650


def test_ids_are_unique():
    ids = {
        cp.build_custom_puzzle(fen_raw=START, moves_raw="a1a8", rating=1500, themes_raw="")["id"]
        for _ in range(20)
    }
    assert len(ids) == 20


@pytest.mark.parametrize(
    ("rating", "expected"), [(10, MIN_RATING), (99999, MAX_RATING), ("1700", 1700)]
)
def test_rating_is_clamped(rating, expected):
    puzzle = cp.build_custom_puzzle(
        fen_raw=START, moves_raw="a1a8", rating=rating, themes_raw=""
    )
    assert puzzle["rating"] == expected


@pytest.mark.parametrize("rating", [None, "abc", ""])
def test_non_numeric_rating_is_rejected(rating):
    with pytest.raises(ValueError, match="whole number"):
        cp.build_custom_puzzle(fen_raw=START, moves_raw="a1a8", rating=rating, themes_raw="")
