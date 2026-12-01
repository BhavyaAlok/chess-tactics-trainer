"""Move validation, hint/solution and progress-recording tests."""
from __future__ import annotations

import chess
import pytest

from app.data import store
from app.game import hint, solution, validate_move


@pytest.fixture(scope="module", autouse=True)
def loaded_store():
    store.load()


FIXTURES = {
    "HEfrI": {
        "id": "HEfrI",
        "pack": "p1",
        "track": "mate_in_2",
        "fen": "5r1k/1R4p1/p7/1p6/1P6/P5PB/2RnrPKP/8 w - - 1 32",
        "start_fen": "5r1k/1R4p1/p7/1p6/1P4B1/P5P1/2RnrPKP/8 b - - 2 32",
        "moves": ["h3g4", "f8f2", "g2h3", "f2h2"],
        "solver_moves": ["f8f2", "f2h2"],
        "rating": 1200,
        "themes": ["endgame", "mate", "mateIn2", "short"],
    },
    "Fd3iZ": {
        "id": "Fd3iZ",
        "pack": "p1",
        "track": "mate_in_1",
        "fen": "rR5k/P4R1p/2p2N2/8/1p4p1/8/PKP4r/5q2 b - - 1 46",
        "start_fen": "1r5k/P4R1p/2p2N2/8/1p4p1/8/PKP4r/5q2 w - - 0 47",
        "moves": ["a8b8", "a7b8q"],
        "solver_moves": ["a7b8q"],
        "rating": 1737,
        "themes": ["advancedPawn", "endgame", "master", "mate", "mateIn1", "oneMove", "promotion"],
    },
}


def get(puzzle_id: str) -> dict:
    puzzle = store.get(puzzle_id) or FIXTURES.get(puzzle_id)
    assert puzzle is not None
    return puzzle


def test_castling_is_accepted():
    puzzle = get("8cHLj")
    board = chess.Board(puzzle["start_fen"])
    result = validate_move(puzzle, "e1c1", 0)
    assert result["correct"] and not result["solved"]
    assert result["san"] == "O-O-O"
    board.push_uci("e1c1")
    assert board.fen() == result["fen_after"]


def test_en_passant_is_accepted():
    puzzle = get("DS34B")
    result = validate_move(puzzle, "g4h3", 0)
    assert result["correct"]
    assert result["san"] == "gxh3"


def test_underpromotion_is_accepted():
    puzzle = get("1U4ev")
    result = validate_move(puzzle, "e2e1n", 0)
    assert result["correct"]
    assert result["san"] == "e1=N+"
    assert result["reply"]["san"] == "Kg4"


def test_multi_move_line_advances_ply():
    puzzle = get("HEfrI")
    first = validate_move(puzzle, "f8f2", 0)
    assert first["correct"] and not first["solved"]
    assert first["next_ply"] == 2
    assert first["reply"]["uci"] == "g2h3"
    assert first["reply"]["san"] == "Kh3"

    second = validate_move(puzzle, "f2h2", 2)
    assert second["correct"] and second["solved"] and second["mate"]


def test_hint_reports_promotion_piece():
    puzzle = get("Fd3iZ")
    h = hint(puzzle, 0)
    assert (h["from"], h["to"], h["promotion"]) == ("a7", "b8", "q")


def test_solution_walks_the_whole_line():
    puzzle = get("8cHLj")
    steps = solution(puzzle, 0)
    assert [s["uci"] for s in steps] == ["e1c1", "d6f4", "e2f4"]


def test_validating_past_the_end_fails():
    puzzle = get("Fd3iZ")
    with pytest.raises(ValueError):
        validate_move(puzzle, "a7b8q", 2)


def test_public_view_hides_test_metadata():
    from app.game import public_puzzle

    p3 = next(p for p in store.entries("p3"))
    view = public_puzzle(p3)
    assert view["rating"] is None and view["themes"] is None and view["mate_in"] is None

    revealed = public_puzzle(p3, reveal=True)
    assert revealed["rating"] == p3["rating"]
    assert revealed["themes"]


def test_p1_view_keeps_metadata():
    from app.game import public_puzzle

    p1 = next(p for p in store.entries("p1") if p["track"] == "mate_in_1")
    view = public_puzzle(p1)
    assert view["rating"] == p1["rating"]
    assert view["mate_in"] == 1
