from __future__ import annotations

import json
from collections import Counter

import chess
import pytest

from tactics.config import (
    PACK_FILES,
    PART1_TOTAL,
    PART1_TRACKS,
    PART2_COUNT,
    PART2_HI,
    PART2_LO,
    PART3_COUNT,
    PART3_HI,
    PART3_LO,
)
from app.domain.game import validate_move
from tactics.lichess import normalize_fen, parse_puzzle


@pytest.fixture(scope="module")
def packs():
    out = {}
    for key, path in PACK_FILES.items():
        out[key] = json.loads(path.read_text(encoding="utf-8"))
    return out


def test_pack_counts_and_uniqueness(packs):
    assert len(packs["p1"]["puzzles"]) == PART1_TOTAL
    assert len(packs["p2"]["puzzles"]) == PART2_COUNT
    assert len(packs["p3"]["puzzles"]) == PART3_COUNT

    ids = [p["id"] for pack in packs.values() for p in pack["puzzles"]]
    fens = [normalize_fen(p["start_fen"]) for pack in packs.values() for p in pack["puzzles"]]
    assert len(ids) == PART1_TOTAL + PART2_COUNT + PART3_COUNT
    assert len(set(ids)) == len(ids)
    assert len(set(fens)) == len(fens)


def test_part1_track_counts(packs):
    counts = Counter(p["track"] for p in packs["p1"]["puzzles"])
    for track in PART1_TRACKS:
        assert counts[track.key] == track.count, track.key
    assert counts.get("extra", 0) == 0


def test_part1_track_ladders_are_monotonic(packs):
    by_track = {}
    for p in packs["p1"]["puzzles"]:
        by_track.setdefault(p["track"], []).append(p)
    for track, items in by_track.items():
        items.sort(key=lambda p: p["track_index"])
        ratings = [p["rating"] for p in items]
        assert ratings == sorted(ratings), track


def test_part1_curriculum_permutation(packs):
    indexes = [p["curriculum_index"] for p in packs["p1"]["puzzles"]]
    assert sorted(indexes) == list(range(len(indexes)))


def test_part2_ladder(packs):
    items = sorted(packs["p2"]["puzzles"], key=lambda p: p["ladder_index"])
    ratings = [p["rating"] for p in items]
    assert ratings == sorted(ratings)
    assert PART2_LO <= min(ratings) <= max(ratings) <= PART2_HI
    assert len({p["ladder_index"] for p in items}) == len(items)


def test_part3_shuffle_and_range(packs):
    items = sorted(packs["p3"]["puzzles"], key=lambda p: p["deck_index"])
    ratings = [p["rating"] for p in items]
    assert PART3_LO <= min(ratings) <= max(ratings) <= PART3_HI
    assert len({p["deck_index"] for p in items}) == len(items)
    assert ratings != sorted(ratings)


def test_every_puzzle_replays_legally(packs):
    for pack in packs.values():
        for p in pack["puzzles"]:
            board = chess.Board(p["fen"])
            moves = p["moves"]
            for uci in moves:
                move = chess.Move.from_uci(uci)
                assert move in board.legal_moves, (p["id"], uci)
                board.push(move)
            assert p["solver_moves"] == moves[1::2]


def test_mate_themes_end_in_mate(packs):
    for p in packs["p1"]["puzzles"]:
        if "mateIn1" not in p["themes"]:
            continue
        board = chess.Board(p["fen"])
        for uci in p["moves"]:
            board.push(chess.Move.from_uci(uci))
        assert board.is_checkmate(), p["id"]


def test_parse_lichess_example():
    row = {
        "PuzzleId": "000hf",
        "FEN": "r1bqk2r/pp1nbNp1/2p1p2p/8/2BP4/1PN3P1/P3QP1P/3R1RK1 b kq - 0 19",
        "Moves": "e8f7 e2e6 f7f8 e6f7",
        "Rating": "1575",
        "RatingDeviation": "75",
        "Popularity": "92",
        "NbPlays": "674",
        "Themes": "mate mateIn2 middlegame short",
        "OpeningTags": "Horwitz_Defense",
    }
    puzzle = parse_puzzle(row)
    assert puzzle is not None
    assert puzzle.solver_moves == ("e2e6", "e6f7")
    assert puzzle.solver_move_count == 2
    assert puzzle.moves == ("e8f7", "e2e6", "f7f8", "e6f7")


def test_mate_in_one_accepts_any_mating_move(packs):
    p = next(
        p
        for p in packs["p1"]["puzzles"]
        if p["track"] == "mate_in_1"
    )
    board = chess.Board(p["start_fen"])
    mates = []
    for move in board.legal_moves:
        board.push(move)
        if board.is_checkmate():
            mates.append(move.uci())
        board.pop()
    assert p["solver_moves"][0] in mates
    result = validate_move(p, mates[0], 0)
    assert result["correct"] and result["solved"]


def test_wrong_move_is_rejected(packs):
    p = next(p for p in packs["p1"]["puzzles"] if p["track"] == "mate_in_1")
    board = chess.Board(p["start_fen"])
    wrong = next(
        m.uci() for m in board.legal_moves if m.uci() != p["solver_moves"][0]
    )
    result = validate_move(p, wrong, 0)
    assert not result["correct"]
    assert result["legal"]
